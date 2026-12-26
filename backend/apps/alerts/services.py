import hashlib
import secrets
from datetime import timedelta
from decimal import Decimal
from functools import partial

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.common.audit import write_audit
from apps.alerts.models import (
    AlertDelivery,
    AlertInstance,
    AlertRule,
    NotificationChannel,
)
from apps.analytics.selectors import ERROR_LEVELS, scoped_querysets
from apps.projects.models import Environment, Project
from apps.workspaces.models import Workspace
from apps.workspaces.services.common import Conflict, require_membership

MAX_WINDOW_MINUTES = 7 * 24 * 60
MAX_SAMPLE = 1_000_000
MIN_EVALUATION_INTERVAL = timedelta(seconds=10)
MAX_DELIVERY_ATTEMPTS = 5
# SEC-08: each email channel holds exactly one address, and a workspace may hold
# at most this many active email channels, which bounds outbound recipients.
MAX_ACTIVE_EMAIL_CHANNELS_PER_WORKSPACE = 10
EVENT_RULE_TYPES = (AlertRule.Type.CRITICAL_ISSUE, AlertRule.Type.ISSUE_REOPENED)
WINDOW_RULE_TYPES = (
    AlertRule.Type.ERROR_RATE,
    AlertRule.Type.ERROR_COUNT,
    AlertRule.Type.ISSUE_OCCURRENCES,
)


def _audit(*, workspace, actor, action, target, metadata=None):
    return write_audit(
        workspace=workspace,
        actor=actor,
        action=action,
        target=target,
        metadata=metadata or {},
    )


def _authorize(*, workspace, actor, permission):
    return require_membership(workspace=workspace, actor=actor, permission=permission)


def _validate_scope(*, workspace, project=None, environment=None):
    if project is not None:
        project = Project.objects.filter(
            pk=project.pk,
            workspace=workspace,
            deleted_at__isnull=True,
            status=Project.Status.ACTIVE,
        ).first()
        if project is None:
            raise ValidationError(
                {"project": "Select an active project in this workspace."}
            )
    if environment is not None:
        if project is None:
            raise ValidationError({"environment": "An environment requires a project."})
        environment = Environment.objects.filter(
            pk=environment.pk, project=project
        ).first()
        if environment is None:
            raise ValidationError(
                {"environment": "Select an environment from the selected project."}
            )
    return project, environment


def _validate_rule_values(values, *, rule_type=None):
    values = dict(values)
    allowed = {
        "name",
        "description",
        "rule_type",
        "operator",
        "threshold",
        "evaluation_window",
        "severity",
        "cooldown_period",
        "minimum_sample",
    }
    unknown = set(values) - allowed
    if unknown:
        raise ValidationError(
            {field: "This field cannot be changed here." for field in unknown}
        )
    if "name" in values and not values["name"].strip():
        raise ValidationError({"name": "A rule name is required."})
    rule_type = values.get("rule_type", rule_type)
    threshold = Decimal(str(values.get("threshold", 1)))
    if threshold <= 0:
        raise ValidationError({"threshold": "Must be greater than zero."})
    if rule_type == AlertRule.Type.ERROR_RATE and threshold > 100:
        raise ValidationError(
            {"threshold": "Error rate threshold cannot exceed 100 percent."}
        )
    if (
        rule_type in (AlertRule.Type.ERROR_COUNT, AlertRule.Type.ISSUE_OCCURRENCES)
        and threshold != threshold.to_integral_value()
    ):
        raise ValidationError({"threshold": "Count thresholds must be whole numbers."})
    window = values.get("evaluation_window", 5)
    if not 1 <= window <= MAX_WINDOW_MINUTES:
        raise ValidationError(
            {"evaluation_window": "Must be between 1 and 10080 minutes."}
        )
    cooldown = values.get("cooldown_period", 15)
    if not 0 <= cooldown <= MAX_WINDOW_MINUTES:
        raise ValidationError(
            {"cooldown_period": "Must be between 0 and 10080 minutes."}
        )
    sample = values.get("minimum_sample", 20)
    if not 1 <= sample <= MAX_SAMPLE:
        raise ValidationError(
            {"minimum_sample": f"Must be between 1 and {MAX_SAMPLE}."}
        )
    return values


def _validate_channels(*, workspace, channel_ids):
    channel_ids = set(channel_ids or ())
    channels = list(
        NotificationChannel.objects.filter(
            workspace=workspace, pk__in=channel_ids, active=True
        )
    )
    if len(channels) != len(channel_ids):
        raise ValidationError(
            {"channels": "Every channel must be active and belong to this workspace."}
        )
    return channels


@transaction.atomic
def create_rule(
    *, workspace, actor, project=None, environment=None, channel_ids=(), **values
):
    _authorize(workspace=workspace, actor=actor, permission="alert_rule.create")
    project, environment = _validate_scope(
        workspace=workspace, project=project, environment=environment
    )
    values = _validate_rule_values(values)
    channels = _validate_channels(workspace=workspace, channel_ids=channel_ids)
    rule = AlertRule.objects.create(
        workspace=workspace,
        project=project,
        environment=environment,
        created_by=actor,
        **values,
    )
    rule.channels.set(channels)
    _audit(workspace=workspace, actor=actor, action="alert_rule.created", target=rule)
    return rule


@transaction.atomic
def update_rule(
    *, rule, actor, project=..., environment=..., channel_ids=None, **changes
):
    rule = AlertRule.objects.select_for_update().filter(pk=rule.pk).first()
    if rule is None:
        raise NotFound("Alert rule not found.")
    _authorize(workspace=rule.workspace, actor=actor, permission="alert_rule.update")
    if rule.status == AlertRule.Status.DISABLED:
        raise ValidationError("Disabled rules cannot be edited.")
    if project is ...:
        project = rule.project
    if environment is ...:
        environment = rule.environment
    project, environment = _validate_scope(
        workspace=rule.workspace, project=project, environment=environment
    )
    values = _validate_rule_values(changes, rule_type=rule.rule_type)
    channels = (
        _validate_channels(workspace=rule.workspace, channel_ids=channel_ids)
        if channel_ids is not None
        else None
    )
    for field, value in values.items():
        setattr(rule, field, value)
    rule.project, rule.environment = project, environment
    rule.save()
    if channels is not None:
        rule.channels.set(channels)
    _audit(
        workspace=rule.workspace,
        actor=actor,
        action="alert_rule.updated",
        target=rule,
        metadata={"fields": sorted(values)},
    )
    return rule


@transaction.atomic
def change_rule_status(*, rule, actor, action):
    rule = AlertRule.objects.select_for_update().filter(pk=rule.pk).first()
    if rule is None:
        raise NotFound("Alert rule not found.")
    _authorize(
        workspace=rule.workspace,
        actor=actor,
        permission="alert_rule.disable"
        if action == "disabled"
        else "alert_rule.update",
    )
    if action == "paused":
        if rule.status == AlertRule.Status.DISABLED:
            raise ValidationError("A disabled rule cannot be paused.")
        status_value = AlertRule.Status.PAUSED
    elif action == "active":
        if rule.status == AlertRule.Status.DISABLED:
            raise ValidationError(
                "A disabled rule is terminal and cannot be reactivated."
            )
        status_value = AlertRule.Status.ACTIVE
    elif action == "disabled":
        status_value = AlertRule.Status.DISABLED
    else:
        raise ValidationError({"action": "Unsupported rule lifecycle action."})
    if rule.status == status_value:
        return rule
    rule.status = status_value
    rule.save(update_fields=("status", "updated_at"))
    _audit(
        workspace=rule.workspace,
        actor=actor,
        action=f"alert_rule.{action}",
        target=rule,
    )
    # Existing FIRING instances stay visible when a rule is paused or disabled.
    return rule


@transaction.atomic
def delete_rule(*, rule, actor):
    return change_rule_status(rule=rule, actor=actor, action="disabled")


def _validate_webhook_url(url):
    from urllib.parse import urlsplit
    import ipaddress

    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise ValidationError(
            {
                "webhook_url": "Webhook destinations must be HTTPS URLs without embedded credentials."
            }
        )
    if parsed.port not in (None, 443) or parsed.fragment:
        raise ValidationError(
            {"webhook_url": "Only HTTPS port 443 URLs without fragments are supported."}
        )
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(
        (".local", ".internal", ".localhost")
    ):
        raise ValidationError(
            {"webhook_url": "Local and internal destinations are not allowed."}
        )
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValidationError(
            {"webhook_url": "Private and reserved network addresses are not allowed."}
        )
    return url


def _channel_values(*, channel_type, email="", webhook_url=""):
    email = (email or "").strip().lower()
    webhook_url = (webhook_url or "").strip()
    if channel_type == NotificationChannel.Type.EMAIL:
        if not email or webhook_url:
            raise ValidationError(
                {"email": "Email channels require an email and no webhook URL."}
            )
    elif channel_type == NotificationChannel.Type.WEBHOOK:
        if email or not webhook_url:
            raise ValidationError(
                {
                    "webhook_url": "Webhook channels require a URL and no email recipient."
                }
            )
        _validate_webhook_url(webhook_url)
    else:
        raise ValidationError({"channel_type": "Choose email or webhook."})
    return email, webhook_url


def _check_email_channel_quota(*, workspace, exclude_pk=None):
    # Lock the workspace row so two concurrent creates cannot both pass the cap.
    Workspace.objects.select_for_update().filter(pk=workspace.pk).first()
    active = NotificationChannel.objects.filter(
        workspace=workspace, channel_type=NotificationChannel.Type.EMAIL, active=True
    )
    if exclude_pk is not None:
        active = active.exclude(pk=exclude_pk)
    if active.count() >= MAX_ACTIVE_EMAIL_CHANNELS_PER_WORKSPACE:
        raise ValidationError(
            {
                "email": (
                    "A workspace can have at most "
                    f"{MAX_ACTIVE_EMAIL_CHANNELS_PER_WORKSPACE} active email channels."
                )
            }
        )


def generate_webhook_secret():
    return f"whsec_{secrets.token_urlsafe(32)}"


@transaction.atomic
def create_channel(*, workspace, actor, name, channel_type, email="", webhook_url=""):
    """Create a channel. For a webhook channel the generated signing secret is
    exposed once, as channel.signing_secret on the returned instance."""
    _authorize(
        workspace=workspace, actor=actor, permission="notification_channel.manage"
    )
    email, webhook_url = _channel_values(
        channel_type=channel_type, email=email, webhook_url=webhook_url
    )
    if channel_type == NotificationChannel.Type.EMAIL:
        _check_email_channel_quota(workspace=workspace)
    signing_secret = (
        generate_webhook_secret()
        if channel_type == NotificationChannel.Type.WEBHOOK
        else ""
    )
    channel = NotificationChannel.objects.create(
        workspace=workspace,
        created_by=actor,
        name=name.strip(),
        channel_type=channel_type,
        email=email,
        webhook_url=webhook_url,
        webhook_secret=signing_secret,
    )
    channel.signing_secret = signing_secret
    _audit(
        workspace=workspace,
        actor=actor,
        action="notification_channel.created",
        target=channel,
        metadata={"channel_type": channel_type, "name": channel.name},
    )
    return channel


@transaction.atomic
def update_channel(*, channel, actor, **changes):
    channel = (
        NotificationChannel.objects.select_for_update().filter(pk=channel.pk).first()
    )
    if channel is None:
        raise NotFound("Notification channel not found.")
    _authorize(
        workspace=channel.workspace,
        actor=actor,
        permission="notification_channel.manage",
    )
    allowed = {"name", "email", "webhook_url", "active"}
    unknown = set(changes) - allowed
    if unknown:
        raise ValidationError(
            {field: "This field cannot be updated." for field in unknown}
        )
    email = changes.get("email", channel.email)
    webhook_url = changes.get("webhook_url", channel.webhook_url)
    email, webhook_url = _channel_values(
        channel_type=channel.channel_type, email=email, webhook_url=webhook_url
    )
    if (
        channel.channel_type == NotificationChannel.Type.EMAIL
        and changes.get("active") is True
        and not channel.active
    ):
        _check_email_channel_quota(workspace=channel.workspace, exclude_pk=channel.pk)
    if "name" in changes:
        channel.name = changes["name"].strip()
    channel.email, channel.webhook_url = email, webhook_url
    if "active" in changes:
        channel.active = changes["active"]
    channel.save()
    _audit(
        workspace=channel.workspace,
        actor=actor,
        action="notification_channel.updated",
        target=channel,
        metadata={"fields": sorted(changes), "channel_type": channel.channel_type},
    )
    return channel


@transaction.atomic
def rotate_webhook_secret(*, channel, actor):
    """Issue a new signing secret for a webhook channel; the old one stops
    working at once. Returns (channel, secret). The secret is stored only
    encrypted and is never returned again."""
    channel = (
        NotificationChannel.objects.select_for_update().filter(pk=channel.pk).first()
    )
    if channel is None:
        raise NotFound("Notification channel not found.")
    _authorize(
        workspace=channel.workspace,
        actor=actor,
        permission="notification_channel.manage",
    )
    if channel.channel_type != NotificationChannel.Type.WEBHOOK:
        raise ValidationError(
            {"channel": "Only webhook channels have a signing secret."}
        )
    secret = generate_webhook_secret()
    channel.webhook_secret = secret
    channel.save()
    _audit(
        workspace=channel.workspace,
        actor=actor,
        action="notification_channel.secret_rotated",
        target=channel,
        metadata={"channel_type": channel.channel_type},
    )
    return channel, secret


@transaction.atomic
def disable_channel(*, channel, actor):
    return update_channel(channel=channel, actor=actor, active=False)


def _applies(rule, issue):
    return (rule.project_id is None or rule.project_id == issue.project_id) and (
        rule.environment_id is None or rule.environment_id == issue.environment_id
    )


def _issue_key(issue_id):
    return hashlib.sha256(f"issue:{issue_id}".encode()).hexdigest()


def _schedule_delivery(delivery_id):
    from apps.alerts.tasks import queue_alert_delivery

    queue_alert_delivery(delivery_id)


def _locked_firing_instance(*, rule, deduplication_key):
    return (
        AlertInstance.objects.select_for_update()
        .filter(
            rule=rule,
            deduplication_key=deduplication_key,
            status=AlertInstance.Status.FIRING,
        )
        .first()
    )


def _trigger(*, rule, deduplication_key, trigger_value=None, context=None):
    rule = (
        AlertRule.objects.select_for_update()
        .filter(pk=rule.pk, status=AlertRule.Status.ACTIVE)
        .first()
    )
    if rule is None:
        return None, False
    now = timezone.now()
    instance = _locked_firing_instance(rule=rule, deduplication_key=deduplication_key)
    if instance is not None:
        instance.last_evaluated_at = now
        instance.trigger_value = trigger_value
        instance.context = context or {}
        instance.save(
            update_fields=(
                "last_evaluated_at",
                "trigger_value",
                "context",
                "updated_at",
            )
        )
        return instance, False
    latest = (
        AlertInstance.objects.filter(rule=rule, deduplication_key=deduplication_key)
        .order_by("-triggered_at")
        .first()
    )
    if (
        latest is not None
        and rule.cooldown_period
        and latest.triggered_at > now - timedelta(minutes=rule.cooldown_period)
    ):
        return None, False
    try:
        # Savepoint: a concurrent FIRING insert raises IntegrityError; without it
        # the caller's transaction would be unusable for the lookup below.
        with transaction.atomic():
            instance = AlertInstance.objects.create(
                rule=rule,
                deduplication_key=deduplication_key,
                last_evaluated_at=now,
                trigger_value=trigger_value,
                context=context or {},
            )
    except IntegrityError:
        instance = AlertInstance.objects.filter(
            rule=rule,
            deduplication_key=deduplication_key,
            status=AlertInstance.Status.FIRING,
        ).first()
        if instance is None:
            raise
        return instance, False
    _audit(
        workspace=rule.workspace,
        actor=None,
        action="alert.triggered",
        target=instance,
        metadata={"rule_id": str(rule.pk), "severity": rule.severity},
    )
    deliveries = []
    for channel in rule.channels.filter(active=True):
        delivery, created = AlertDelivery.objects.get_or_create(
            instance=instance, channel=channel
        )
        if created:
            deliveries.append(delivery.pk)
    for delivery_id in deliveries:
        transaction.on_commit(partial(_schedule_delivery, delivery_id))
    return instance, True


def _resolve(*, instance, context=None):
    instance = (
        AlertInstance.objects.select_for_update()
        .filter(pk=instance.pk, status=AlertInstance.Status.FIRING)
        .first()
    )
    if instance is None:
        return None
    instance.status = AlertInstance.Status.RESOLVED
    instance.resolved_at = timezone.now()
    if context:
        instance.context = {**instance.context, **context}
    instance.save(update_fields=("status", "resolved_at", "context", "updated_at"))
    _audit(
        workspace=instance.rule.workspace,
        actor=None,
        action="alert.resolved",
        target=instance,
        metadata={"rule_id": str(instance.rule_id)},
    )
    return instance


def _matches(rule, value):
    value = Decimal(str(value))
    threshold = rule.threshold
    return (
        value > threshold
        if rule.operator == AlertRule.Operator.GT
        else value >= threshold
    )


@transaction.atomic
def evaluate_rule(*, rule, now=None):
    rule = (
        AlertRule.objects.select_for_update(of=("self",))
        .filter(pk=rule.pk)
        .select_related("workspace", "project", "environment")
        .first()
    )
    if (
        rule is None
        or rule.status != AlertRule.Status.ACTIVE
        or rule.rule_type not in WINDOW_RULE_TYPES
    ):
        return []
    now = now or timezone.now()
    if (
        rule.last_evaluated_at
        and now - rule.last_evaluated_at < MIN_EVALUATION_INTERVAL
    ):
        return []
    rule.last_evaluated_at = now
    rule.save(update_fields=("last_evaluated_at", "updated_at"))
    start = now - timedelta(minutes=rule.evaluation_window)
    projects, environments, events, issues = scoped_querysets(
        workspace=rule.workspace,
        project_id=rule.project_id,
        environment_id=rule.environment_id,
    )
    # Windows use the server-side receipt time: client-supplied occurred_at can be
    # late (offline SDK buffers) or clock-skewed, and such events must still count.
    events = events.filter(received_at__gte=start, received_at__lt=now)
    scope_key = "scope"
    if rule.rule_type == AlertRule.Type.ERROR_RATE:
        totals = events.aggregate(
            total=Count("id"),
            errors=Count("id", filter=Q(category="technical", level__in=ERROR_LEVELS)),
        )
        total, errors = totals["total"] or 0, totals["errors"] or 0
        rate = Decimal(errors * 100) / Decimal(total) if total else Decimal("0")
        matched = total >= rule.minimum_sample and _matches(rule, rate)
        if matched:
            instance, _ = _trigger(
                rule=rule,
                deduplication_key=scope_key,
                trigger_value=rate,
                context={
                    "total_events": total,
                    "error_events": errors,
                    "error_rate_percent": str(rate),
                    "window_minutes": rule.evaluation_window,
                    "minimum_sample": rule.minimum_sample,
                },
            )
            return [instance] if instance else []
        for instance in AlertInstance.objects.select_for_update().filter(
            rule=rule, deduplication_key=scope_key, status=AlertInstance.Status.FIRING
        ):
            _resolve(
                instance=instance,
                context={"recovery_value": str(rate), "total_events": total},
            )
        return []
    if rule.rule_type == AlertRule.Type.ERROR_COUNT:
        count = events.filter(category="technical", level__in=ERROR_LEVELS).count()
        if _matches(rule, count):
            instance, _ = _trigger(
                rule=rule,
                deduplication_key=scope_key,
                trigger_value=count,
                context={
                    "error_events": count,
                    "window_minutes": rule.evaluation_window,
                },
            )
            return [instance] if instance else []
        for instance in AlertInstance.objects.select_for_update().filter(
            rule=rule, deduplication_key=scope_key, status=AlertInstance.Status.FIRING
        ):
            _resolve(instance=instance, context={"recovery_value": count})
        return []
    occurrences = (
        events.filter(issue_id__isnull=False)
        .values("issue_id")
        .annotate(count=Count("id"))
    )
    breached = set()
    instances = []
    for row in occurrences:
        count = row["count"]
        if not _matches(rule, count):
            continue
        key = _issue_key(row["issue_id"])
        breached.add(key)
        instance, _ = _trigger(
            rule=rule,
            deduplication_key=key,
            trigger_value=count,
            context={
                "issue_id": str(row["issue_id"]),
                "occurrences_in_window": count,
                "window_minutes": rule.evaluation_window,
            },
        )
        if instance:
            instances.append(instance)
    active = AlertInstance.objects.select_for_update().filter(
        rule=rule, status=AlertInstance.Status.FIRING
    )
    for instance in active:
        if instance.deduplication_key not in breached:
            _resolve(instance=instance, context={"recovery_value": 0})
    return instances


def evaluate_active_rules(*, workspace=None, rule_id=None, now=None):
    queryset = AlertRule.objects.filter(
        status=AlertRule.Status.ACTIVE, rule_type__in=WINDOW_RULE_TYPES
    )
    if workspace is not None:
        queryset = queryset.filter(workspace=workspace)
    if rule_id is not None:
        queryset = queryset.filter(pk=rule_id)
    results = []
    for rule in queryset.select_related("workspace").iterator(chunk_size=100):
        results.extend(evaluate_rule(rule=rule, now=now))
    return results


@transaction.atomic
def process_critical_issue(*, issue):
    rules = AlertRule.objects.filter(
        workspace_id=issue.project.workspace_id,
        status=AlertRule.Status.ACTIVE,
        rule_type=AlertRule.Type.CRITICAL_ISSUE,
    ).select_related("workspace")
    instances = []
    if issue.priority != "critical" or issue.status != "unresolved":
        return instances
    for rule in rules:
        if _applies(rule, issue):
            instance, _ = _trigger(
                rule=rule,
                deduplication_key=_issue_key(issue.pk),
                trigger_value=1,
                context={
                    "issue_id": str(issue.pk),
                    "issue_title": issue.title,
                    "issue_priority": issue.priority,
                },
            )
            if instance:
                instances.append(instance)
    return instances


@transaction.atomic
def process_issue_reopened(*, issue, activity):
    rules = AlertRule.objects.filter(
        workspace_id=issue.project.workspace_id,
        status=AlertRule.Status.ACTIVE,
        rule_type=AlertRule.Type.ISSUE_REOPENED,
    ).select_related("workspace")
    instances = []
    for rule in rules:
        if _applies(rule, issue):
            instance, _ = _trigger(
                rule=rule,
                deduplication_key=_issue_key(issue.pk),
                trigger_value=1,
                context={
                    "issue_id": str(issue.pk),
                    "issue_title": issue.title,
                    "activity_id": str(activity.pk),
                    "previous_status": activity.previous_value,
                },
            )
            if instance:
                instances.append(instance)
    return instances


@transaction.atomic
def resolve_issue_alerts(*, issue):
    key = _issue_key(issue.pk)
    instances = AlertInstance.objects.select_for_update().filter(
        rule__workspace_id=issue.project.workspace_id,
        rule__rule_type__in=EVENT_RULE_TYPES,
        deduplication_key=key,
        status=AlertInstance.Status.FIRING,
    )
    return [
        _resolve(instance=instance, context={"issue_status": issue.status})
        for instance in instances
    ]
