import uuid
from typing import ClassVar

from django.db import models
from django.db.models import Q


class Event(models.Model):
    class Category(models.TextChoices):
        TECHNICAL = "technical", "Technical"
        CUSTOM = "custom", "Custom"

    class Level(models.TextChoices):
        FATAL = "fatal", "Fatal"
        ERROR = "error", "Error"
        WARNING = "warning", "Warning"
        INFO = "info", "Info"
        DEBUG = "debug", "Debug"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        "projects.Project", on_delete=models.PROTECT, related_name="events"
    )
    environment = models.ForeignKey(
        "projects.Environment", on_delete=models.PROTECT, related_name="events"
    )
    event_type = models.CharField(max_length=120)
    category = models.CharField(max_length=16, choices=Category.choices)
    level = models.CharField(max_length=12, choices=Level.choices, blank=True)
    message = models.CharField(max_length=4000, blank=True)
    payload = models.JSONField(default=dict)
    context = models.JSONField(default=dict)
    occurred_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)
    external_id = models.CharField(max_length=200, null=True, blank=True)
    release = models.CharField(max_length=120, blank=True)
    sdk_name = models.CharField(max_length=100, blank=True)
    sdk_version = models.CharField(max_length=64, blank=True)
    issue = models.ForeignKey(
        "issues.Issue", null=True, blank=True, on_delete=models.SET_NULL, related_name="events"
    )

    class Meta:
        ordering = ("-received_at", "-id")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("project", "-received_at"), name="event_project_received_idx"
            ),
            models.Index(
                fields=("environment", "-received_at"), name="event_env_received_idx"
            ),
            models.Index(
                fields=("project", "-occurred_at"), name="event_project_occurred_idx"
            ),
            models.Index(
                fields=("project", "level", "-received_at"),
                name="event_project_level_idx",
            ),
            models.Index(
                fields=("project", "event_type", "-received_at"),
                name="event_project_type_idx",
            ),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("environment", "external_id"),
                condition=Q(external_id__isnull=False),
                name="event_env_external_id_uniq",
            ),
            models.CheckConstraint(
                condition=~Q(event_type=""), name="event_type_not_empty"
            ),
        ]

    def __str__(self):
        return f"{self.event_type} ({self.id})"
