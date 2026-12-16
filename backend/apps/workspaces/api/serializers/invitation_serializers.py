from rest_framework import serializers

from apps.workspaces.models import Invitation


class InvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role_id = serializers.UUIDField()


class InvitationRoleSerializer(serializers.Serializer):
    role_id = serializers.UUIDField()


class AcceptInvitationSerializer(serializers.Serializer):
    token = serializers.CharField(trim_whitespace=True)


class InvitationSerializer(serializers.ModelSerializer):
    role_id = serializers.ReadOnlyField()
    invited_by_id = serializers.ReadOnlyField()
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = Invitation
        fields = ("id", "email", "role_id", "role_name", "status", "invited_by_id", "expires_at", "created_at", "accepted_at", "revoked_at")


class InvitationCreatedSerializer(InvitationSerializer):
    token = serializers.CharField(read_only=True)
