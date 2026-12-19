import uuid

from django.conf import settings
from django.db import models


class Issue(models.Model):
    class Status(models.TextChoices):
        UNRESOLVED = "unresolved", "Unresolved"
        RESOLVED = "resolved", "Resolved"
        IGNORED = "ignored", "Ignored"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        "projects.Project", on_delete=models.PROTECT, related_name="issues"
    )
    environment = models.ForeignKey(
        "projects.Environment", on_delete=models.PROTECT, related_name="issues"
    )
    fingerprint = models.CharField(max_length=64)
    fingerprint_version = models.PositiveSmallIntegerField(default=1)
    title = models.CharField(max_length=500)
    culprit = models.CharField(max_length=500, blank=True)
    exception_type = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.UNRESOLVED
    )
    priority = models.CharField(
        max_length=12, choices=Priority.choices, default=Priority.NORMAL
    )
    first_seen = models.DateTimeField()
    last_seen = models.DateTimeField()
    occurrence_count = models.PositiveBigIntegerField(default=0)
    affected_user_count = models.PositiveIntegerField(default=0)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_issues",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    ignored_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-last_seen", "-id")
        constraints = (
            models.UniqueConstraint(
                fields=("project", "environment", "fingerprint"),
                name="issue_scope_fingerprint_uniq",
            ),
        )
        indexes = (
            models.Index(
                fields=("project", "status", "-last_seen"),
                name="issue_project_status_idx",
            ),
            models.Index(
                fields=("project", "priority", "-last_seen"),
                name="issue_project_priority_idx",
            ),
            models.Index(
                fields=("assigned_to", "status"), name="issue_assignee_status_idx"
            ),
        )

    def __str__(self):
        return self.title


class IssueActivity(models.Model):
    class Action(models.TextChoices):
        RESOLVED = "resolved", "Resolved"
        REOPENED = "reopened", "Reopened"
        IGNORED = "ignored", "Ignored"
        UNIGNORED = "unignored", "Unignored"
        ASSIGNED = "assigned", "Assigned"
        PRIORITY_CHANGED = "priority_changed", "Priority changed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issue = models.ForeignKey(
        Issue, on_delete=models.PROTECT, related_name="activities"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="issue_activities",
    )
    action = models.CharField(max_length=24, choices=Action.choices)
    previous_value = models.CharField(max_length=255, blank=True)
    new_value = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at", "-id")


class IssueAffectedUser(models.Model):
    issue = models.ForeignKey(
        Issue, on_delete=models.CASCADE, related_name="affected_users"
    )
    identity = models.CharField(max_length=255)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("issue", "identity"), name="issue_affected_user_uniq"
            )
        ]
