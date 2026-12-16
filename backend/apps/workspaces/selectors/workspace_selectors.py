from apps.workspaces.models import Workspace


def get_workspace_by_id(*, workspace_id, include_deleted=False):
    queryset = Workspace.objects.all()
    if not include_deleted:
        queryset = queryset.filter(deleted_at__isnull=True)
    return queryset.filter(pk=workspace_id).first()


def get_user_workspaces(*, user):
    return Workspace.objects.filter(
        memberships__user=user,
        memberships__status="active",
        deleted_at__isnull=True,
        status__in=(Workspace.Status.ACTIVE, Workspace.Status.SUSPENDED),
    ).distinct()


def get_workspace_by_slug(*, slug, include_deleted=False):
    queryset = Workspace.objects.all()
    if not include_deleted:
        queryset = queryset.filter(deleted_at__isnull=True)
    return queryset.filter(slug=slug).first()
