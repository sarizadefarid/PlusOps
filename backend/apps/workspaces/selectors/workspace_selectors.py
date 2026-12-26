from django.db.models import Q

from apps.workspaces.models import Membership, Workspace


def get_workspace_by_id(*, workspace_id, include_deleted=False):
    queryset = Workspace.objects.all()
    if not include_deleted:
        queryset = queryset.filter(deleted_at__isnull=True)
    return queryset.filter(pk=workspace_id).first()


WORKSPACE_SEARCH_MAX_LENGTH = 150


def _search_workspaces(queryset, search):
    """Case-insensitive partial match on the workspace's name or slug."""
    term = (search or "").strip()[:WORKSPACE_SEARCH_MAX_LENGTH]
    if not term:
        return queryset
    return queryset.filter(Q(name__icontains=term) | Q(slug__icontains=term))


def get_user_workspaces(*, user, search=None):
    queryset = Workspace.objects.filter(
        memberships__user=user,
        memberships__status="active",
        deleted_at__isnull=True,
        status__in=(Workspace.Status.ACTIVE, Workspace.Status.SUSPENDED),
    ).distinct()
    return _search_workspaces(queryset, search)


def get_user_archived_workspaces(*, user, search=None):
    """Archived, not soft-deleted workspaces that ``user`` may restore.

    An archived workspace is NotFound for every endpoint except restore, which
    requires an active membership with ``workspace.archive`` (the permission
    archiving itself needs; owners hold every permission). Listing follows exactly that rule. The membership conditions
    sit in one filter() call so they must hold for the same membership row.
    """
    queryset = Workspace.objects.filter(
        Q(memberships__is_owner=True)
        | Q(memberships__role__permissions__codename="workspace.archive"),
        memberships__user=user,
        memberships__status=Membership.Status.ACTIVE,
        deleted_at__isnull=True,
        status=Workspace.Status.ARCHIVED,
    ).distinct()
    return _search_workspaces(queryset, search).order_by("name", "created_at")


def get_workspace_by_slug(*, slug, include_deleted=False):
    queryset = Workspace.objects.all()
    if not include_deleted:
        queryset = queryset.filter(deleted_at__isnull=True)
    return queryset.filter(slug=slug).first()
