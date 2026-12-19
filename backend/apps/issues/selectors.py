from django.db.models import Q

from .models import Issue


def project_issues(*, project, filters=None):
    filters = filters or {}
    qs = Issue.objects.filter(project=project).select_related(
        "project", "environment", "assigned_to"
    )
    for key in ("environment_id", "status", "priority", "assigned_to_id"):
        if filters.get(key) not in (None, ""):
            qs = qs.filter(**{key: filters[key]})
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
    if ordering.lstrip("-") not in (
        "first_seen",
        "last_seen",
        "occurrence_count",
        "priority",
        "status",
    ):
        ordering = "-last_seen"
    return qs.order_by(ordering, "-id")


def get_issue(*, project, issue_id):
    return (
        Issue.objects.filter(project=project, pk=issue_id)
        .select_related("project", "environment", "assigned_to")
        .first()
    )
