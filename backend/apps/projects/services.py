import hashlib
import secrets

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.common.audit import write_audit
from apps.workspaces.models import Workspace
from apps.workspaces.services.common import require_membership

from . import selectors
from .models import APIKey, Environment, Project

PROJECT_LIMIT = 5


class ProjectConflict(APIException):
    status_code = 409
    default_detail = "The requested project operation conflicts with current data."
    default_code = "project_conflict"


def _lock_project(*, project):
    locked = (
        Project.objects.select_for_update()
        .select_related("workspace")
        .filter(pk=project.pk)
        .first()
    )
    if locked is None:
        raise NotFound("Project not found.")
    return locked


def _workspace_for_update(*, workspace):
    locked = Workspace.objects.select_for_update().filter(pk=workspace.pk).first()
    if locked is None:
        raise NotFound("Workspace not found.")
    if locked.deleted_at is not None or locked.status != Workspace.Status.ACTIVE:
        raise ValidationError("Workspace is not available for project changes.")
    return locked


def _require_project_permission(*, workspace, actor, permission):
    return require_membership(workspace=workspace, actor=actor, permission=permission)


def _ensure_capacity(*, workspace, adding=1):
    used = selectors.count_billable_projects(workspace=workspace)
    if used + adding > PROJECT_LIMIT:
        raise ProjectConflict(
            f"Workspace project limit of {PROJECT_LIMIT} has been reached."
        )


def _new_secret():
    plaintext = secrets.token_urlsafe(32)
    return plaintext, hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def _audit(*, workspace, actor, action, target, **metadata):
    # Audit entries never carry key material: only IDs, names and counts.
    write_audit(
        workspace=workspace,
        actor=actor,
        action=action,
        target=target,
        metadata=metadata,
    )


def _audit_key(*, environment, actor, action, api_key, **metadata):
    project = environment.project
    _audit(
        workspace=project.workspace,
        actor=actor,
        action=action,
        target=api_key,
        project_id=str(project.pk),
        environment=environment.name,
        **metadata,
    )


def _disable_project_keys(*, project):
    return APIKey.objects.filter(
        environment__project=project, revoked_at__isnull=True
    ).update(revoked_at=timezone.now())


@transaction.atomic
def create_project(*, workspace, actor, name, platform, description="", website_url=""):
    workspace = _workspace_for_update(workspace=workspace)
    _require_project_permission(
        workspace=workspace, actor=actor, permission="project.create"
    )
    _ensure_capacity(workspace=workspace)
    if Project.objects.filter(
        workspace=workspace, name=name, deleted_at__isnull=True
    ).exists():
        raise ProjectConflict(
            "A project with this name already exists in the workspace."
        )
    try:
        project = Project.objects.create(
            workspace=workspace,
            created_by=actor,
            name=name,
            description=description,
            website_url=website_url,
            platform=platform,
        )
        plaintext_keys = {}
        for environment_name, _ in Environment.Name.choices:
            environment = Environment.objects.create(
                project=project, name=environment_name
            )
            plaintext_keys[environment_name] = _create_api_key_record(
                environment=environment
            )[1]
    except IntegrityError as exc:
        raise ProjectConflict(
            "Project data conflicts with an existing record."
        ) from exc
    _audit(
        workspace=workspace,
        actor=actor,
        action="project.created",
        target=project,
        name=project.name,
        environments=sorted(plaintext_keys),
    )
    return project, plaintext_keys


@transaction.atomic
def update_project(*, project, actor, **changes):
    project = _lock_project(project=project)
    _require_project_permission(
        workspace=project.workspace, actor=actor, permission="workspace.update"
    )
    if project.deleted_at is not None or project.status != Project.Status.ACTIVE:
        raise ValidationError("Only active projects can be updated.")
    allowed = {"name", "description", "website_url", "platform"}
    unknown = set(changes) - allowed
    if unknown:
        raise ValidationError(
            {field: "This field cannot be updated." for field in unknown}
        )
    try:
        for field, value in changes.items():
            setattr(project, field, value)
        project.save(update_fields=[*changes, "updated_at"])
    except IntegrityError as exc:
        raise ProjectConflict(
            "A project with this name already exists in the workspace."
        ) from exc
    _audit(
        workspace=project.workspace,
        actor=actor,
        action="project.updated",
        target=project,
        fields=sorted(changes),
    )
    return project


@transaction.atomic
def archive_project(*, project, actor):
    project = _lock_project(project=project)
    _require_project_permission(
        workspace=project.workspace, actor=actor, permission="workspace.update"
    )
    if project.deleted_at is not None or project.status != Project.Status.ACTIVE:
        raise ValidationError("Only active projects can be archived.")
    project.status = Project.Status.ARCHIVED
    project.save(update_fields=("status", "updated_at"))
    revoked = _disable_project_keys(project=project)
    _audit(
        workspace=project.workspace,
        actor=actor,
        action="project.archived",
        target=project,
        api_keys_revoked=revoked,
    )
    return project


@transaction.atomic
def restore_project(*, project, actor):
    project = _lock_project(project=project)
    workspace = _workspace_for_update(workspace=project.workspace)
    _require_project_permission(
        workspace=workspace, actor=actor, permission="workspace.update"
    )
    if project.deleted_at is not None or project.status != Project.Status.ARCHIVED:
        raise ValidationError("Only archived projects can be restored.")
    _ensure_capacity(workspace=workspace, adding=0)
    project.status = Project.Status.ACTIVE
    project.save(update_fields=("status", "updated_at"))
    _audit(
        workspace=workspace, actor=actor, action="project.restored", target=project
    )
    return project


@transaction.atomic
def soft_delete_project(*, project, actor):
    project = _lock_project(project=project)
    _require_project_permission(
        workspace=project.workspace, actor=actor, permission="workspace.update"
    )
    if project.deleted_at is not None:
        return project
    project.deleted_at = timezone.now()
    project.save(update_fields=("deleted_at", "updated_at"))
    revoked = _disable_project_keys(project=project)
    _audit(
        workspace=project.workspace,
        actor=actor,
        action="project.deleted",
        target=project,
        api_keys_revoked=revoked,
    )
    return project


@transaction.atomic
def restore_deleted_project(*, project, actor):
    project = _lock_project(project=project)
    workspace = _workspace_for_update(workspace=project.workspace)
    _require_project_permission(
        workspace=workspace, actor=actor, permission="workspace.update"
    )
    if project.deleted_at is None:
        raise ValidationError("Project is not soft-deleted.")
    _ensure_capacity(workspace=workspace)
    project.deleted_at = None
    project.status = Project.Status.ACTIVE
    try:
        project.save(update_fields=("deleted_at", "status", "updated_at"))
    except IntegrityError as exc:
        raise ProjectConflict(
            "A project with this name already exists in the workspace."
        ) from exc
    _audit(
        workspace=workspace,
        actor=actor,
        action="project.undeleted",
        target=project,
    )
    return project


def _create_api_key_record(*, environment):
    plaintext, key_hash = _new_secret()
    api_key = APIKey.objects.create(environment=environment, key_hash=key_hash)
    return api_key, plaintext


def _active_environment(*, environment, actor):
    project_id = (
        Environment.objects.filter(pk=environment.pk)
        .values_list("project_id", flat=True)
        .first()
    )
    if project_id is None:
        raise NotFound("Environment not found.")
    project = (
        Project.objects.select_for_update()
        .select_related("workspace")
        .filter(pk=project_id)
        .first()
    )
    if project is None:
        raise NotFound("Project not found.")
    environment = (
        Environment.objects.select_for_update()
        .filter(pk=environment.pk, project=project)
        .first()
    )
    if environment is None:
        raise NotFound("Environment not found.")
    _require_project_permission(
        workspace=project.workspace, actor=actor, permission="workspace.update"
    )
    if project.deleted_at is not None or project.status != Project.Status.ACTIVE:
        raise ValidationError("API keys can only be managed for active projects.")
    return environment


@transaction.atomic
def create_api_key(*, environment, actor):
    environment = _active_environment(environment=environment, actor=actor)
    if APIKey.objects.filter(environment=environment, revoked_at__isnull=True).exists():
        raise ProjectConflict(
            "This environment already has an active API key; rotate it instead."
        )
    try:
        api_key, plaintext = _create_api_key_record(environment=environment)
    except IntegrityError as exc:
        raise ProjectConflict(
            "This environment already has an active API key."
        ) from exc
    _audit_key(
        environment=environment, actor=actor, action="api_key.created", api_key=api_key
    )
    return api_key, plaintext


@transaction.atomic
def rotate_api_key(*, environment, actor):
    environment = _active_environment(environment=environment, actor=actor)
    current = (
        APIKey.objects.select_for_update()
        .filter(environment=environment, revoked_at__isnull=True)
        .first()
    )
    if current is None:
        raise ValidationError("There is no active API key to rotate.")
    current.revoked_at = timezone.now()
    current.save(update_fields=("revoked_at",))
    try:
        api_key, plaintext = _create_api_key_record(environment=environment)
    except IntegrityError as exc:
        raise ProjectConflict("Could not create the replacement API key.") from exc
    _audit_key(
        environment=environment,
        actor=actor,
        action="api_key.rotated",
        api_key=api_key,
        previous_key_id=str(current.pk),
    )
    return api_key, plaintext


@transaction.atomic
def revoke_api_key(*, environment, actor):
    environment = _active_environment(environment=environment, actor=actor)
    current = (
        APIKey.objects.select_for_update()
        .filter(environment=environment, revoked_at__isnull=True)
        .first()
    )
    if current is None:
        return None
    current.revoked_at = timezone.now()
    current.save(update_fields=("revoked_at",))
    _audit_key(
        environment=environment, actor=actor, action="api_key.revoked", api_key=current
    )
    return current
