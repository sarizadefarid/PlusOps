from django.apps import AppConfig


class IssuesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.issues"

    def ready(self):
        from apps.common.signals import event_ingested
        from apps.issues.handlers import group_ingested_event

        event_ingested.connect(
            group_ingested_event,
            dispatch_uid="issues.group_ingested_event",
        )
