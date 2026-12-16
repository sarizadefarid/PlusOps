from rest_framework.response import Response

from apps.workspaces.api.serializers import AuditLogSerializer
from apps.workspaces.selectors.audit_selectors import get_workspace_audit_logs
from .base import WorkspaceAPIView


class WorkspaceAuditLogListView(WorkspaceAPIView):
    permission_map = {"get": "audit_log.read"}
    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "audit_log.read")
        return self.paginate(get_workspace_audit_logs(workspace=workspace), AuditLogSerializer)
