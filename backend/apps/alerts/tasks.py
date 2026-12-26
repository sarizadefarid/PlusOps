import logging
import math
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.alerts.models import AlertDelivery
from apps.alerts.notifications import MAX_DELIVERY_ATTEMPTS, deliver_delivery

logger = logging.getLogger(__name__)
QUEUE_STALE_AFTER = timedelta(minutes=1)


@shared_task
def evaluate_active_alert_rules():
    from apps.alerts.services import evaluate_active_rules

    return len(evaluate_active_rules())


def queue_alert_delivery(delivery_id):
    now = timezone.now()
    with transaction.atomic():
        delivery = AlertDelivery.objects.select_for_update().filter(pk=delivery_id).first()
        if delivery is None or delivery.status == AlertDelivery.Status.SENT:
            return False
        if delivery.attempts >= MAX_DELIVERY_ATTEMPTS:
            return False
        if delivery.next_attempt_at and delivery.next_attempt_at > now:
            return False
        if (
            delivery.task_queued_at
            and delivery.task_queued_at > now - QUEUE_STALE_AFTER
        ):
            return False
        delivery.task_queued_at = now
        delivery.save(update_fields=("task_queued_at", "updated_at"))
    try:
        deliver_alert_delivery_task.delay(str(delivery_id))
        return True
    except Exception as exc:
        AlertDelivery.objects.filter(pk=delivery_id).update(task_queued_at=None)
        logger.exception("Could not enqueue alert delivery id=%s", delivery_id)
        return False


@shared_task(bind=True, max_retries=MAX_DELIVERY_ATTEMPTS - 1)
def deliver_alert_delivery_task(self, delivery_id):
    result = deliver_delivery(delivery_id)
    if result is None:
        # No attempt was made: it is sent, exhausted, in backoff, or another
        # worker holds the lease. Starting a retry chain here would add a second
        # chain beside the owner's, and those parallel chains are what used to
        # collapse the backoff schedule.
        return False
    delivery = AlertDelivery.objects.filter(pk=delivery_id).first()
    if delivery is None:
        return False
    if delivery.status == AlertDelivery.Status.SENT:
        return True
    if delivery.attempts >= MAX_DELIVERY_ATTEMPTS:
        raise RuntimeError(
            f"Alert delivery {delivery_id} exhausted {MAX_DELIVERY_ATTEMPTS} attempts."
        )
    # This chain owns the retry: mark it queued until next_attempt_at so the
    # periodic dispatcher only steps in if the retry message is lost (stale).
    AlertDelivery.objects.filter(pk=delivery_id).update(
        task_queued_at=delivery.next_attempt_at
    )
    raise self.retry(countdown=_retry_countdown(delivery.next_attempt_at))


def _retry_countdown(next_attempt_at):
    # Round up: waking even a fraction of a second before next_attempt_at makes
    # _claim_delivery skip the attempt and burn one of Celery's retries.
    if next_attempt_at is None:
        return 1
    return max(1, math.ceil((next_attempt_at - timezone.now()).total_seconds()))


@shared_task
def dispatch_due_alert_deliveries(limit=500):
    now = timezone.now()
    due = AlertDelivery.objects.filter(
        status__in=(AlertDelivery.Status.PENDING, AlertDelivery.Status.FAILED),
        attempts__lt=MAX_DELIVERY_ATTEMPTS,
    ).filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now)).filter(
        Q(task_queued_at__isnull=True)
        | Q(task_queued_at__lt=now - QUEUE_STALE_AFTER)
    )
    return sum(
        queue_alert_delivery(delivery_id)
        for delivery_id in due.order_by("created_at").values_list("pk", flat=True)[:limit]
    )
