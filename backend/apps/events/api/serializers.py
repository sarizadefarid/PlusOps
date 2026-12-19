from rest_framework import serializers

from apps.events.models import Event


class EventIngestSerializer(serializers.Serializer):
    event_type = serializers.CharField(max_length=120)
    category = serializers.ChoiceField(choices=Event.Category.choices)
    level = serializers.ChoiceField(
        choices=Event.Level.choices, required=False, allow_blank=True
    )
    message = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    payload = serializers.JSONField(required=False, default=dict)
    context = serializers.JSONField(required=False, default=dict)
    occurred_at = serializers.DateTimeField(required=False)
    external_id = serializers.CharField(
        max_length=200, required=False, allow_blank=False
    )
    release = serializers.CharField(max_length=120, required=False, allow_blank=True)
    sdk_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    sdk_version = serializers.CharField(max_length=64, required=False, allow_blank=True)


class EventSerializer(serializers.ModelSerializer):
    environment_name = serializers.CharField(source="environment.name", read_only=True)

    class Meta:
        model = Event
        fields = (
            "id",
            "project",
            "environment",
            "environment_name",
            "event_type",
            "category",
            "level",
            "message",
            "payload",
            "context",
            "occurred_at",
            "received_at",
            "external_id",
            "release",
            "sdk_name",
            "sdk_version",
        )
        read_only_fields = fields


class BatchIngestSerializer(serializers.Serializer):
    # Items are intentionally validated independently by the service so one
    # malformed event does not reject the entire batch.
    events = serializers.ListField(
        child=serializers.JSONField(), allow_empty=False, max_length=100
    )
