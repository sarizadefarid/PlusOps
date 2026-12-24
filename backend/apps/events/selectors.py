from django.db.models import Count, Q

from apps.projects.models import Project

from .models import Event

FILTER_FIELDS = (
    "environment_id",
    "category",
    "level",
    "event_type",
    "release",
    "sdk_name",
)


def _filter_events(qs, filters):
    for key in FILTER_FIELDS:
        value = filters.get(key)
        if value not in (None, ""):
            qs = qs.filter(**{key: value})
    if filters.get("from"):
        qs = qs.filter(received_at__gte=filters["from"])
    if filters.get("to"):
        qs = qs.filter(received_at__lte=filters["to"])
    if filters.get("search"):
        term = filters["search"][:200]
        qs = qs.filter(Q(message__icontains=term) | Q(event_type__icontains=term))
    ordering = filters.get("ordering", "-received_at")
    if ordering.lstrip("-") not in ("received_at", "occurred_at"):
        ordering = "-received_at"
    return qs.order_by(ordering, "-id")


def get_project_events(*, project, filters=None):
    qs = Event.objects.filter(project=project).select_related("project", "environment")
    return _filter_events(qs, filters or {})


def get_workspace_events(*, workspace, filters=None):
    """Events of every active project in ``workspace``.

    Archived and soft-deleted projects are excluded, matching the per-project
    endpoint, which only resolves active projects. Callers narrow to a single
    project with ``project`` (already resolved inside this workspace).
    """
    filters = filters or {}
    qs = Event.objects.filter(
        project__workspace=workspace,
        project__deleted_at__isnull=True,
        project__status=Project.Status.ACTIVE,
    ).select_related("project", "environment")
    if filters.get("project") is not None:
        qs = qs.filter(project=filters["project"])
    return _filter_events(qs, filters)


def get_event(*, project, event_id):
    return (
        Event.objects.filter(project=project, pk=event_id)
        .select_related("environment")
        .first()
    )


def get_project_event_stats(*, project):
    return (
        Event.objects.filter(project=project)
        .values("category")
        .annotate(count=Count("id"))
        .order_by("category")
    )
