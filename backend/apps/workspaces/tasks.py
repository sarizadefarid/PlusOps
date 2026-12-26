import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.emails import frontend_link, send_templated_email
from apps.common.crypto import decrypt_secret
from apps.workspaces.models import Invitation

logger = logging.getLogger(__name__)
MAX_EMAIL_ATTEMPTS = 5
DELIVERY_LEASE = timedelta(minutes=5)
QUEUE_STALE_AFTER = timedelta(minutes=1)


def queue_invitation_email(invitation_id):
    now = timezone.now()
    with transaction.atomic():
        invitation = (
            Invitation.objects.select_for_update()
            .filter(pk=invitation_id, status=Invitation.Status.PENDING)
            .first()
        )
        if invitation is None or not invitation.delivery_token_encrypted:
            return False
        if invitation.expires_at <= now:
            invitation.delivery_status = Invitation.DeliveryStatus.FAILED
            invitation.delivery_token_encrypted = ""
            invitation.delivery_error = "Invitation is no longer valid for delivery."
            invitation.save(
                update_fields=(
                    "delivery_status",
                    "delivery_token_encrypted",
                    "delivery_error",
                )
            )
            return False
        if invitation.delivery_status == Invitation.DeliveryStatus.SENT:
            return False
        if invitation.delivery_status == Invitation.DeliveryStatus.FAILED:
            return False
        if (
            invitation.delivery_status == Invitation.DeliveryStatus.SENDING
            and invitation.delivery_started_at
            and invitation.delivery_started_at > now - DELIVERY_LEASE
        ):
            return False
        if (
            invitation.delivery_status == Invitation.DeliveryStatus.QUEUED
            and invitation.delivery_queued_at
            and invitation.delivery_queued_at > now - QUEUE_STALE_AFTER
        ):
            return False
        invitation.delivery_status = Invitation.DeliveryStatus.QUEUED
        invitation.delivery_queued_at = now
        invitation.save(update_fields=("delivery_status", "delivery_queued_at"))
    try:
        send_invitation_email_task.delay(str(invitation_id))
        return True
    except Exception as exc:
        Invitation.objects.filter(pk=invitation_id).update(
            delivery_status=Invitation.DeliveryStatus.PENDING,
            delivery_queued_at=None,
            delivery_error=f"Queue unavailable ({type(exc).__name__}).",
        )
        logger.exception("Could not enqueue invitation email invitation_id=%s", invitation_id)
        return False


@shared_task(bind=True, max_retries=MAX_EMAIL_ATTEMPTS - 1)
def send_invitation_email_task(self, invitation_id):
    now = timezone.now()
    with transaction.atomic():
        invitation = (
            Invitation.objects.select_for_update()
            .select_related("workspace", "invited_by")
            .filter(pk=invitation_id, status=Invitation.Status.PENDING)
            .first()
        )
        if invitation is None or invitation.delivery_status == Invitation.DeliveryStatus.SENT:
            return False
        if (
            not invitation.delivery_token_encrypted
            or invitation.expires_at <= now
        ):
            return False
        if (
            invitation.delivery_status == Invitation.DeliveryStatus.SENDING
            and invitation.delivery_started_at
            and invitation.delivery_started_at > now - DELIVERY_LEASE
        ):
            return False
        invitation.delivery_status = Invitation.DeliveryStatus.SENDING
        invitation.delivery_attempts += 1
        invitation.delivery_started_at = now
        invitation.delivery_queued_at = None
        raw_token = decrypt_secret(invitation.delivery_token_encrypted)
        recipient = invitation.email
        workspace_name = invitation.workspace.name
        inviter_email = invitation.invited_by.email
        invitation.save(
            update_fields=(
                "delivery_status",
                "delivery_attempts",
                "delivery_started_at",
                "delivery_queued_at",
            )
        )

    accept_path = getattr(
        settings,
        "INVITATION_ACCEPT_API_PATH",
        "/api/v1/workspaces/invitations/accept/",
    )
    try:
        sent = send_templated_email(
            subject=f"Invitation to join {workspace_name}",
            recipient=recipient,
            text_template="emails/invitation.txt",
            html_template="emails/_layout.html",
            context={
                "heading": f"Join {workspace_name} on PlusOps",
                "intro": f"{inviter_email} invited you to join the {workspace_name} workspace.",
                "action_label": "Accept invitation",
                "action_url": frontend_link("/invitations/accept", token=raw_token),
                "footer": "This invitation expires in 7 days. If you were not expecting it, you can ignore this email.",
                "recipient": recipient,
                "accept_api_path": accept_path,
                "token": raw_token,
            },
        )
        if sent != 1:
            raise RuntimeError("Email backend did not confirm delivery.")
    except Exception as exc:
        terminal = invitation.delivery_attempts >= MAX_EMAIL_ATTEMPTS
        Invitation.objects.filter(pk=invitation_id).update(
            delivery_status=(
                Invitation.DeliveryStatus.FAILED
                if terminal
                else Invitation.DeliveryStatus.QUEUED
            ),
            delivery_started_at=None,
            delivery_queued_at=timezone.now(),
            delivery_error=f"Email delivery failed ({type(exc).__name__}).",
            **({"delivery_token_encrypted": ""} if terminal else {}),
        )
        if terminal:
            logger.exception("Invitation email delivery exhausted invitation_id=%s", invitation_id)
            raise
        raise self.retry(
            exc=exc,
            countdown=min(30 * (2**self.request.retries), 1800),
        )

    Invitation.objects.filter(pk=invitation_id).update(
        delivery_status=Invitation.DeliveryStatus.SENT,
        delivery_token_encrypted="",
        delivery_started_at=None,
        delivered_at=timezone.now(),
        delivery_error="",
    )
    return True


@shared_task
def dispatch_pending_invitations(limit=500):
    now = timezone.now()
    from apps.workspaces.services.invitation_service import expire_invitation

    expired_ids = Invitation.objects.filter(
        status=Invitation.Status.PENDING, expires_at__lte=now
    ).order_by("expires_at").values_list("pk", flat=True)[:limit]
    for invitation_id in expired_ids:
        expire_invitation(invitation_id=invitation_id)
    due = Invitation.objects.filter(
        status=Invitation.Status.PENDING,
        delivery_token_encrypted__gt="",
        expires_at__gt=now,
    ).filter(
        Q(delivery_status=Invitation.DeliveryStatus.PENDING)
        | Q(
            delivery_status=Invitation.DeliveryStatus.QUEUED,
            delivery_queued_at__lt=now - QUEUE_STALE_AFTER,
        )
        | Q(
            delivery_status=Invitation.DeliveryStatus.SENDING,
            delivery_started_at__lt=now - DELIVERY_LEASE,
        )
    )
    return sum(
        queue_invitation_email(invitation_id)
        for invitation_id in due.order_by("created_at").values_list("pk", flat=True)[:limit]
    )
