from rest_framework import status
from rest_framework.response import Response

from apps.workspaces.selectors.workspace_selectors import get_user_workspaces
from apps.workspaces.services import workspace_service
from apps.workspaces.api.serializers import WorkspaceCreateSerializer, WorkspaceSerializer
from .base import WorkspaceAPIView


class WorkspaceCollectionView(WorkspaceAPIView):
    def get(self, request):
        return self.paginate(get_user_workspaces(user=request.user), WorkspaceSerializer)

    def post(self, request):
        serializer = WorkspaceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        workspace = workspace_service.create_workspace(
            owner=request.user, name=data["name"], slug=data["slug"],
            description=data.get("description", ""), website=data.get("website", ""),
            logo=data.get("logo", ""), timezone_name=data.get("timezone", "UTC"),
        )
        return Response(WorkspaceSerializer(workspace).data, status=status.HTTP_201_CREATED)


class WorkspaceDetailView(WorkspaceAPIView):
    permission_map = {"get": "workspace.read", "patch": "workspace.update", "delete": "workspace.archive"}
    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "workspace.read")
        return Response(WorkspaceSerializer(workspace).data)

    def patch(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        serializer = WorkspaceSerializer(workspace, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        workspace = workspace_service.update_workspace(workspace=workspace, actor=request.user, **serializer.validated_data)
        return Response(WorkspaceSerializer(workspace).data)

    def delete(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        workspace_service.delete_workspace(workspace=workspace, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceLifecycleView(WorkspaceAPIView):
    action = None
    permission_map = {"post": "workspace.update"}

    def post(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        operation = getattr(workspace_service, self.action)
        workspace = operation(workspace=workspace, actor=request.user)
        return Response(WorkspaceSerializer(workspace).data)


class ArchiveWorkspaceView(WorkspaceLifecycleView):
    action = "archive_workspace"
    permission_map = {"post": "workspace.archive"}


class RestoreWorkspaceView(WorkspaceLifecycleView):
    action = "restore_workspace"
    allow_archived = True
    permission_map = {"post": "workspace.update"}


class SuspendWorkspaceView(WorkspaceLifecycleView):
    action = "suspend_workspace"
    permission_map = {"post": "workspace.suspend"}


class ActivateWorkspaceView(WorkspaceLifecycleView):
    action = "activate_workspace"
    allow_suspended = True
    permission_map = {"post": "workspace.suspend"}
