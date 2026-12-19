from datetime import timedelta

from rest_framework import serializers


class AnalyticsQuerySerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=False)
    environment_id = serializers.UUIDField(required=False)
    start = serializers.DateTimeField(required=False)
    end = serializers.DateTimeField(required=False)
    interval = serializers.ChoiceField(choices=("hour", "day", "week", "month"), required=False)

    def validate(self, attrs):
        start, end = attrs.get("start"), attrs.get("end")
        if (start is None) != (end is None):
            raise serializers.ValidationError(
                {"date_range": "Provide both start and end timestamps."}
            )
        if start is not None:
            if start >= end:
                raise serializers.ValidationError({"end": "Must be later than start."})
            if end - start > timedelta(days=366):
                raise serializers.ValidationError(
                    {"date_range": "Analytics date ranges cannot exceed 366 days."}
                )
        return attrs
