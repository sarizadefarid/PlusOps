from apps.issues.models import Issue, IssueActivity
from rest_framework import serializers


class IssueSerializer(serializers.ModelSerializer):
    class Meta:
        model = Issue
        fields = (
            "id",
            "project",
            "environment",
            "fingerprint",
            "fingerprint_version",
            "title",
            "culprit",
            "exception_type",
            "status",
            "priority",
            "first_seen",
            "last_seen",
            "occurrence_count",
            "affected_user_count",
            "assigned_to",
            "resolved_at",
            "ignored_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class AssignmentSerializer(serializers.Serializer):
    assigned_to = serializers.UUIDField(allow_null=True, required=True)


class PrioritySerializer(serializers.Serializer):
    priority = serializers.ChoiceField(choices=Issue.Priority.choices)


class ActivitySerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(
        source="actor.email", read_only=True, allow_null=True
    )

    class Meta:
        model = IssueActivity
        fields = (
            "id",
            "action",
            "previous_value",
            "new_value",
            "actor",
            "actor_email",
            "created_at",
        )
        read_only_fields = fields
