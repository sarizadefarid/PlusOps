from rest_framework import serializers

from apps.workspaces.models import Membership


class MembershipSerializer(serializers.ModelSerializer):
    user_id = serializers.ReadOnlyField()
    email = serializers.EmailField(source="user.email", read_only=True)
    workspace_id = serializers.ReadOnlyField()
    role_id = serializers.ReadOnlyField()
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = Membership
        fields = ("id", "workspace_id", "user_id", "email", "role_id", "role_name", "status", "is_owner", "joined_at", "created_at", "removed_at", "left_at", "suspended_at")


class ChangeMemberRoleSerializer(serializers.Serializer):
    role_id = serializers.UUIDField()


class TransferOwnershipSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()
