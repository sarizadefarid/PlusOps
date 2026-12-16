from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)

from apps.workspaces.models import AuditLog, Membership, Permission, Role, Workspace
from apps.workspaces.models.role import PERMISSION_CATALOG, SYSTEM_ROLE_PERMISSIONS
from apps.workspaces.selectors.membership_selectors import get_active_membership


class Conflict(APIException):
    status_code = 409
    default_detail = "The requested operation conflicts with current workspace data."
    default_code = "conflict"


def ensure_system_roles():
    permission_rows = {}
    for codename, name in PERMISSION_CATALOG.items():
        permission_rows[codename], _ = Permission.objects.get_or_create(
            codename=codename, defaults={"name": name}
        )
    roles = {}
    for codename, display in Role.BuiltIn.choices:
        roles[codename], _ = Role.objects.get_or_create(
            workspace=None,
            codename=codename,
            defaults={
                "name": display,
                "description": f"Built-in {display} role",
                "is_system": True,
            },
        )
        roles[codename].permissions.set(
            [permission_rows[p] for p in SYSTEM_ROLE_PERMISSIONS[codename]]
        )
    return roles


def write_audit(*, workspace, actor, action, target=None, metadata=None):
    return AuditLog.objects.create(
        workspace=workspace,
        actor=actor,
        action=action,
        target_type=target._meta.label_lower if target is not None else "",
        target_id=str(target.pk) if target is not None else "",
        metadata=metadata or {},
    )


def require_membership(
    *,
    workspace,
    actor,
    permission=None,
    allow_archived=False,
    allow_deleted=False,
    allow_suspended=False,
):
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("Authentication is required.")
    workspace_qs = Workspace.objects.filter(pk=workspace.pk)
    if not allow_deleted:
        workspace_qs = workspace_qs.filter(deleted_at__isnull=True)
    if not workspace_qs.exists():
        raise NotFound("Workspace not found.")
    membership = get_active_membership(workspace=workspace, user=actor)
    if membership is None:
        raise NotFound("Workspace not found.")
    if workspace.status == Workspace.Status.ARCHIVED and not allow_archived:
        raise NotFound("Workspace not found.")
    if (
        workspace.status == Workspace.Status.SUSPENDED
        and permission
        and not permission.endswith(".read")
        and not allow_suspended
    ):
        raise PermissionDenied("Workspace is suspended; write operations are disabled.")
    if (
        permission
        and not membership.is_owner
        and not membership.role.permissions.filter(codename=permission).exists()
    ):
        raise PermissionDenied("You do not have permission to perform this operation.")
    return membership


def can_manage_target(*, actor_membership, target_membership):
    if actor_membership.is_owner:
        return True
    if target_membership.is_owner:
        return False
    if target_membership.role.is_system and target_membership.role.codename in (
        Role.BuiltIn.OWNER, Role.BuiltIn.ADMIN
    ):
        return False
    actor_permissions = set(actor_membership.role.permissions.values_list("codename", flat=True))
    target_permissions = set(target_membership.role.permissions.values_list("codename", flat=True))
    return target_permissions.issubset(actor_permissions)
