from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.workspaces.api.serializers import MembershipSerializer, ChangeMemberRoleSerializer, TransferOwnershipSerializer
from apps.workspaces.models import Membership
from apps.workspaces.selectors.membership_selectors import get_workspace_members
from apps.workspaces.selectors.role_selectors import get_role_by_id
from apps.workspaces.services import membership_service
from .base import WorkspaceAPIView


class WorkspaceMemberListView(WorkspaceAPIView):
    permission_map = {"get": "member.read"}
    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "member.read")
        return self.paginate(get_workspace_members(workspace=workspace).filter(status=Membership.Status.ACTIVE), MembershipSerializer)


class WorkspaceMemberDetailView(WorkspaceAPIView):
    permission_map = {"get": "member.read", "delete": "member.remove"}
    def get(self, request, workspace_id, membership_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "member.read")
        membership = get_workspace_members(workspace=workspace).filter(pk=membership_id, status=Membership.Status.ACTIVE).first()
        if membership is None:
            raise NotFound("Membership not found.")
        return Response(MembershipSerializer(membership).data)

    def delete(self, request, workspace_id, membership_id):
        workspace = self.get_workspace(workspace_id)
        membership = membership_service.remove_member(workspace=workspace, membership_id=membership_id, actor=request.user)
        return Response(MembershipSerializer(membership).data)


class LeaveWorkspaceView(WorkspaceAPIView):
    # Leaving needs only an active membership: a custom role without
    # member.read must still be able to leave (BUG-04).
    permission_map = {"post": None}
    def post(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace)
        membership = membership_service.leave_workspace(workspace=workspace, actor=request.user)
        return Response(MembershipSerializer(membership).data)


class ChangeMemberRoleView(WorkspaceAPIView):
    permission_map = {"patch": "member.change_role"}
    def patch(self, request, workspace_id, membership_id):
        workspace = self.get_workspace(workspace_id)
        serializer = ChangeMemberRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = get_role_by_id(workspace=workspace, role_id=serializer.validated_data["role_id"])
        if role is None:
            raise NotFound("Role not found.")
        membership = membership_service.change_member_role(workspace=workspace, membership_id=membership_id, role=role, actor=request.user)
        return Response(MembershipSerializer(membership).data)


class TransferOwnershipView(WorkspaceAPIView):
    permission_map = {"post": None}
    def post(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        serializer = TransferOwnershipSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = membership_service.transfer_ownership(
            workspace=workspace, target_membership_id=serializer.validated_data["membership_id"], actor=request.user,
        )
        return Response(MembershipSerializer(membership).data)
