from datetime import UTC, timedelta

from django.db.models import Count, Q
from django.db.models.functions import TruncDay, TruncHour, TruncMonth, TruncWeek

from apps.events.models import Event
from apps.issues.models import Issue
from apps.projects.models import Environment, Project

ERROR_LEVELS = (Event.Level.ERROR, Event.Level.FATAL)
TRUNCATORS = {
    "hour": TruncHour,
    "day": TruncDay,
    "week": TruncWeek,
    "month": TruncMonth,
}


def scoped_querysets(
    *, workspace, project_id=None, environment_id=None, start=None, end=None
):
    projects = Project.objects.filter(workspace=workspace, deleted_at__isnull=True)
    if project_id:
        projects = projects.filter(pk=project_id)
    environments = Environment.objects.filter(project__in=projects)
    if environment_id:
        environments = environments.filter(pk=environment_id)
    events = Event.objects.filter(project__in=projects, environment__in=environments)
    issues = Issue.objects.filter(project__in=projects, environment__in=environments)
    if start:
        events = events.filter(occurred_at__gte=start)
        issues = issues.filter(first_seen__gte=start)
    if end:
        events = events.filter(occurred_at__lt=end)
        issues = issues.filter(first_seen__lt=end)
    return projects, environments, events, issues


def overview(*, workspace, project_id=None, environment_id=None, start=None, end=None):
    projects, environments, events, issues = scoped_querysets(
        workspace=workspace,
        project_id=project_id,
        environment_id=environment_id,
        start=start,
        end=end,
    )
    event_totals = events.aggregate(
        total=Count("id"),
        errors=Count("id", filter=Q(level__in=ERROR_LEVELS)),
        warnings=Count("id", filter=Q(level=Event.Level.WARNING)),
    )
    issue_totals = issues.aggregate(
        total=Count("id"),
        unresolved=Count("id", filter=Q(status=Issue.Status.UNRESOLVED)),
        resolved=Count("id", filter=Q(status=Issue.Status.RESOLVED)),
        ignored=Count("id", filter=Q(status=Issue.Status.IGNORED)),
        critical=Count("id", filter=Q(priority=Issue.Priority.CRITICAL)),
    )
    total = event_totals["total"] or 0
    return {
        "events": {
            **event_totals,
            "error_rate": round((event_totals["errors"] or 0) * 100 / total, 2)
            if total
            else 0.0,
        },
        "issues": issue_totals,
        "scope": {
            "project_count": projects.count(),
            "environment_count": environments.count(),
        },
        "range": {
            "start": start,
            "end": end,
            "event_timestamp": "occurred_at",
            "issue_timestamp": "first_seen",
        },
    }


def timeseries(
    *, workspace, interval, start, end, project_id=None, environment_id=None
):
    # Buckets are truncated in UTC, so the cursor must walk in UTC as well.
    # The API hands over datetimes in TIME_ZONE (Asia/Baku); without this the
    # day/week/month cursors never match a bucket and every row is 0 (BUG-01).
    start = start.astimezone(UTC)
    end = end.astimezone(UTC)
    _, _, events, issues = scoped_querysets(
        workspace=workspace, project_id=project_id, environment_id=environment_id
    )
    truncate = TRUNCATORS[interval]
    event_rows = (
        events.filter(occurred_at__gte=start, occurred_at__lt=end)
        .annotate(bucket=truncate("occurred_at", tzinfo=UTC))
        .values("bucket")
        .annotate(
            total=Count("id"),
            errors=Count("id", filter=Q(level__in=ERROR_LEVELS)),
            warnings=Count("id", filter=Q(level=Event.Level.WARNING)),
        )
        .order_by("bucket")
    )
    issue_rows = (
        issues.filter(first_seen__gte=start, first_seen__lt=end)
        .annotate(bucket=truncate("first_seen", tzinfo=UTC))
        .values("bucket")
        .annotate(new=Count("id"))
        .order_by("bucket")
    )
    resolved_rows = Issue.objects.filter(
        project__in=workspace.projects.filter(deleted_at__isnull=True)
    ).exclude(resolved_at__isnull=True, status=Issue.Status.RESOLVED)
    if project_id:
        resolved_rows = resolved_rows.filter(project_id=project_id)
    if environment_id:
        resolved_rows = resolved_rows.filter(environment_id=environment_id)
    resolved_rows = (
        resolved_rows.filter(resolved_at__gte=start, resolved_at__lt=end)
        .annotate(bucket=truncate("resolved_at", tzinfo=UTC))
        .values("bucket")
        .annotate(resolved=Count("id"))
        .order_by("bucket")
    )
    event_map = {row["bucket"]: row for row in event_rows}
    issue_map = {row["bucket"]: row for row in issue_rows}
    resolved_map = {row["bucket"]: row["resolved"] for row in resolved_rows}
    step = {
        "hour": timedelta(hours=1),
        "day": timedelta(days=1),
        "week": timedelta(days=7),
        "month": None,
    }[interval]
    cursor = (
        start.replace(minute=0, second=0, microsecond=0)
        if interval == "hour"
        else start.replace(hour=0, minute=0, second=0, microsecond=0)
    )
    if interval == "week":
        cursor -= timedelta(days=cursor.weekday())
    if interval == "month":
        cursor = cursor.replace(day=1)
    rows = []
    while cursor < end:
        row = event_map.get(cursor, {})
        ir = issue_map.get(cursor, {})
        rows.append(
            {
                "bucket": cursor,
                "events": row.get("total", 0),
                "errors": row.get("errors", 0),
                "warnings": row.get("warnings", 0),
                "new_issues": ir.get("new", 0),
                "resolved_issues": resolved_map.get(cursor, 0),
                "error_rate": round(row.get("errors", 0) * 100 / row.get("total", 1), 2)
                if row.get("total", 0)
                else 0.0,
            }
        )
        if interval == "month":
            cursor = cursor.replace(
                year=cursor.year + (cursor.month == 12),
                month=1 if cursor.month == 12 else cursor.month + 1,
            )
        else:
            cursor += step
    return rows


def event_breakdowns(
    *, workspace, project_id=None, environment_id=None, start=None, end=None
):
    _, _, events, _ = scoped_querysets(
        workspace=workspace,
        project_id=project_id,
        environment_id=environment_id,
        start=start,
        end=end,
    )
    return {
        "levels": list(
            events.values("level").annotate(count=Count("id")).order_by("level")
        ),
        "categories": list(
            events.values("category").annotate(count=Count("id")).order_by("category")
        ),
        "types": list(
            events.values("event_type")
            .annotate(count=Count("id"))
            .order_by("-count", "event_type")[:20]
        ),
    }


def issue_breakdowns(*, workspace, project_id=None, environment_id=None):
    _, _, _, issues = scoped_querysets(
        workspace=workspace, project_id=project_id, environment_id=environment_id
    )
    return {
        "statuses": list(
            issues.values("status").annotate(count=Count("id")).order_by("status")
        ),
        "priorities": list(
            issues.values("priority").annotate(count=Count("id")).order_by("priority")
        ),
        "top": list(
            issues.order_by("-occurrence_count", "-last_seen", "id").values(
                "id",
                "project_id",
                "environment_id",
                "title",
                "status",
                "priority",
                "occurrence_count",
                "last_seen",
            )[:20]
        ),
        "recent": list(
            issues.order_by("-created_at", "id").values(
                "id", "project_id", "title", "created_at"
            )[:20]
        ),
        "recently_resolved": list(
            issues.filter(status=Issue.Status.RESOLVED)
            .order_by("-resolved_at", "id")
            .values("id", "project_id", "title", "resolved_at")[:20]
        ),
    }


def project_comparison(*, workspace, project_id=None, start=None, end=None):
    projects, _, events, issues = scoped_querysets(
        workspace=workspace, project_id=project_id, start=start, end=end
    )
    event_counts = {
        row["project_id"]: row
        for row in events.values("project_id")
        .annotate(
            total=Count("id"), errors=Count("id", filter=Q(level__in=ERROR_LEVELS))
        )
    }
    issue_counts = {
        row["project_id"]: row
        for row in issues.values("project_id")
        .annotate(
            total=Count("id"),
            unresolved=Count("id", filter=Q(status=Issue.Status.UNRESOLVED)),
            critical=Count("id", filter=Q(priority=Issue.Priority.CRITICAL)),
        )
    }
    rows = []
    for project in projects.order_by("name", "id"):
        counts = event_counts.get(project.pk, {})
        issue_row = issue_counts.get(project.pk, {})
        total, errors = counts.get("total", 0), counts.get("errors", 0)
        rows.append(
            {
                "project_id": project.pk,
                "project_name": project.name,
                "events": total,
                "errors": errors,
                "error_rate": round(errors * 100 / total, 2) if total else 0.0,
                "issues": issue_row.get("total", 0),
                "unresolved_issues": issue_row.get("unresolved", 0),
                "critical_issues": issue_row.get("critical", 0),
            }
        )
    return sorted(
        rows, key=lambda r: (-r["errors"], -r["issues"], str(r["project_id"]))
    )


def environment_comparison(*, workspace, project_id=None, start=None, end=None):
    _, environments, events, issues = scoped_querysets(
        workspace=workspace, project_id=project_id, start=start, end=end
    )
    event_counts = {
        row["environment_id"]: row
        for row in events.values("environment_id")
        .annotate(
            total=Count("id"), errors=Count("id", filter=Q(level__in=ERROR_LEVELS))
        )
    }
    issue_counts = {
        row["environment_id"]: row
        for row in issues.values("environment_id")
        .annotate(
            total=Count("id"),
            unresolved=Count("id", filter=Q(status=Issue.Status.UNRESOLVED)),
            critical=Count("id", filter=Q(priority=Issue.Priority.CRITICAL)),
        )
    }
    rows = []
    for env in environments.order_by("name", "id"):
        counts = event_counts.get(env.pk, {})
        issue_row = issue_counts.get(env.pk, {})
        total, errors = counts.get("total", 0), counts.get("errors", 0)
        rows.append(
            {
                "environment_id": env.pk,
                "name": env.name,
                "project_id": env.project_id,
                "events": total,
                "errors": errors,
                "error_rate": round(errors * 100 / total, 2) if total else 0.0,
                "issues": issue_row.get("total", 0),
                "unresolved_issues": issue_row.get("unresolved", 0),
                "critical_issues": issue_row.get("critical", 0),
            }
        )
    return rows
