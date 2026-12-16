from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.workspaces.models import Membership, Role, Workspace

from .common import Conflict, can_manage_target, require_membership, write_audit


@transaction.atomic
def add_membership(*, workspace, user, role, actor):
    actor_membership = require_membership(
        workspace=workspace, actor=actor, permission="member.invite"
    )
    if role.workspace_id not in (None, workspace.pk):
        raise NotFound("Role not found.")
    if role.is_owner:
        raise PermissionDenied("Ownership can only be assigned through ownership transfer.")
    if not actor_membership.is_owner and (
        role.is_owner or role.codename == Role.BuiltIn.ADMIN
    ):
        raise PermissionDenied("Admins cannot grant administrator or owner privileges.")
    try:
        membership = Membership.objects.create(
            workspace=workspace,
            user=user,
            role=role,
            joined_at=timezone.now(),
            is_owner=role.is_owner,
        )
    except IntegrityError as exc:
        raise Conflict(
            "User already has an active membership in this workspace."
        ) from exc
    write_audit(
        workspace=workspace, actor=actor, action="member.added", target=membership
    )
    return membership


@transaction.atomic
def remove_member(*, workspace, membership_id, actor):
    actor_membership = require_membership(
        workspace=workspace, actor=actor, permission="member.remove"
    )
    target = (
        Membership.objects.select_for_update()
        .filter(pk=membership_id, workspace=workspace, status=Membership.Status.ACTIVE)
        .first()
    )
    if target is None:
        raise NotFound("Membership not found.")
    if target.user_id == actor.pk:
        raise PermissionDenied("Use the leave operation to remove yourself.")
    if not can_manage_target(
        actor_membership=actor_membership, target_membership=target
    ):
        raise PermissionDenied("You cannot manage this member.")
    if target.is_owner:
        raise PermissionDenied("Transfer ownership before removing the owner.")
    target.status = Membership.Status.REMOVED
    target.removed_at = timezone.now()
    target.removed_by = actor
    target.save(update_fields=("status", "removed_at", "removed_by", "updated_at"))
    write_audit(
        workspace=workspace, actor=actor, action="member.removed", target=target
    )
    return target


@transaction.atomic
def leave_workspace(*, workspace, actor):
    membership = (
        Membership.objects.select_for_update()
        .filter(workspace=workspace, user=actor, status=Membership.Status.ACTIVE)
        .first()
    )
    if membership is None:
        raise NotFound("Active membership not found.")
    if membership.is_owner:
        raise PermissionDenied("Transfer ownership before leaving the workspace.")
    membership.status = Membership.Status.LEFT
    membership.left_at = timezone.now()
    membership.save(update_fields=("status", "left_at", "updated_at"))
    write_audit(
        workspace=workspace, actor=actor, action="member.left", target=membership
    )
    return membership


@transaction.atomic
def change_member_role(*, workspace, membership_id, role, actor):
    actor_membership = require_membership(
        workspace=workspace, actor=actor, permission="member.change_role"
    )
    target = (
        Membership.objects.select_for_update()
        .filter(pk=membership_id, workspace=workspace, status=Membership.Status.ACTIVE)
        .first()
    )
    if target is None:
        raise NotFound("Membership not found.")
    if not can_manage_target(
        actor_membership=actor_membership, target_membership=target
    ):
        raise PermissionDenied("You cannot change this member's role.")
    if role.workspace_id not in (None, workspace.pk):
        raise NotFound("Role not found.")
    if not actor_membership.is_owner:
        allowed = set(
            actor_membership.role.permissions.values_list("codename", flat=True)
        )
        requested = set(role.permissions.values_list("codename", flat=True))
        if (
            role.is_owner
            or role.codename == Role.BuiltIn.ADMIN
            or not requested.issubset(allowed)
        ):
            raise PermissionDenied("You cannot grant privileges higher than your own.")
    if target.is_owner or role.is_owner:
        raise PermissionDenied(
            "Use the ownership transfer operation to change the owner."
        )
    target.role = role
    target.is_owner = False
    target.save(update_fields=("role", "is_owner", "updated_at"))
    write_audit(
        workspace=workspace,
        actor=actor,
        action="member.role_changed",
        target=target,
        metadata={"role": role.codename},
    )
    return target


@transaction.atomic
def transfer_ownership(*, workspace, target_membership_id, actor):
    require_membership(
        workspace=workspace, actor=actor, permission="member.change_role"
    )
    Workspace.objects.select_for_update().get(pk=workspace.pk)
    current = (
        Membership.objects.select_for_update()
        .filter(
            workspace=workspace,
            user=actor,
            status=Membership.Status.ACTIVE,
            is_owner=True,
        )
        .first()
    )
    if current is None:
        raise PermissionDenied("Only the current owner can transfer ownership.")
    target = (
        Membership.objects.select_for_update()
        .filter(
            pk=target_membership_id,
            workspace=workspace,
            status=Membership.Status.ACTIVE,
        )
        .select_related("role")
        .first()
    )
    if target is None:
        raise NotFound("Active target membership not found.")
    if not target.role.is_system or target.role.workspace_id is not None or target.role.codename != Role.BuiltIn.ADMIN or target.is_owner:
        raise PermissionDenied("Ownership can only be transferred to an active Admin.")
    owner_role = Role.objects.get(workspace__isnull=True, codename=Role.BuiltIn.OWNER)
    admin_role = Role.objects.get(workspace__isnull=True, codename=Role.BuiltIn.ADMIN)
    current.role, current.is_owner = admin_role, False
    current.save(update_fields=("role", "is_owner", "updated_at"))
    target.role, target.is_owner = owner_role, True
    target.save(update_fields=("role", "is_owner", "updated_at"))
    write_audit(
        workspace=workspace,
        actor=actor,
        action="workspace.ownership_transferred",
        target=target,
        metadata={"previous_owner_id": str(actor.pk)},
    )
    return target
