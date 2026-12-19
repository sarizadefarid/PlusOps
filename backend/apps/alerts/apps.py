from django.apps import AppConfig


class AlertsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.alerts"

    def ready(self):
        from apps.common.signals import (
            issue_priority_changed,
            issue_reopened,
            issue_status_changed,
        )
        from apps.alerts.handlers import (
            on_issue_priority_changed,
            on_issue_reopened,
            on_issue_status_changed,
        )

        issue_priority_changed.connect(
            on_issue_priority_changed,
            dispatch_uid="alerts.on_issue_priority_changed",
        )
        issue_reopened.connect(
            on_issue_reopened, dispatch_uid="alerts.on_issue_reopened"
        )
        issue_status_changed.connect(
            on_issue_status_changed,
            dispatch_uid="alerts.on_issue_status_changed",
        )
