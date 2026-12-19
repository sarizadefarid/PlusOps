import hashlib
import json
import re

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.common.signals import (
    issue_priority_changed,
    issue_reopened,
    issue_status_changed,
)
from apps.workspaces.models import Membership

from .models import Issue, IssueActivity, IssueAffectedUser

FINGERPRINT_VERSION = 1
_ADDRESS = re.compile(r"0x[0-9a-fA-F]+")
_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F-]{27,}\b")
_NUMBER = re.compile(r"\b\d{4,}\b")


def _exception_data(event):
    payload = event.payload if isinstance(event.payload, dict) else {}
    exception = payload.get("exception", {})
    return exception if isinstance(exception, dict) else {}


def _normalized(value):
    value = str(value or "").strip().lower()
    value = _ADDRESS.sub("<address>", value)
    value = _UUID.sub("<uuid>", value)
    return _NUMBER.sub("<n>", value)


def fingerprint_event(event):
    exception = _exception_data(event)
    frames = exception.get("frames", [])
    stable_frames = []
    if isinstance(frames, list):
        for frame in frames[-5:]:
            if isinstance(frame, dict):
                stable_frames.append(
                    {
                        "file": frame.get("file", ""),
                        "function": frame.get("function", ""),
                        "line": frame.get("line"),
                    }
                )
    if not stable_frames:
        stable_frames = [
            {
                "file": exception.get("file", ""),
                "function": exception.get("function", ""),
            }
        ]
    canonical = {
        "v": FINGERPRINT_VERSION,
        "type": _normalized(exception.get("type") or event.event_type),
        "message": _normalized(exception.get("message") or event.message),
        "frames": stable_frames,
    }
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _eligible(event):
    return event.category == "technical" and event.level in ("error", "fatal")


def _user_identity(event):
    context = event.context if isinstance(event.context, dict) else {}
    user = context.get("user")
    if not isinstance(user, dict):
        return ""
    identifier = user.get("id")
    if isinstance(identifier, (str, int)) and str(identifier).strip():
        return str(identifier).strip()[:255]
    return ""


@transaction.atomic
def group_event(event):
    if event.environment.project_id != event.project_id:
        raise ValidationError(
            {"event": "Event project and environment are inconsistent."}
        )
    if not _eligible(event):
        return None
    if event.issue_id:
        return event.issue
    occurred_at = event.occurred_at
    if isinstance(occurred_at, str):
        occurred_at = parse_datetime(occurred_at)
        if occurred_at is None:
            raise ValidationError({"occurred_at": "Use a valid ISO 8601 timestamp."})
        event.occurred_at = occurred_at
    if timezone.is_naive(occurred_at):
        occurred_at = timezone.make_aware(occurred_at)
        event.occurred_at = occurred_at
    exception = _exception_data(event)
    fingerprint = fingerprint_event(event)
    title = str(exception.get("message") or event.message or event.event_type)[:500]
    frames = exception.get("frames", [])
    culprit = ""
    if isinstance(frames, list) and frames and isinstance(frames[-1], dict):
        frame = frames[-1]
        culprit = f"{frame.get('function', '')} ({frame.get('file', '')})".strip(" ()")[
            :500
        ]
    issue = Issue.objects.filter(
        project_id=event.project_id,
        environment_id=event.environment_id,
        fingerprint=fingerprint,
    ).first()
    if issue is None:
        try:
            with transaction.atomic():
                issue = Issue.objects.create(
                    project_id=event.project_id,
                    environment_id=event.environment_id,
                    fingerprint=fingerprint,
                    fingerprint_version=FINGERPRINT_VERSION,
                    title=title,
                    culprit=culprit,
                    exception_type=str(exception.get("type") or event.event_type)[:255],
                    first_seen=occurred_at,
                    last_seen=occurred_at,
                    occurrence_count=0,
                )
        except IntegrityError:
            issue = Issue.objects.get(
                project_id=event.project_id,
                environment_id=event.environment_id,
                fingerprint=fingerprint,
            )
    issue = Issue.objects.select_for_update().get(pk=issue.pk)
    if issue.status == Issue.Status.RESOLVED:
        reopened_activity = IssueActivity.objects.create(
            issue=issue,
            action=IssueActivity.Action.REOPENED,
            previous_value=Issue.Status.RESOLVED,
            new_value=Issue.Status.UNRESOLVED,
        )
        issue.status = Issue.Status.UNRESOLVED
        issue.resolved_at = None
        issue_reopened.send(
            sender=Issue, issue=issue, activity=reopened_activity, actor=None
        )
    issue.first_seen = min(issue.first_seen, occurred_at)
    issue.last_seen = max(issue.last_seen, occurred_at)
    issue.occurrence_count = F("occurrence_count") + 1
    issue.save(
        update_fields=(
            "status",
            "resolved_at",
            "first_seen",
            "last_seen",
            "occurrence_count",
            "updated_at",
        )
    )
    issue.refresh_from_db(fields=("occurrence_count",))
    event.issue = issue
    event.save(update_fields=("issue",))
    identity = _user_identity(event)
    if identity:
        _, created = IssueAffectedUser.objects.get_or_create(
            issue=issue, identity=identity
        )
        if created:
            Issue.objects.filter(pk=issue.pk).update(
                affected_user_count=F("affected_user_count") + 1
            )
    return issue


def _change_status(*, issue, actor, target, action, timestamp_field):
    issue = Issue.objects.select_for_update().get(pk=issue.pk)
    if issue.status == target:
        raise ValidationError({"status": f"Issue is already {target}."})
    previous = issue.status
    issue.status = target
    issue.resolved_at = (
        timezone.now()
        if timestamp_field == "resolved_at" and target == Issue.Status.RESOLVED
        else None
    )
    issue.ignored_at = (
        timezone.now()
        if timestamp_field == "ignored_at" and target == Issue.Status.IGNORED
        else None
    )
    issue.save(update_fields=("status", "resolved_at", "ignored_at", "updated_at"))
    activity = IssueActivity.objects.create(
        issue=issue,
        actor=actor,
        action=action,
        previous_value=previous,
        new_value=target,
    )
    if action == IssueActivity.Action.REOPENED and previous == Issue.Status.RESOLVED:
        issue_reopened.send(sender=Issue, issue=issue, activity=activity, actor=actor)
    issue_status_changed.send(
        sender=Issue, issue=issue, previous_status=previous, actor=actor
    )
    return issue


@transaction.atomic
def resolve_issue(*, issue, actor):
    return _change_status(
        issue=issue,
        actor=actor,
        target=Issue.Status.RESOLVED,
        action=IssueActivity.Action.RESOLVED,
        timestamp_field="resolved_at",
    )


@transaction.atomic
def reopen_issue(*, issue, actor):
    return _change_status(
        issue=issue,
        actor=actor,
        target=Issue.Status.UNRESOLVED,
        action=IssueActivity.Action.REOPENED,
        timestamp_field="",
    )


@transaction.atomic
def ignore_issue(*, issue, actor):
    return _change_status(
        issue=issue,
        actor=actor,
        target=Issue.Status.IGNORED,
        action=IssueActivity.Action.IGNORED,
        timestamp_field="ignored_at",
    )


@transaction.atomic
def unignore_issue(*, issue, actor):
    return _change_status(
        issue=issue,
        actor=actor,
        target=Issue.Status.UNRESOLVED,
        action=IssueActivity.Action.UNIGNORED,
        timestamp_field="",
    )


@transaction.atomic
def assign_issue(*, issue, actor, user):
    if (
        user is not None
        and not Membership.objects.filter(
            workspace_id=issue.project.workspace_id,
            user=user,
            status=Membership.Status.ACTIVE,
        ).exists()
    ):
        raise ValidationError(
            {"assigned_to": "User must be an active member of this workspace."}
        )
    previous = str(issue.assigned_to_id or "")
    new = str(user.pk if user else "")
    if previous == new:
        return issue
    issue.assigned_to = user
    issue.save(update_fields=("assigned_to", "updated_at"))
    IssueActivity.objects.create(
        issue=issue,
        actor=actor,
        action=IssueActivity.Action.ASSIGNED,
        previous_value=previous,
        new_value=new,
    )
    return issue


@transaction.atomic
def set_priority(*, issue, actor, priority):
    if priority not in Issue.Priority.values:
        raise ValidationError({"priority": "Invalid priority."})
    previous = issue.priority
    if previous != priority:
        issue.priority = priority
        issue.save(update_fields=("priority", "updated_at"))
        IssueActivity.objects.create(
            issue=issue,
            actor=actor,
            action=IssueActivity.Action.PRIORITY_CHANGED,
            previous_value=previous,
            new_value=priority,
        )
        if priority == Issue.Priority.CRITICAL:
            issue_priority_changed.send(sender=Issue, issue=issue, actor=actor)
    return issue
