import uuid
from typing import ClassVar

from django.db import models


PERMISSION_CATALOG = {
    "workspace.read": "Read workspace",
    "workspace.update": "Update workspace",
    "workspace.archive": "Archive workspace",
    "workspace.suspend": "Suspend workspace",
    "project.read": "Read projects",
    "project.create": "Create projects",
    "issue.read": "Read issues and events",
    "issue.manage": "Manage issue lifecycle, assignment, and priority",
    "analytics.read": "View workspace analytics",
    "alert_rule.read": "Read alert rules",
    "alert_rule.create": "Create alert rules",
    "alert_rule.update": "Update and control alert rules",
    "alert_rule.disable": "Disable alert rules",
    "alert_instance.read": "Read alert instances and delivery history",
    "notification_channel.manage": "Manage notification channels",
    "member.read": "Read members",
    "member.invite": "Invite members",
    "member.invite.admin": "Invite administrators",
    "member.remove": "Remove members",
    "member.change_role": "Change member roles",
    "role.read": "Read roles",
    "role.create": "Create roles",
    "role.update": "Update roles",
    "role.delete": "Delete roles",
    "audit_log.read": "Read audit history",
}

SYSTEM_ROLE_PERMISSIONS = {
    "owner": tuple(PERMISSION_CATALOG),
    "admin": (
        "workspace.read",
        "workspace.update",
        "project.read",
        "issue.read",
        "issue.manage",
        "analytics.read",
        "alert_rule.read",
        "alert_rule.create",
        "alert_rule.update",
        "alert_rule.disable",
        "alert_instance.read",
        "notification_channel.manage",
        "project.create",
        "member.read",
        "member.invite",
        "member.remove",
        "member.change_role",
        "role.read",
        "audit_log.read",
    ),
    "member": ("workspace.read", "member.read", "project.read", "project.create", "issue.read", "issue.manage", "analytics.read", "alert_rule.read", "alert_instance.read"),
    "viewer": ("workspace.read", "member.read", "role.read", "project.read", "issue.read", "analytics.read", "alert_rule.read", "alert_instance.read"),
}


class Permission(models.Model):
    """Database rows mirror the stable, code-owned permission catalog."""

    codename = models.CharField(
        max_length=64,
        unique=True,
        choices=tuple((key, key) for key in PERMISSION_CATALOG),
    )
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ("codename",)

    def __str__(self):
        return self.codename


class Role(models.Model):
    class BuiltIn(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        MEMBER = "member", "Member"
        VIEWER = "viewer", "Viewer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.Workspace",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="roles",
    )
    name = models.CharField(max_length=80)
    codename = models.SlugField(max_length=80)
    description = models.CharField(max_length=255, blank=True)
    is_system = models.BooleanField(default=False)
    permissions = models.ManyToManyField(Permission, blank=True, related_name="roles")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("codename",),
                condition=models.Q(workspace__isnull=True),
                name="workspace_global_role_codename_uniq",
            ),
            models.UniqueConstraint(
                fields=("workspace", "codename"),
                condition=models.Q(workspace__isnull=False),
                name="workspace_custom_role_codename_uniq",
            ),
        ]

    @property
    def is_owner(self):
        return self.is_system and self.workspace_id is None and self.codename == self.BuiltIn.OWNER

    def __str__(self):
        return self.name
