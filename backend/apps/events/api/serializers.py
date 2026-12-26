from datetime import timedelta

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


class EventFilterSerializer(serializers.Serializer):
    environment_id = serializers.UUIDField(required=False)
    category = serializers.ChoiceField(choices=Event.Category.choices, required=False)
    level = serializers.ChoiceField(choices=Event.Level.choices, required=False)
    event_type = serializers.CharField(required=False, max_length=120)
    from_date = serializers.DateTimeField(source="from", required=False)
    to_date = serializers.DateTimeField(source="to", required=False)
    release = serializers.CharField(required=False, max_length=120)
    sdk_name = serializers.CharField(required=False, max_length=100)
    search = serializers.CharField(required=False, max_length=200)
    ordering = serializers.ChoiceField(
        choices=(
            "received_at", "-received_at", "occurred_at", "-occurred_at"
        ),
        required=False,
    )

    def validate(self, attrs):
        start, end = attrs.get("from"), attrs.get("to")
        if (start is None) != (end is None):
            raise serializers.ValidationError(
                {"date_range": "Provide both from and to timestamps."}
            )
        if start is not None:
            if start > end:
                raise serializers.ValidationError({"to": "Must be after from."})
            if end - start > timedelta(days=366):
                raise serializers.ValidationError(
                    {"date_range": "Event queries cannot span more than 366 days."}
                )
        return attrs


class WorkspaceEventFilterSerializer(EventFilterSerializer):
    """Filters for the workspace-wide event list: every project filter plus an
    optional project narrowing. The view resolves project_id inside the URL's
    workspace, so a foreign project ID is a 404, never a data leak."""

    project_id = serializers.UUIDField(required=False)
