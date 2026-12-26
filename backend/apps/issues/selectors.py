from django.db.models import Case, IntegerField, Q, Value, When

from apps.projects.models import Project

from .models import Issue

ORDERING_FIELDS = (
    "first_seen",
    "last_seen",
    "occurrence_count",
    "priority",
    "status",
)


# Priority is stored as text, so ordering by the column would sort it
# alphabetically (critical, high, low, normal). Rank it by severity instead:
# "priority" runs low -> critical, "-priority" runs critical -> low (BUG-08).
PRIORITY_RANK = Case(
    *(
        When(priority=value, then=Value(rank))
        for rank, value in enumerate(
            (
                Issue.Priority.LOW,
                Issue.Priority.NORMAL,
                Issue.Priority.HIGH,
                Issue.Priority.CRITICAL,
            )
        )
    ),
    default=Value(-1),
    output_field=IntegerField(),
)


def _filter_issues(qs, filters):
    for key in ("environment_id", "status", "priority", "assigned_to_id"):
        if filters.get(key) not in (None, ""):
            qs = qs.filter(**{key: filters[key]})
    if filters.get("unassigned"):
        qs = qs.filter(assigned_to__isnull=True)
    if filters.get("first_seen"):
        qs = qs.filter(first_seen__gte=filters["first_seen"])
    if filters.get("last_seen"):
        qs = qs.filter(last_seen__lte=filters["last_seen"])
    if filters.get("search"):
        term = filters["search"][:200]
        qs = qs.filter(
            Q(title__icontains=term)
            | Q(exception_type__icontains=term)
            | Q(culprit__icontains=term)
        )
    ordering = filters.get("ordering", "-last_seen")
    if ordering.lstrip("-") not in ORDERING_FIELDS:
        ordering = "-last_seen"
    if ordering.lstrip("-") == "priority":
        rank = PRIORITY_RANK
        key = rank.desc() if ordering.startswith("-") else rank.asc()
        return qs.order_by(key, "-last_seen", "-id")
    return qs.order_by(ordering, "-id")


def project_issues(*, project, filters=None):
    qs = Issue.objects.filter(project=project).select_related(
        "project", "environment", "assigned_to"
    )
    return _filter_issues(qs, filters or {})


def workspace_issues(*, workspace, filters=None):
    """Issues of every active project in ``workspace``.

    Archived and soft-deleted projects are excluded, matching the per-project
    endpoint, which only resolves active projects. Callers narrow to a single
    project with ``project`` (already resolved inside this workspace).
    """
    filters = filters or {}
    qs = Issue.objects.filter(
        project__workspace=workspace,
        project__deleted_at__isnull=True,
        project__status=Project.Status.ACTIVE,
    ).select_related("project", "environment", "assigned_to")
    if filters.get("project") is not None:
        qs = qs.filter(project=filters["project"])
    return _filter_issues(qs, filters)


def get_issue(*, project, issue_id):
    return (
        Issue.objects.filter(project=project, pk=issue_id)
        .select_related("project", "environment", "assigned_to")
        .first()
    )
