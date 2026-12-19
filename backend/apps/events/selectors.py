from django.db.models import Count, Q

from .models import Event


def get_project_events(*, project, filters=None):
    filters = filters or {}
    qs = Event.objects.filter(project=project).select_related("project", "environment")
    allowed = (
        "environment_id",
        "category",
        "level",
        "event_type",
        "release",
        "sdk_name",
    )
    for key in allowed:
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
