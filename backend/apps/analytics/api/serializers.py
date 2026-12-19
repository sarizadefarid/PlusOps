from rest_framework import serializers


class AnalyticsQuerySerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=False)
    environment_id = serializers.UUIDField(required=False)
    start = serializers.DateTimeField(required=False)
    end = serializers.DateTimeField(required=False)
    interval = serializers.ChoiceField(choices=("hour", "day", "week", "month"), required=False)
