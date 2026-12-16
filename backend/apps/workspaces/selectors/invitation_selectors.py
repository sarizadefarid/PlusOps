from django.utils import timezone

from apps.workspaces.models import Invitation


def get_pending_invitations(*, workspace):
    return Invitation.objects.filter(
        workspace=workspace, status=Invitation.Status.PENDING, expires_at__gt=timezone.now()
    )


def get_invitation_by_token_hash(*, token_hash):
    return (
        Invitation.objects.filter(
            status=Invitation.Status.PENDING, token_hash=token_hash, expires_at__gt=timezone.now()
        )
        .select_related("workspace", "role", "invited_by")
        .first()
    )


def get_workspace_invitations(*, workspace):
    return Invitation.objects.filter(workspace=workspace).select_related(
        "role", "invited_by"
    )
from django.utils import timezone