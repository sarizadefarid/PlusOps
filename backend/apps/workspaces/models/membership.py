import uuid
from typing import ClassVar

from django.conf import settings
from django.db import models


class Membership(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        REMOVED = "removed", "Removed"
        LEFT = "left", "Left"
        SUSPENDED = "suspended", "Suspended"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.Workspace", on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="workspace_memberships",
    )
    role = models.ForeignKey(
        "workspaces.Role", on_delete=models.PROTECT, related_name="memberships"
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.ACTIVE
    )
    # Denormalized for a database-enforced single-owner constraint.
    is_owner = models.BooleanField(default=False)
    joined_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="removed_workspace_memberships",
    )
    left_at = models.DateTimeField(null=True, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("joined_at",)
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=("workspace", "user"),
                condition=models.Q(status="active"),
                name="workspace_one_active_membership_per_user",
            ),
            models.UniqueConstraint(
                fields=("workspace",),
                condition=models.Q(status="active", is_owner=True),
                name="workspace_one_active_owner",
            ),
        ]

    def __str__(self):
        return f"{self.user} — {self.workspace} ({self.role})"
