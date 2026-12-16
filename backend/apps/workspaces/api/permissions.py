from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission

from apps.workspaces.selectors.workspace_selectors import get_workspace_by_id
from apps.workspaces.services.common import require_membership


class WorkspaceAccessPermission(BasePermission):
    """Resolve the tenant from the URL, then check membership and this method's permission."""

    def has_permission(self, request, view):
        workspace_id = view.kwargs.get("workspace_id")
        if not workspace_id:
            return bool(request.user and request.user.is_authenticated)
        workspace = get_workspace_by_id(workspace_id=workspace_id)
        if workspace is None:
            return False
        permission = getattr(view, "permission_map", {}).get(request.method.lower())
        try:
            require_membership(
                workspace=workspace,
                actor=request.user,
                permission=permission,
                allow_archived=getattr(view, "allow_archived", False),
                allow_suspended=getattr(view, "allow_suspended", False),
            )
        except APIException:
            return False
        return True