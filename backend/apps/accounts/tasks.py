import logging
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.common.crypto import decrypt_secret
from apps.accounts.emails import send_account_token_email
from apps.accounts.models import AccountToken

logger = logging.getLogger(__name__)
MAX_EMAIL_ATTEMPTS = 5
DELIVERY_LEASE = timedelta(minutes=5)
QUEUE_STALE_AFTER = timedelta(minutes=1)


def queue_account_token_email(token_id):
    now = timezone.now()
    with transaction.atomic():
        token = AccountToken.objects.select_for_update().filter(pk=token_id).first()
        if token is None or not token.delivery_token_encrypted:
            return False
        if token.delivery_status in (
            AccountToken.DeliveryStatus.SENT,
            AccountToken.DeliveryStatus.FAILED,
        ):
            return False
        if token.used_at or token.expires_at <= now:
            token.delivery_status = AccountToken.DeliveryStatus.FAILED
            token.delivery_token_encrypted = ""
            token.delivery_error = "Token is no longer valid for delivery."
            token.save(
                update_fields=(
                    "delivery_status",
                    "delivery_token_encrypted",
                    "delivery_error",
                )
            )
            return False
        if (
            token.delivery_status == AccountToken.DeliveryStatus.SENDING
            and token.delivery_started_at
            and token.delivery_started_at > now - DELIVERY_LEASE
        ):
            return False
        if (
            token.delivery_status == AccountToken.DeliveryStatus.QUEUED
            and token.delivery_queued_at
            and token.delivery_queued_at > now - QUEUE_STALE_AFTER
        ):
            return False
        token.delivery_status = AccountToken.DeliveryStatus.QUEUED
        token.delivery_queued_at = now
        token.save(update_fields=("delivery_status", "delivery_queued_at"))
    try:
        send_account_token_email_task.delay(str(token_id))
        return True
    except Exception as exc:
        AccountToken.objects.filter(pk=token_id).update(
            delivery_status=AccountToken.DeliveryStatus.PENDING,
            delivery_queued_at=None,
            delivery_error=f"Queue unavailable ({type(exc).__name__}).",
        )
        logger.exception("Could not enqueue account email token_id=%s", token_id)
        return False


@shared_task(bind=True, max_retries=MAX_EMAIL_ATTEMPTS - 1)
def send_account_token_email_task(self, token_id):
    now = timezone.now()
    with transaction.atomic():
        token = (
            AccountToken.objects.select_for_update()
            .select_related("user")
            .filter(pk=token_id)
            .first()
        )
        if token is None or token.delivery_status == AccountToken.DeliveryStatus.SENT:
            return False
        if not token.delivery_token_encrypted or token.used_at or token.expires_at <= now:
            return False
        if (
            token.delivery_status == AccountToken.DeliveryStatus.SENDING
            and token.delivery_started_at
            and token.delivery_started_at > now - DELIVERY_LEASE
        ):
            return False
        token.delivery_status = AccountToken.DeliveryStatus.SENDING
        token.delivery_attempts += 1
        token.delivery_started_at = now
        token.delivery_queued_at = None
        raw_token = decrypt_secret(token.delivery_token_encrypted)
        user, purpose = token.user, token.purpose
        token.save(
            update_fields=(
                "delivery_status",
                "delivery_attempts",
                "delivery_started_at",
                "delivery_queued_at",
            )
        )

    try:
        send_account_token_email(user=user, raw_token=raw_token, purpose=purpose)
    except Exception as exc:
        terminal = token.delivery_attempts >= MAX_EMAIL_ATTEMPTS
        AccountToken.objects.filter(pk=token_id).update(
            delivery_status=(
                AccountToken.DeliveryStatus.FAILED
                if terminal
                else AccountToken.DeliveryStatus.QUEUED
            ),
            delivery_started_at=None,
            delivery_queued_at=timezone.now(),
            delivery_error=f"Email delivery failed ({type(exc).__name__}).",
            **({"delivery_token_encrypted": ""} if terminal else {}),
        )
        if terminal:
            logger.exception("Account email delivery exhausted token_id=%s", token_id)
            raise
        raise self.retry(
            exc=exc,
            countdown=min(30 * (2**self.request.retries), 1800),
        )

    AccountToken.objects.filter(pk=token_id).update(
        delivery_status=AccountToken.DeliveryStatus.SENT,
        delivery_token_encrypted="",
        delivery_started_at=None,
        delivered_at=timezone.now(),
        delivery_error="",
    )
    return True


@shared_task
def dispatch_pending_account_emails(limit=500):
    now = timezone.now()
    AccountToken.objects.filter(
        delivery_token_encrypted__gt="", used_at__isnull=True, expires_at__lte=now
    ).update(
        delivery_token_encrypted="",
        delivery_status=AccountToken.DeliveryStatus.FAILED,
        delivery_error="Token expired before delivery.",
    )
    due = AccountToken.objects.filter(
        delivery_token_encrypted__gt="",
        used_at__isnull=True,
        expires_at__gt=now,
    ).filter(
        Q(delivery_status=AccountToken.DeliveryStatus.PENDING)
        | Q(
            delivery_status=AccountToken.DeliveryStatus.QUEUED,
            delivery_queued_at__lt=now - QUEUE_STALE_AFTER,
        )
        | Q(
            delivery_status=AccountToken.DeliveryStatus.SENDING,
            delivery_started_at__lt=now - DELIVERY_LEASE,
        )
    )
    return sum(
        queue_account_token_email(token_id)
        for token_id in due.order_by("created_at").values_list("pk", flat=True)[:limit]
    )


# Spent/expired account tokens are kept this long for support and auditing.
ACCOUNT_TOKEN_RETENTION = timedelta(days=30)


@shared_task
def purge_expired_auth_tokens():
    """Delete expired JWT records and old account tokens (audit BUG-10).

    Without this, the simplejwt outstanding/blacklist tables and AccountToken
    rows grow with every login and email forever.
    """
    from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

    now = timezone.now()
    # BlacklistedToken rows cascade with their OutstandingToken.
    jwt_deleted, _ = OutstandingToken.objects.filter(expires_at__lte=now).delete()
    account_deleted, _ = AccountToken.objects.filter(
        expires_at__lte=now - ACCOUNT_TOKEN_RETENTION
    ).delete()
    return {"jwt": jwt_deleted, "account_tokens": account_deleted}
