from rest_framework import status
from rest_framework.response import Response

from apps.workspaces.selectors.membership_selectors import get_effective_permissions
from apps.workspaces.selectors.workspace_selectors import (
    get_user_archived_workspaces, get_user_workspaces,
)
from apps.workspaces.services import workspace_service
from apps.workspaces.api.serializers import (
    MembershipSerializer, WorkspaceCreateSerializer, WorkspaceListQuerySerializer,
    WorkspaceSerializer,
)
from .base import WorkspaceAPIView


def _search_param(request):
    query = WorkspaceListQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    return query.validated_data.get("search")


class WorkspaceCollectionView(WorkspaceAPIView):
    def get(self, request):
        workspaces = get_user_workspaces(user=request.user, search=_search_param(request))
        return self.paginate(workspaces, WorkspaceSerializer)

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


class ArchivedWorkspaceListView(WorkspaceAPIView):
    """Archived workspaces the caller may restore (see the selector)."""

    def get(self, request):
        workspaces = get_user_archived_workspaces(user=request.user, search=_search_param(request))
        return self.paginate(workspaces, WorkspaceSerializer)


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
    # Reversing an archive needs the same permission as archiving, so an
    # admin cannot undo the owner's decision (SEC-09).
    permission_map = {"post": "workspace.archive"}


class SuspendWorkspaceView(WorkspaceLifecycleView):
    action = "suspend_workspace"
    permission_map = {"post": "workspace.suspend"}


class ActivateWorkspaceView(WorkspaceLifecycleView):
    action = "activate_workspace"
    allow_suspended = True
    permission_map = {"post": "workspace.suspend"}


class WorkspaceAccessView(WorkspaceAPIView):
    """The caller's own membership and effective permissions in a workspace.

    Needs only an active membership (no permission), so every role can learn
    what it may do; the UI uses it to show or hide controls. It grants
    nothing: every other endpoint still checks its own permission.
    """

    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        membership = self.authorize(workspace)
        return Response(
            {
                "membership": MembershipSerializer(membership).data,
                "permissions": get_effective_permissions(membership=membership),
            }
        )
