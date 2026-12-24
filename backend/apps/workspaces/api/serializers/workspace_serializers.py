from rest_framework import serializers

from apps.workspaces.models import Workspace


class WorkspaceSerializer(serializers.ModelSerializer):
    created_by = serializers.ReadOnlyField(source="created_by_id")

    class Meta:
        model = Workspace
        fields = ("id", "name", "slug", "description", "website", "logo", "timezone", "created_by", "status", "created_at", "updated_at", "deleted_at")
        read_only_fields = ("id", "created_by", "status", "created_at", "updated_at", "deleted_at")


class WorkspaceCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    slug = serializers.SlugField(max_length=150)
    description = serializers.CharField(required=False, allow_blank=True)
    website = serializers.URLField(required=False, allow_blank=True)
    logo = serializers.CharField(required=False, allow_blank=True, max_length=500)
    timezone = serializers.CharField(required=False, default="UTC", max_length=64)


class WorkspaceListQuerySerializer(serializers.Serializer):
    """``search``: case-insensitive partial match on name or slug; empty means none."""

    search = serializers.CharField(required=False, allow_blank=True, max_length=150)
