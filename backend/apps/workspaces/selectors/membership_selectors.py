from apps.workspaces.models import Membership


def get_active_membership(*, workspace, user):
    return (
        Membership.objects.filter(
            workspace=workspace, user=user, status=Membership.Status.ACTIVE
        )
        .select_related("role", "workspace", "user")
        .first()
    )


def get_workspace_members(*, workspace):
    return Membership.objects.filter(workspace=workspace).select_related("role", "user")


def get_user_memberships(*, user):
    return Membership.objects.filter(
        user=user, status=Membership.Status.ACTIVE
    ).select_related("workspace", "role")


def get_workspace_owner(*, workspace):
    return (
        Membership.objects.filter(
            workspace=workspace, status=Membership.Status.ACTIVE, is_owner=True
        )
        .select_related("role", "user")
        .first()
    )
