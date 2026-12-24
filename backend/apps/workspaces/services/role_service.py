from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.utils.text import slugify
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.workspaces.models import Permission, Role
from apps.workspaces.models.role import PERMISSION_CATALOG
from apps.workspaces.selectors import role_selectors

from .common import Conflict, require_membership, write_audit


def _owner(*, workspace, actor):
    membership = require_membership(
        workspace=workspace, actor=actor, permission="role.create"
    )
    if not membership.is_owner:
        raise PermissionDenied(
            "Only the workspace owner can manage roles or permissions."
        )
    return membership


@transaction.atomic
def create_custom_role(*, workspace, actor, name, description=""):
    _owner(workspace=workspace, actor=actor)
    code = slugify(name)
    if not code:
        raise ValidationError({"name": "Role name must contain letters or numbers."})
    try:
        role = Role.objects.create(
            workspace=workspace,
            name=name.strip(),
            codename=code,
            description=description.strip(),
        )
    except IntegrityError as exc:
        raise Conflict(
            "A role with this name already exists in the workspace."
        ) from exc
    write_audit(workspace=workspace, actor=actor, action="role.created", target=role)
    return role


@transaction.atomic
def update_custom_role(*, workspace, actor, role_id, name=None, description=None):
    _owner(workspace=workspace, actor=actor)
    role = Role.objects.filter(pk=role_id, workspace=workspace).first()
    if role is None:
        raise NotFound("Role not found.")
    changes = {}
    if name is not None:
        code = slugify(name)
        if not code:
            raise ValidationError(
                {"name": "Role name must contain letters or numbers."}
            )
        role.name, role.codename = name.strip(), code
        changes["name"] = name.strip()
    if description is not None:
        role.description = description.strip()
        changes["description"] = description.strip()
    try:
        role.save(update_fields=("name", "codename", "description", "updated_at"))
    except IntegrityError as exc:
        raise Conflict(
            "A role with this name already exists in the workspace."
        ) from exc
    write_audit(
        workspace=workspace,
        actor=actor,
        action="role.updated",
        target=role,
        metadata={"fields": list(changes)},
    )
    return role


@transaction.atomic
def delete_custom_role(*, workspace, actor, role_id):
    _owner(workspace=workspace, actor=actor)
    role = Role.objects.filter(pk=role_id, workspace=workspace).first()
    if role is None:
        raise NotFound("Role not found.")
    if role.is_system:
        raise ValidationError("Built-in roles cannot be deleted.")
    if role.memberships.exists() or role.invitations.exists():
        raise Conflict("Role is referenced by membership or invitation history.")
    write_audit(workspace=workspace, actor=actor, action="role.deleted", target=role)
    try:
        role.delete()
    except ProtectedError as exc:
        raise Conflict("Role is assigned to a member or invitation.") from exc


@transaction.atomic
def assign_permissions(*, workspace, actor, role_id, codenames):
    _owner(workspace=workspace, actor=actor)
    role = Role.objects.filter(pk=role_id, workspace=workspace).first()
    if role is None:
        raise NotFound("Custom role not found.")
    if role.is_system:
        raise ValidationError("Built-in role permissions are managed by the system.")
    unknown = set(codenames) - set(PERMISSION_CATALOG)
    if unknown:
        raise ValidationError(
            {"permissions": f"Unknown permissions: {', '.join(sorted(unknown))}"}
        )
    rows = [
        Permission.objects.get_or_create(
            codename=code, defaults={"name": PERMISSION_CATALOG[code]}
        )[0]
        for code in set(codenames)
    ]
    role.permissions.set(rows)
    write_audit(
        workspace=workspace,
        actor=actor,
        action="role.permissions_assigned",
        target=role,
        metadata={"permissions": sorted(codenames)},
    )
    return role


def get_role_permissions(*, workspace, actor, role_id):
    """Authorize ``role.read``, then return the permissions of a built-in role or
    of a custom role owned by ``workspace``. A custom role of another workspace
    resolves to 404, exactly like an unknown role ID."""
    require_membership(workspace=workspace, actor=actor, permission="role.read")
    role = role_selectors.get_role_by_id(workspace=workspace, role_id=role_id)
    if role is None:
        raise NotFound("Role not found.")
    return role_selectors.get_role_permissions(role=role)
