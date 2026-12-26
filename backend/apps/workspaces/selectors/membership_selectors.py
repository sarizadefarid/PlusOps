from apps.workspaces.models import Membership
from apps.workspaces.models.role import PERMISSION_CATALOG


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


def get_effective_permissions(*, membership):
    """The permission codenames require_membership() grants this membership.

    Owners hold every permission (require_membership() skips the role check for
    them); everyone else holds exactly their role's permissions.
    """
    if membership.is_owner:
        return sorted(PERMISSION_CATALOG)
    return sorted(membership.role.permissions.values_list("codename", flat=True))
