from apps.workspaces.models import AuditLog


def get_workspace_audit_logs(*, workspace):
    return AuditLog.objects.filter(workspace=workspace).select_related("actor")
