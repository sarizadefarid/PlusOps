from apps.issues.services import group_event


def group_ingested_event(sender, *, event, **kwargs):
    group_event(event)
