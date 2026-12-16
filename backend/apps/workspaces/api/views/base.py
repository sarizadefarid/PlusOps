from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.workspaces.api.permissions import WorkspaceAccessPermission
from apps.workspaces.selectors.workspace_selectors import get_workspace_by_id
from apps.workspaces.services.common import require_membership


class WorkspacePagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class WorkspaceAPIView(APIView):
    permission_classes = (IsAuthenticated, WorkspaceAccessPermission)
    permission_map = {}

    def get_workspace(self, workspace_id=None, *, allow_deleted=False):
        workspace_id = workspace_id or self.kwargs.get("workspace_id")
        workspace = get_workspace_by_id(workspace_id=workspace_id, include_deleted=allow_deleted)
        if workspace is None:
            raise NotFound("Workspace not found.")
        return workspace

    def authorize(self, workspace, permission=None, **kwargs):
        return require_membership(workspace=workspace, actor=self.request.user, permission=permission, **kwargs)

    def paginate(self, queryset, serializer_class):
        paginator = WorkspacePagination()
        page = paginator.paginate_queryset(queryset, self.request, view=self)
        data = serializer_class(page, many=True, context={"request": self.request}).data
        return paginator.get_paginated_response(data)
