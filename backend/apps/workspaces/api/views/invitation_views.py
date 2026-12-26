from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.workspaces.api.serializers import (
    AcceptInvitationSerializer,
    InvitationCreateSerializer,
    InvitationRoleSerializer,
    InvitationSerializer,
    MembershipSerializer,
)
from apps.workspaces.selectors.invitation_selectors import get_workspace_invitations
from apps.workspaces.selectors.role_selectors import get_role_by_id
from apps.workspaces.services import invitation_service

from ..throttles import InvitationSendThrottle
from .base import WorkspaceAPIView


class WorkspaceInvitationListView(WorkspaceAPIView):
    permission_map = {"get": "member.read", "post": "member.invite"}
    throttle_classes = (InvitationSendThrottle,)

    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "member.read")
        return self.paginate(get_workspace_invitations(workspace=workspace), InvitationSerializer)

    def post(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = get_role_by_id(workspace=workspace, role_id=serializer.validated_data["role_id"])
        if role is None:
            raise NotFound("Role not found.")
        invitation = invitation_service.create_invitation(
            workspace=workspace, actor=request.user, email=serializer.validated_data["email"], role=role,
        )
        return Response(InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)


class ResendInvitationView(WorkspaceAPIView):
    permission_map = {"post": "member.invite"}
    throttle_classes = (InvitationSendThrottle,)

    def post(self, request, workspace_id, invitation_id):
        workspace = self.get_workspace(workspace_id)
        invitation = invitation_service.resend_invitation(
            workspace=workspace, actor=request.user, invitation_id=invitation_id
        )
        return Response(InvitationSerializer(invitation).data)


class AcceptInvitationView(WorkspaceAPIView):
    def post(self, request):
        serializer = AcceptInvitationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = invitation_service.accept_invitation(raw_token=serializer.validated_data["token"], user=request.user)
        return Response(MembershipSerializer(membership).data, status=status.HTTP_201_CREATED)


class RevokeInvitationView(WorkspaceAPIView):
    permission_map = {"post": "member.invite"}
    def post(self, request, workspace_id, invitation_id):
        workspace = self.get_workspace(workspace_id)
        invitation = invitation_service.revoke_invitation(workspace=workspace, actor=request.user, invitation_id=invitation_id)
        return Response(InvitationSerializer(invitation).data)


class ChangeInvitationRoleView(WorkspaceAPIView):
    permission_map = {"patch": "member.invite"}
    def patch(self, request, workspace_id, invitation_id):
        workspace = self.get_workspace(workspace_id)
        serializer = InvitationRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = get_role_by_id(workspace=workspace, role_id=serializer.validated_data["role_id"])
        if role is None:
            raise NotFound("Role not found.")
        invitation = invitation_service.change_invitation_role(
            workspace=workspace, actor=request.user, invitation_id=invitation_id, role=role,
        )
        return Response(InvitationSerializer(invitation).data)
