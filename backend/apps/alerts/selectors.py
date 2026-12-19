from apps.alerts.models import (
    AlertDelivery,
    AlertInstance,
    AlertRule,
    NotificationChannel,
)


def get_rules(*, workspace, status=None):
    queryset = (
        AlertRule.objects.filter(workspace=workspace)
        .select_related("project", "environment", "created_by")
        .prefetch_related("channels")
    )
    if status:
        queryset = queryset.filter(status=status)
    return queryset


def get_rule(*, workspace, rule_id):
    return get_rules(workspace=workspace).filter(pk=rule_id).first()


def get_channels(*, workspace, active=None):
    queryset = NotificationChannel.objects.filter(workspace=workspace)
    if active is not None:
        queryset = queryset.filter(active=active)
    return queryset


def get_channel(*, workspace, channel_id):
    return NotificationChannel.objects.filter(
        workspace=workspace, pk=channel_id
    ).first()


def get_instances(*, workspace, status=None):
    queryset = AlertInstance.objects.filter(rule__workspace=workspace).select_related(
        "rule", "rule__project", "rule__environment"
    )
    if status:
        queryset = queryset.filter(status=status)
    return queryset


def get_instance(*, workspace, instance_id):
    return get_instances(workspace=workspace).filter(pk=instance_id).first()


def get_deliveries(*, workspace, instance):
    return AlertDelivery.objects.filter(
        instance=instance, instance__rule__workspace=workspace
    ).select_related("channel", "instance", "instance__rule")
