from decimal import Decimal

from rest_framework import serializers

from apps.alerts.models import (
    AlertDelivery,
    AlertInstance,
    AlertRule,
    NotificationChannel,
)


class AlertRuleInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    description = serializers.CharField(
        required=False, allow_blank=True, max_length=1000
    )
    rule_type = serializers.ChoiceField(choices=AlertRule.Type.choices)
    project_id = serializers.UUIDField(required=False, allow_null=True)
    environment_id = serializers.UUIDField(required=False, allow_null=True)
    operator = serializers.ChoiceField(
        choices=AlertRule.Operator.choices, required=False
    )
    threshold = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False
    )
    evaluation_window = serializers.IntegerField(
        min_value=1, max_value=10080, required=False
    )
    severity = serializers.ChoiceField(
        choices=AlertRule.Severity.choices, required=False
    )
    cooldown_period = serializers.IntegerField(
        min_value=0, max_value=10080, required=False
    )
    minimum_sample = serializers.IntegerField(
        min_value=1, max_value=1000000, required=False
    )
    channel_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True
    )

    def validate(self, attrs):
        rule_type = attrs.get("rule_type")
        threshold = attrs.get("threshold", Decimal(1))
        if threshold <= 0:
            raise serializers.ValidationError(
                {"threshold": "Must be greater than zero."}
            )
        if rule_type == AlertRule.Type.ERROR_RATE and threshold > 100:
            raise serializers.ValidationError(
                {"threshold": "Cannot exceed 100 percent."}
            )
        if (
            rule_type in (AlertRule.Type.ERROR_COUNT, AlertRule.Type.ISSUE_OCCURRENCES)
            and threshold != threshold.to_integral_value()
        ):
            raise serializers.ValidationError(
                {"threshold": "Count thresholds must be whole numbers."}
            )
        return attrs


class AlertRuleUpdateSerializer(AlertRuleInputSerializer):
    name = serializers.CharField(max_length=150, required=False)
    rule_type = serializers.ChoiceField(choices=AlertRule.Type.choices, required=False)

    def validate(self, attrs):
        rule = self.instance
        rule_type = attrs.get("rule_type", rule.rule_type)
        threshold = attrs.get("threshold", rule.threshold)
        if threshold <= 0:
            raise serializers.ValidationError(
                {"threshold": "Must be greater than zero."}
            )
        if rule_type == AlertRule.Type.ERROR_RATE and threshold > 100:
            raise serializers.ValidationError(
                {"threshold": "Cannot exceed 100 percent."}
            )
        if (
            rule_type in (AlertRule.Type.ERROR_COUNT, AlertRule.Type.ISSUE_OCCURRENCES)
            and threshold != threshold.to_integral_value()
        ):
            raise serializers.ValidationError(
                {"threshold": "Count thresholds must be whole numbers."}
            )
        return attrs


class AlertRuleSerializer(serializers.ModelSerializer):
    workspace_id = serializers.ReadOnlyField()
    project_id = serializers.ReadOnlyField()
    environment_id = serializers.ReadOnlyField()
    created_by_id = serializers.ReadOnlyField()
    channel_ids = serializers.SerializerMethodField()

    class Meta:
        model = AlertRule
        fields = (
            "id",
            "workspace_id",
            "project_id",
            "environment_id",
            "name",
            "description",
            "rule_type",
            "operator",
            "threshold",
            "evaluation_window",
            "minimum_sample",
            "severity",
            "status",
            "cooldown_period",
            "channel_ids",
            "created_by_id",
            "last_evaluated_at",
            "created_at",
            "updated_at",
        )

    def get_channel_ids(self, obj):
        # .all() reuses the selector's prefetch; values_list() would issue one
        # query per rule in a list response.
        return [channel.pk for channel in obj.channels.all()]


class NotificationChannelInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    channel_type = serializers.ChoiceField(choices=NotificationChannel.Type.choices)
    email = serializers.EmailField(required=False, allow_blank=True)
    webhook_url = serializers.URLField(
        required=False, allow_blank=True, max_length=2048, write_only=True
    )


class NotificationChannelUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, required=False)
    email = serializers.EmailField(required=False, allow_blank=True)
    webhook_url = serializers.URLField(
        required=False, allow_blank=True, max_length=2048, write_only=True
    )
    active = serializers.BooleanField(required=False)


class NotificationChannelSerializer(serializers.ModelSerializer):
    webhook_configured = serializers.SerializerMethodField()
    created_by_id = serializers.ReadOnlyField()

    class Meta:
        model = NotificationChannel
        fields = (
            "id",
            "name",
            "channel_type",
            "email",
            "webhook_configured",
            "active",
            "created_by_id",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_webhook_configured(self, obj):
        return bool(obj.webhook_url_encrypted)


class AlertInstanceSerializer(serializers.ModelSerializer):
    rule_id = serializers.ReadOnlyField()
    rule_name = serializers.CharField(source="rule.name", read_only=True)
    rule_type = serializers.CharField(source="rule.rule_type", read_only=True)
    severity = serializers.CharField(source="rule.severity", read_only=True)

    class Meta:
        model = AlertInstance
        fields = (
            "id",
            "rule_id",
            "rule_name",
            "rule_type",
            "severity",
            "status",
            "deduplication_key",
            "triggered_at",
            "resolved_at",
            "last_evaluated_at",
            "trigger_value",
            "context",
            "created_at",
            "updated_at",
        )


class AlertDeliverySerializer(serializers.ModelSerializer):
    channel_id = serializers.ReadOnlyField()
    channel_name = serializers.CharField(source="channel.name", read_only=True)
    channel_type = serializers.CharField(source="channel.channel_type", read_only=True)

    class Meta:
        model = AlertDelivery
        fields = (
            "id",
            "channel_id",
            "channel_name",
            "channel_type",
            "status",
            "attempts",
            "last_attempt_at",
            "delivered_at",
            "next_attempt_at",
            "error_message",
            "created_at",
            "updated_at",
        )
