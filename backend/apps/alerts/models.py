import uuid
from typing import ClassVar

from django.conf import settings
from django.db import models
from django.db.models import Q


class AlertRule(models.Model):
    class Type(models.TextChoices):
        ERROR_RATE = "error_rate", "Error rate threshold"
        ERROR_COUNT = "error_count", "Error count threshold"
        CRITICAL_ISSUE = "critical_issue", "Critical issue"
        ISSUE_REOPENED = "issue_reopened", "Issue reopened"
        ISSUE_OCCURRENCES = "issue_occurrences", "Issue occurrence threshold"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"
        DISABLED = "disabled", "Disabled"

    class Operator(models.TextChoices):
        GT = "gt", "Greater than"
        GTE = "gte", "Greater than or equal"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        ERROR = "error", "Error"
        CRITICAL = "critical", "Critical"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.Workspace", on_delete=models.PROTECT, related_name="alert_rules"
    )
    project = models.ForeignKey(
        "projects.Project",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="alert_rules",
    )
    environment = models.ForeignKey(
        "projects.Environment",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="alert_rules",
    )
    name = models.CharField(max_length=150)
    description = models.CharField(max_length=1000, blank=True)
    rule_type = models.CharField(max_length=24, choices=Type.choices)
    operator = models.CharField(
        max_length=4, choices=Operator.choices, default=Operator.GT
    )
    threshold = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    evaluation_window = models.PositiveIntegerField(
        default=5, help_text="Minutes; maximum 7 days."
    )
    severity = models.CharField(
        max_length=12, choices=Severity.choices, default=Severity.WARNING
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.ACTIVE
    )
    last_evaluated_at = models.DateTimeField(null=True, blank=True)
    cooldown_period = models.PositiveIntegerField(
        default=15, help_text="Minutes; maximum 7 days."
    )
    minimum_sample = models.PositiveIntegerField(default=20)
    channels = models.ManyToManyField(
        "NotificationChannel",
        through="AlertRuleChannel",
        related_name="rules",
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_alert_rules",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name", "id")
        indexes: ClassVar = [
            models.Index(
                fields=("workspace", "status"), name="alert_rule_ws_status_idx"
            )
        ]
        constraints: ClassVar = [
            models.CheckConstraint(
                condition=Q(threshold__gt=0), name="alert_rule_threshold_positive"
            ),
            models.CheckConstraint(
                condition=Q(evaluation_window__gte=1, evaluation_window__lte=10080),
                name="alert_rule_window_bounded",
            ),
            models.CheckConstraint(
                condition=Q(cooldown_period__lte=10080),
                name="alert_rule_cooldown_bounded",
            ),
            models.CheckConstraint(
                condition=Q(minimum_sample__gte=1),
                name="alert_rule_minimum_sample_positive",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.get_status_display()})"


class NotificationChannel(models.Model):
    class Type(models.TextChoices):
        EMAIL = "email", "Email"
        WEBHOOK = "webhook", "Webhook"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.Workspace",
        on_delete=models.CASCADE,
        related_name="notification_channels",
    )
    name = models.CharField(max_length=120)
    channel_type = models.CharField(max_length=12, choices=Type.choices)
    email = models.EmailField(blank=True)
    # Never return this value from API serializers; webhook URLs commonly contain secrets.
    webhook_url_encrypted = models.TextField(blank=True)
    # HMAC-SHA256 signing secret for webhook deliveries (Fernet-encrypted, never
    # serialized). See apps.alerts.notifications.sign_webhook_body.
    webhook_secret_encrypted = models.TextField(blank=True)
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_notification_channels",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name", "id")
        constraints: ClassVar = [
            models.CheckConstraint(
                condition=(
                    Q(channel_type="email", email__gt="", webhook_url_encrypted="")
                    | Q(
                        channel_type="webhook",
                        webhook_url_encrypted__gt="",
                        email="",
                    )
                ),
                name="alert_channel_type_configuration_valid",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.channel_type})"

    @property
    def webhook_url(self):
        from apps.common.crypto import decrypt_secret

        return decrypt_secret(self.webhook_url_encrypted)

    @webhook_url.setter
    def webhook_url(self, value):
        self._pending_webhook_url = value or ""

    @property
    def webhook_secret(self):
        from apps.common.crypto import decrypt_secret

        return decrypt_secret(self.webhook_secret_encrypted)

    @webhook_secret.setter
    def webhook_secret(self, value):
        self._pending_webhook_secret = value or ""

    def save(self, *args, **kwargs):
        from apps.common.crypto import encrypt_secret

        if hasattr(self, "_pending_webhook_url"):
            self.webhook_url_encrypted = encrypt_secret(self._pending_webhook_url)
            del self._pending_webhook_url
        if hasattr(self, "_pending_webhook_secret"):
            self.webhook_secret_encrypted = encrypt_secret(
                self._pending_webhook_secret
            )
            del self._pending_webhook_secret
        return super().save(*args, **kwargs)


class AlertRuleChannel(models.Model):
    rule = models.ForeignKey(
        AlertRule, on_delete=models.CASCADE, related_name="channel_links"
    )
    channel = models.ForeignKey(
        NotificationChannel, on_delete=models.CASCADE, related_name="rule_links"
    )

    class Meta:
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=("rule", "channel"), name="alert_rule_channel_uniq"
            )
        ]


class AlertInstance(models.Model):
    class Status(models.TextChoices):
        FIRING = "firing", "Firing"
        RESOLVED = "resolved", "Resolved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rule = models.ForeignKey(
        AlertRule, on_delete=models.PROTECT, related_name="instances"
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.FIRING
    )
    deduplication_key = models.CharField(max_length=64)
    triggered_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    last_evaluated_at = models.DateTimeField(null=True, blank=True)
    trigger_value = models.DecimalField(
        max_digits=16, decimal_places=4, null=True, blank=True
    )
    context = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-triggered_at",)
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=("rule", "deduplication_key"),
                condition=Q(status="firing"),
                name="alert_one_firing_dedup_key",
            )
        ]
        indexes: ClassVar = [
            models.Index(
                fields=("rule", "status"), name="alert_instance_rule_status_idx"
            )
        ]


class AlertDelivery(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    instance = models.ForeignKey(
        AlertInstance, on_delete=models.PROTECT, related_name="deliveries"
    )
    channel = models.ForeignKey(
        NotificationChannel, on_delete=models.PROTECT, related_name="deliveries"
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    task_queued_at = models.DateTimeField(null=True, blank=True)
    error_message = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("created_at",)
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=("instance", "channel"),
                name="alert_delivery_instance_channel_uniq",
            )
        ]
        indexes: ClassVar = [
            models.Index(
                fields=("status", "next_attempt_at"), name="alert_delivery_retry_idx"
            )
        ]
