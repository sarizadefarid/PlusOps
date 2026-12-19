from apps.issues.models import Issue


def on_issue_priority_changed(sender, *, issue, actor, **kwargs):
    from apps.alerts.services import process_critical_issue

    if issue.priority == Issue.Priority.CRITICAL:
        process_critical_issue(issue=issue)


def on_issue_reopened(sender, *, issue, activity, actor, **kwargs):
    from apps.alerts.services import process_issue_reopened

    process_issue_reopened(issue=issue, activity=activity)


def on_issue_status_changed(sender, *, issue, previous_status, actor, **kwargs):
    if issue.status == Issue.Status.UNRESOLVED:
        return
    from apps.alerts.services import resolve_issue_alerts

    resolve_issue_alerts(issue=issue)
