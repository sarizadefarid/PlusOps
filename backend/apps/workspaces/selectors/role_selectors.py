from apps.workspaces.models import Role


def get_workspace_roles(*, workspace):
    return Role.objects.filter(workspace__isnull=True) | Role.objects.filter(
        workspace=workspace
    )


def get_role_by_id(*, workspace, role_id):
    return get_workspace_roles(workspace=workspace).filter(pk=role_id).first()


def get_role_permissions(*, role):
    return role.permissions.all().order_by("codename")
