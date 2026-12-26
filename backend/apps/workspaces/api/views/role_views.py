from rest_framework import status
from rest_framework.response import Response

from apps.workspaces.api.serializers import (
    AssignPermissionsSerializer, PermissionSerializer, RoleCreateSerializer,
    RoleSerializer, RoleUpdateSerializer,
)
from apps.workspaces.selectors.role_selectors import get_workspace_roles
from apps.workspaces.services import role_service
from .base import WorkspaceAPIView


class WorkspaceRoleListView(WorkspaceAPIView):
    permission_map = {"get": "role.read", "post": "role.create"}
    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "role.read")
        return self.paginate(get_workspace_roles(workspace=workspace).prefetch_related("permissions"), RoleSerializer)

    def post(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        serializer = RoleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = role_service.create_custom_role(workspace=workspace, actor=request.user, **serializer.validated_data)
        return Response(RoleSerializer(role).data, status=status.HTTP_201_CREATED)


class WorkspaceRoleDetailView(WorkspaceAPIView):
    permission_map = {"patch": "role.update", "delete": "role.delete"}
    def patch(self, request, workspace_id, role_id):
        workspace = self.get_workspace(workspace_id)
        serializer = RoleUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        role = role_service.update_custom_role(workspace=workspace, actor=request.user, role_id=role_id, **serializer.validated_data)
        return Response(RoleSerializer(role).data)

    def delete(self, request, workspace_id, role_id):
        workspace = self.get_workspace(workspace_id)
        role_service.delete_custom_role(workspace=workspace, actor=request.user, role_id=role_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceRolePermissionsView(WorkspaceAPIView):
    permission_map = {"get": "role.read", "put": "role.update"}
    def get(self, request, workspace_id, role_id):
        workspace = self.get_workspace(workspace_id)
        # The service authorizes role.read and scopes the role lookup to this
        # workspace (built-in roles plus this workspace's custom roles).
        permissions = role_service.get_role_permissions(workspace=workspace, actor=request.user, role_id=role_id)
        return Response(PermissionSerializer(permissions, many=True).data)

    def put(self, request, workspace_id, role_id):
        workspace = self.get_workspace(workspace_id)
        serializer = AssignPermissionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = role_service.assign_permissions(
            workspace=workspace, actor=request.user, role_id=role_id,
            codenames=serializer.validated_data["permissions"],
        )
        return Response(RoleSerializer(role).data)
