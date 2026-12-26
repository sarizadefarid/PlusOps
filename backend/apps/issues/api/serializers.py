from datetime import timedelta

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
    # accounts.User uses the project-wide BigAutoField primary key.
    assigned_to = serializers.IntegerField(allow_null=True, required=True, min_value=1)


class PrioritySerializer(serializers.Serializer):
    priority = serializers.ChoiceField(choices=Issue.Priority.choices)


class IssueFilterSerializer(serializers.Serializer):
    environment_id = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=Issue.Status.choices, required=False)
    priority = serializers.ChoiceField(choices=Issue.Priority.choices, required=False)
    # accounts.User uses the project-wide BigAutoField primary key.
    assigned_to_id = serializers.IntegerField(required=False, min_value=1)
    unassigned = serializers.BooleanField(required=False, default=False)
    first_seen = serializers.DateTimeField(required=False)
    last_seen = serializers.DateTimeField(required=False)
    search = serializers.CharField(required=False, max_length=200)
    ordering = serializers.ChoiceField(
        choices=(
            "first_seen", "-first_seen", "last_seen", "-last_seen",
            "occurrence_count", "-occurrence_count", "priority", "-priority",
            "status", "-status",
        ),
        required=False,
    )

    def validate(self, attrs):
        if attrs.get("unassigned") and attrs.get("assigned_to_id") is not None:
            raise serializers.ValidationError(
                {"unassigned": "Cannot be combined with assigned_to_id."}
            )
        start, end = attrs.get("first_seen"), attrs.get("last_seen")
        if start is not None and end is not None:
            if start > end:
                raise serializers.ValidationError(
                    {"last_seen": "Must be later than or equal to first_seen."}
                )
            if end - start > timedelta(days=366):
                raise serializers.ValidationError(
                    {"date_range": "Issue queries cannot span more than 366 days."}
                )
        return attrs


class WorkspaceIssueFilterSerializer(IssueFilterSerializer):
    """Filters for the workspace-wide issue list: every project filter plus an
    optional project narrowing. The view resolves project_id inside the URL's
    workspace, so a foreign project ID is a 404, never a data leak."""

    project_id = serializers.UUIDField(required=False)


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
