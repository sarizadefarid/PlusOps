from rest_framework import serializers

from apps.workspaces.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_id = serializers.ReadOnlyField()
    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = AuditLog
        fields = ("id", "actor_id", "actor_email", "action", "target_type", "target_id", "metadata", "created_at")
