from rest_framework import serializers

from apps.projects.models import APIKey, Environment, Project


class EnvironmentSerializer(serializers.ModelSerializer):
    has_active_api_key = serializers.BooleanField(read_only=True)

    class Meta:
        model = Environment
        fields = (
            "id",
            "project",
            "name",
            "has_active_api_key",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class ProjectSerializer(serializers.ModelSerializer):
    created_by = serializers.ReadOnlyField(source="created_by_id")
    environments = EnvironmentSerializer(many=True, read_only=True)

    class Meta:
        model = Project
        fields = (
            "id",
            "workspace",
            "name",
            "description",
            "website_url",
            "platform",
            "status",
            "created_by",
            "created_at",
            "updated_at",
            "deleted_at",
            "environments",
        )
        read_only_fields = fields


class ProjectCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    description = serializers.CharField(required=False, allow_blank=True)
    website_url = serializers.URLField(required=False, allow_blank=True)
    platform = serializers.CharField(max_length=100)


class ProjectUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    website_url = serializers.URLField(required=False, allow_blank=True)
    platform = serializers.CharField(max_length=100, required=False)


class APIKeyCreatedSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    environment = serializers.UUIDField(source="environment_id")
    key = serializers.CharField()
    created_at = serializers.DateTimeField()


class APIKeyMetadataSerializer(serializers.ModelSerializer):
    class Meta:
        model = APIKey
        fields = ("id", "environment", "created_at", "revoked_at")
        read_only_fields = fields


class ProjectListQuerySerializer(serializers.Serializer):
    """Query parameters of the project list endpoints.

    ``search`` is a case-insensitive partial match on name or platform; an
    empty value means no search. ``include_archived`` keeps its original
    lenient parsing in the view and is not validated here.
    """

    search = serializers.CharField(required=False, allow_blank=True, max_length=150)
