from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.workspaces.models import Membership, Role, Workspace

from .common import Conflict, ensure_system_roles, require_membership, write_audit


@transaction.atomic
def create_workspace(
    *, owner, name, slug, description="", website="", logo="", timezone_name="UTC"
):
    roles = ensure_system_roles()
    try:
        workspace = Workspace.objects.create(
            name=name,
            slug=slug,
            description=description,
            website=website,
            logo=logo,
            timezone=timezone_name,
            created_by=owner,
        )
    except IntegrityError as exc:
        raise Conflict("A workspace with this slug already exists.") from exc
    Membership.objects.create(
        workspace=workspace,
        user=owner,
        role=roles[Role.BuiltIn.OWNER],
        status=Membership.Status.ACTIVE,
        is_owner=True,
        joined_at=timezone.now(),
    )
    write_audit(
        workspace=workspace, actor=owner, action="workspace.created", target=workspace
    )
    return workspace


@transaction.atomic
def update_workspace(*, workspace, actor, **changes):
    workspace = Workspace.objects.select_for_update().get(pk=workspace.pk)
    require_membership(workspace=workspace, actor=actor, permission="workspace.update")
    allowed = {"name", "slug", "description", "website", "logo", "timezone"}
    unknown = set(changes) - allowed
    if unknown:
        raise ValidationError({key: "This field cannot be updated." for key in unknown})
    for key, value in changes.items():
        setattr(workspace, key, value)
    try:
        workspace.save(update_fields=[*changes.keys(), "updated_at"])
    except IntegrityError as exc:
        raise Conflict("A workspace with this slug already exists.") from exc
    write_audit(
        workspace=workspace,
        actor=actor,
        action="workspace.updated",
        target=workspace,
        metadata={"fields": sorted(changes)},
    )
    return workspace


def _transition(
    *, workspace, actor, action, status_value, permission, allow_suspended=False
):
    require_membership(
        workspace=workspace,
        actor=actor,
        permission=permission,
        allow_archived=(action == "workspace.restored"),
        allow_suspended=allow_suspended,
    )
    workspace.status = status_value
    workspace.save(update_fields=("status", "updated_at"))
    write_audit(workspace=workspace, actor=actor, action=action, target=workspace)
    return workspace


@transaction.atomic
def archive_workspace(*, workspace, actor):
    workspace = Workspace.objects.select_for_update().get(pk=workspace.pk)
    if workspace.status != Workspace.Status.ACTIVE:
        raise ValidationError("Only active workspaces can be archived.")
    return _transition(
        workspace=workspace,
        actor=actor,
        action="workspace.archived",
        status_value=Workspace.Status.ARCHIVED,
        permission="workspace.archive",
    )


@transaction.atomic
def restore_workspace(*, workspace, actor):
    workspace = Workspace.objects.select_for_update().get(pk=workspace.pk)
    if workspace.deleted_at:
        raise ValidationError("A soft-deleted workspace cannot be restored.")
    if workspace.status != Workspace.Status.ARCHIVED:
        raise ValidationError("Only archived workspaces can be restored.")
    return _transition(
        workspace=workspace,
        actor=actor,
        action="workspace.restored",
        status_value=Workspace.Status.ACTIVE,
        # Same permission as archive_workspace: whoever may not archive may
        # not undo an archive either.
        permission="workspace.archive",
    )


@transaction.atomic
def suspend_workspace(*, workspace, actor):
    workspace = Workspace.objects.select_for_update().get(pk=workspace.pk)
    if workspace.status != Workspace.Status.ACTIVE:
        raise ValidationError("Only active workspaces can be suspended.")
    return _transition(
        workspace=workspace,
        actor=actor,
        action="workspace.suspended",
        status_value=Workspace.Status.SUSPENDED,
        permission="workspace.suspend",
    )


@transaction.atomic
def activate_workspace(*, workspace, actor):
    workspace = Workspace.objects.select_for_update().get(pk=workspace.pk)
    if workspace.status != Workspace.Status.SUSPENDED:
        raise ValidationError("Only suspended workspaces can be activated.")
    return _transition(
        workspace=workspace,
        actor=actor,
        action="workspace.activated",
        status_value=Workspace.Status.ACTIVE,
        permission="workspace.suspend",
        allow_suspended=True,
    )


@transaction.atomic
def delete_workspace(*, workspace, actor):
    workspace = Workspace.objects.select_for_update().get(pk=workspace.pk)
    require_membership(
        workspace=workspace,
        actor=actor,
        permission="workspace.archive",
        allow_archived=True,
    )
    if workspace.deleted_at:
        raise ValidationError("Workspace is already deleted.")
    workspace.deleted_at = timezone.now()
    workspace.save(update_fields=("deleted_at", "updated_at"))
    write_audit(
        workspace=workspace, actor=actor, action="workspace.deleted", target=workspace
    )
    return workspace
