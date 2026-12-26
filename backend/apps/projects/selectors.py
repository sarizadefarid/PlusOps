from django.db.models import Exists, OuterRef, Prefetch, Q

from .models import APIKey, Environment, Project


PROJECT_SEARCH_MAX_LENGTH = 150


def _search_projects(queryset, search):
    """Case-insensitive partial match on the project's name or platform."""
    term = (search or "").strip()[:PROJECT_SEARCH_MAX_LENGTH]
    if not term:
        return queryset
    return queryset.filter(Q(name__icontains=term) | Q(platform__icontains=term))


def _with_environments(queryset):
    active_environment_keys = APIKey.objects.filter(
        environment=OuterRef("pk"), revoked_at__isnull=True
    )
    environments = Environment.objects.annotate(
        has_active_api_key=Exists(active_environment_keys)
    )
    return queryset.select_related("workspace", "created_by").prefetch_related(
        Prefetch("environments", queryset=environments)
    )


def get_deleted_workspace_projects(*, workspace, search=None):
    """Soft-deleted projects of ``workspace``, most recently deleted first."""
    queryset = Project.objects.filter(workspace=workspace, deleted_at__isnull=False)
    queryset = _search_projects(queryset, search)
    return _with_environments(queryset).order_by("-deleted_at", "id")


def get_workspace_projects(
    *, workspace, include_archived=False, include_deleted=False, search=None
):
    queryset = Project.objects.filter(workspace=workspace)
    if not include_deleted:
        queryset = queryset.filter(deleted_at__isnull=True)
    if not include_archived:
        queryset = queryset.filter(status=Project.Status.ACTIVE)
    queryset = _search_projects(queryset, search)
    return _with_environments(queryset)


def get_project(
    *, workspace, project_id, include_archived=False, include_deleted=False
):
    queryset = Project.objects.filter(workspace=workspace, pk=project_id)
    if not include_deleted:
        queryset = queryset.filter(deleted_at__isnull=True)
    if not include_archived:
        queryset = queryset.filter(status=Project.Status.ACTIVE)
    active_environment_keys = APIKey.objects.filter(
        environment=OuterRef("pk"), revoked_at__isnull=True
    )
    environments = Environment.objects.annotate(
        has_active_api_key=Exists(active_environment_keys)
    )
    return (
        queryset.select_related("workspace", "created_by")
        .prefetch_related(Prefetch("environments", queryset=environments))
        .first()
    )


def get_project_environments(*, project):
    active_keys = APIKey.objects.filter(
        environment=OuterRef("pk"), revoked_at__isnull=True
    )
    return (
        Environment.objects.filter(project=project)
        .annotate(has_active_api_key=Exists(active_keys))
        .order_by("name")
    )


def get_environment(*, project, environment_id=None, name=None):
    queryset = Environment.objects.filter(project=project)
    if environment_id is not None:
        queryset = queryset.filter(pk=environment_id)
    if name is not None:
        queryset = queryset.filter(name=name)
    return queryset.first()


def get_active_api_key_metadata(*, environment):
    return (
        APIKey.objects.filter(environment=environment, revoked_at__isnull=True)
        .values("id", "environment_id", "created_at")
        .first()
    )


def count_billable_projects(*, workspace):
    return Project.objects.filter(
        workspace=workspace,
        deleted_at__isnull=True,
        status__in=(Project.Status.ACTIVE, Project.Status.ARCHIVED),
    ).count()
