import hashlib
import secrets
from datetime import timedelta
from functools import partial

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.common.crypto import encrypt_secret
from apps.workspaces.models import Invitation, Membership, Role, Workspace

from .common import Conflict, require_membership, write_audit

INVITATION_TTL = timedelta(days=7)


def _hash_token(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@transaction.atomic
def create_invitation(*, workspace, actor, email, role):
    inviter = require_membership(
        workspace=workspace, actor=actor, permission="member.invite"
    )
    email = email.strip().lower()
    if role.workspace_id not in (None, workspace.pk):
        raise NotFound("Role not found.")
    if role.is_owner:
        raise PermissionDenied("Ownership can only be assigned through ownership transfer.")
    if not inviter.is_owner:
        if role.is_owner or role.codename == Role.BuiltIn.ADMIN:
            raise PermissionDenied("Admins cannot invite owners or administrators.")
        assigned = set(role.permissions.values_list("codename", flat=True))
        own = set(inviter.role.permissions.values_list("codename", flat=True))
        if not assigned.issubset(own):
            raise PermissionDenied(
                "You cannot invite a user with higher privileges than your own."
            )
    if Membership.objects.filter(
        workspace=workspace, user__email__iexact=email, status=Membership.Status.ACTIVE
    ).exists():
        raise Conflict("This user is already an active workspace member.")
    old_invitation = Invitation.objects.filter(
        workspace=workspace, email__iexact=email, status=Invitation.Status.PENDING
    ).first()
    if old_invitation and old_invitation.expires_at <= timezone.now():
        old_invitation.status = Invitation.Status.EXPIRED
        old_invitation.save(update_fields=("status",))
    raw_token = secrets.token_urlsafe(32)
    try:
        invitation = Invitation.objects.create(
            workspace=workspace,
            email=email,
            role=role,
            invited_by=actor,
            token_hash=_hash_token(raw_token),
            delivery_token_encrypted=encrypt_secret(raw_token),
            expires_at=timezone.now() + INVITATION_TTL,
        )
    except IntegrityError as exc:
        raise Conflict("A pending invitation already exists for this email.") from exc
    write_audit(
        workspace=workspace,
        actor=actor,
        action="invitation.created",
        target=invitation,
        metadata={"email": email, "role": role.codename},
    )
    transaction.on_commit(partial(_queue_invitation_email, invitation.pk))
    return invitation


def _queue_invitation_email(invitation_id):
    from apps.workspaces.tasks import queue_invitation_email

    queue_invitation_email(invitation_id)


@transaction.atomic
def resend_invitation(*, workspace, actor, invitation_id):
    require_membership(workspace=workspace, actor=actor, permission="member.invite")
    invitation = (
        Invitation.objects.select_for_update()
        .filter(pk=invitation_id, workspace=workspace, status=Invitation.Status.PENDING)
        .first()
    )
    if invitation is None:
        raise NotFound("Pending invitation not found.")
    if invitation.expires_at <= timezone.now():
        raise ValidationError("Invitation has expired.")
    raw_token = secrets.token_urlsafe(32)
    invitation.token_hash = _hash_token(raw_token)
    invitation.delivery_token_encrypted = encrypt_secret(raw_token)
    invitation.delivery_status = Invitation.DeliveryStatus.PENDING
    invitation.delivery_attempts = 0
    invitation.delivery_error = ""
    invitation.delivery_queued_at = None
    invitation.delivery_started_at = None
    invitation.delivered_at = None
    invitation.save(
        update_fields=(
            "token_hash",
            "delivery_token_encrypted",
            "delivery_status",
            "delivery_attempts",
            "delivery_error",
            "delivery_queued_at",
            "delivery_started_at",
            "delivered_at",
        )
    )
    write_audit(
        workspace=workspace,
        actor=actor,
        action="invitation.resent",
        target=invitation,
    )
    transaction.on_commit(partial(_queue_invitation_email, invitation.pk))
    return invitation


@transaction.atomic
def change_invitation_role(*, workspace, actor, invitation_id, role):
    inviter = require_membership(
        workspace=workspace, actor=actor, permission="member.invite"
    )
    invitation = (
        Invitation.objects.select_for_update()
        .filter(pk=invitation_id, workspace=workspace, status=Invitation.Status.PENDING)
        .first()
    )
    if invitation is None:
        raise NotFound("Pending invitation not found.")
    if invitation.expires_at <= timezone.now():
        raise ValidationError("Invitation has expired.")
    if role.workspace_id not in (None, workspace.pk):
        raise NotFound("Role not found.")
    if role.is_owner:
        raise PermissionDenied("Ownership can only be assigned through ownership transfer.")
    if not inviter.is_owner:
        own = set(inviter.role.permissions.values_list("codename", flat=True))
        if (
            role.is_owner
            or role.codename == Role.BuiltIn.ADMIN
            or not set(role.permissions.values_list("codename", flat=True)).issubset(
                own
            )
        ):
            raise PermissionDenied("You cannot grant higher privileges than your own.")
    invitation.role = role
    invitation.save(update_fields=("role",))
    write_audit(
        workspace=workspace,
        actor=actor,
        action="invitation.role_changed",
        target=invitation,
        metadata={"role": role.codename},
    )
    return invitation


@transaction.atomic
def accept_invitation(*, raw_token, user):
    token_hash = _hash_token(raw_token)
    invitation = (
        Invitation.objects.select_for_update()
        .filter(token_hash=token_hash, status=Invitation.Status.PENDING)
        .select_related("workspace", "role")
        .first()
    )
    if invitation is None:
        raise ValidationError("Invitation is invalid, already used, or revoked.")
    now = timezone.now()
    if invitation.expires_at <= now:
        raise ValidationError("Invitation has expired.")
    if (
        invitation.workspace.deleted_at
        or invitation.workspace.status != Workspace.Status.ACTIVE
    ):
        raise ValidationError(
            "This workspace cannot accept invitations while inactive."
        )
    if user.email.strip().lower() != invitation.email:
        raise PermissionDenied("The authenticated email does not match the invitation.")
    if Membership.objects.filter(
        workspace=invitation.workspace, user=user, status=Membership.Status.ACTIVE
    ).exists():
        raise Conflict("You already have an active membership in this workspace.")
    try:
        membership = Membership.objects.create(
            workspace=invitation.workspace,
            user=user,
            role=invitation.role,
            status=Membership.Status.ACTIVE,
            is_owner=False,
            joined_at=now,
        )
    except IntegrityError as exc:
        raise Conflict("An active membership already exists.") from exc
    invitation.status = Invitation.Status.ACCEPTED
    invitation.accepted_at = now
    invitation.delivery_token_encrypted = ""
    invitation.save(
        update_fields=("status", "accepted_at", "delivery_token_encrypted")
    )
    write_audit(
        workspace=invitation.workspace,
        actor=user,
        action="invitation.accepted",
        target=invitation,
        metadata={"membership_id": str(membership.pk)},
    )
    return membership


@transaction.atomic
def revoke_invitation(*, workspace, actor, invitation_id):
    require_membership(workspace=workspace, actor=actor, permission="member.invite")
    invitation = (
        Invitation.objects.select_for_update()
        .filter(pk=invitation_id, workspace=workspace, status=Invitation.Status.PENDING)
        .first()
    )
    if invitation is None:
        raise NotFound("Pending invitation not found.")
    invitation.status = Invitation.Status.REVOKED
    invitation.revoked_at = timezone.now()
    invitation.delivery_token_encrypted = ""
    invitation.save(
        update_fields=("status", "revoked_at", "delivery_token_encrypted")
    )
    write_audit(
        workspace=workspace, actor=actor, action="invitation.revoked", target=invitation
    )
    return invitation


@transaction.atomic
def expire_invitation(*, invitation_id):
    invitation = (
        Invitation.objects.select_for_update()
        .filter(pk=invitation_id, status=Invitation.Status.PENDING)
        .first()
    )
    if invitation is None:
        return False
    if invitation.expires_at > timezone.now():
        return False
    invitation.status = Invitation.Status.EXPIRED
    invitation.delivery_token_encrypted = ""
    invitation.save(update_fields=("status", "delivery_token_encrypted"))
    write_audit(
        workspace=invitation.workspace,
        actor=None,
        action="invitation.expired",
        target=invitation,
    )
    return True
