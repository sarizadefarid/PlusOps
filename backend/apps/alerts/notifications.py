import hashlib
import hmac
import http.client
import ipaddress
import json
import socket
import ssl
import time
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.alerts.models import AlertDelivery, AlertInstance, NotificationChannel

MAX_DELIVERY_ATTEMPTS = 5
DELIVERY_TIMEOUT_SECONDS = 5
MAX_RETRY_DELAY = timedelta(hours=6)
DELIVERY_LEASE = timedelta(minutes=1)


class DeliveryError(Exception):
    pass


def _public_address(host):
    try:
        literal = ipaddress.ip_address(host)
        addresses = [str(literal)]
    except ValueError:
        try:
            records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise DeliveryError("Webhook host could not be resolved.") from exc
        addresses = list(dict.fromkeys(record[4][0] for record in records))
    if not addresses:
        raise DeliveryError("Webhook host has no address records.")
    parsed = []
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise DeliveryError("Webhook host returned an invalid address.") from exc
        if not ip.is_global:
            raise DeliveryError(
                "Webhook host resolved to a non-public network address."
            )
        parsed.append(str(ip))
    # Pin the socket to the validated IP so a second DNS lookup cannot rebind internally.
    return parsed[0]


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, hostname, address, *, timeout):
        super().__init__(
            hostname, 443, timeout=timeout, context=ssl.create_default_context()
        )
        self._validated_address = address

    def connect(self):
        raw = socket.create_connection(
            (self._validated_address, self.port), timeout=self.timeout
        )
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


SIGNATURE_HEADER = "X-PlusOps-Signature"


def sign_webhook_body(secret, body, *, timestamp=None):
    """Return the X-PlusOps-Signature header value for a webhook body.

    Format: ``t=<unix seconds>,v1=<hex>``, where v1 is
    HMAC-SHA256(secret, "<t>." + raw request body). Receivers recompute it over
    the exact bytes they received, compare in constant time, and reject stale
    timestamps (e.g. older than 5 minutes) to stop replays.
    """
    timestamp = int(timestamp if timestamp is not None else time.time())
    if isinstance(body, str):
        body = body.encode("utf-8")
    digest = hmac.new(
        secret.encode("utf-8"), f"{timestamp}.".encode("ascii") + body, hashlib.sha256
    ).hexdigest()
    return f"t={timestamp},v1={digest}"


def _post_webhook(url, payload, *, delivery_id, secret):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.port not in (None, 443)
    ):
        raise DeliveryError("Webhook destination is not a supported HTTPS URL.")
    address = _public_address(parsed.hostname)
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    connection = _PinnedHTTPSConnection(
        parsed.hostname, address, timeout=DELIVERY_TIMEOUT_SECONDS
    )
    try:
        connection.request(
            "POST",
            path,
            body=body,
            headers={
                "Content-Type": "application/json",
                "Content-Length": str(len(body)),
                "User-Agent": "PlusOps-Alerts/1.0",
                "Idempotency-Key": str(delivery_id),
                SIGNATURE_HEADER: sign_webhook_body(secret, body),
                "Host": parsed.hostname,
            },
        )
        response = connection.getresponse()
        response.close()
        if not 200 <= response.status < 300:
            raise DeliveryError(f"Webhook returned HTTP {response.status}.")
    except DeliveryError:
        raise
    except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
        # Never persist exception strings; they can contain the secret URL.
        raise DeliveryError(f"Webhook network failure ({type(exc).__name__}).") from exc
    finally:
        connection.close()


def _payload(delivery):
    instance = delivery.instance
    rule = instance.rule
    return {
        "event": "alert.firing",
        "alert_id": str(instance.pk),
        "rule_id": str(rule.pk),
        "rule_name": rule.name,
        "rule_type": rule.rule_type,
        "severity": rule.severity,
        "triggered_at": instance.triggered_at.isoformat(),
        "trigger_value": str(instance.trigger_value)
        if instance.trigger_value is not None
        else None,
        "context": instance.context,
    }


def _signing_secret(channel):
    # Channels created before signing existed get a secret on first delivery, so
    # every webhook is signed; owners obtain it by rotating the secret.
    secret = channel.webhook_secret
    if secret:
        return secret
    from apps.alerts.services import generate_webhook_secret

    with transaction.atomic():
        locked = (
            NotificationChannel.objects.select_for_update().filter(pk=channel.pk).first()
        )
        if locked is None:
            raise DeliveryError("Notification channel no longer exists.")
        secret = locked.webhook_secret
        if not secret:
            secret = generate_webhook_secret()
            locked.webhook_secret = secret
            locked.save(update_fields=("webhook_secret_encrypted", "updated_at"))
    return secret


def _deliver(channel, delivery):
    payload = _payload(delivery)
    if channel.channel_type == channel.Type.EMAIL:
        subject = (
            f"[{delivery.instance.rule.severity.upper()}] {delivery.instance.rule.name}"
        )
        message = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
        sent = send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [channel.email],
            fail_silently=False,
        )
        if sent != 1:
            raise DeliveryError("Email backend did not confirm delivery.")
        return
    if channel.channel_type == channel.Type.WEBHOOK:
        _post_webhook(
            channel.webhook_url,
            payload,
            delivery_id=delivery.pk,
            secret=_signing_secret(channel),
        )
        return
    raise DeliveryError("Unsupported notification channel type.")


def _claim_delivery(delivery_id):
    with transaction.atomic():
        delivery = (
            AlertDelivery.objects.select_for_update()
            .select_related("channel", "instance", "instance__rule")
            .filter(pk=delivery_id)
            .first()
        )
        if delivery is None or delivery.status == AlertDelivery.Status.SENT:
            return None
        now = timezone.now()
        if delivery.attempts >= MAX_DELIVERY_ATTEMPTS:
            return None
        if delivery.next_attempt_at is not None and delivery.next_attempt_at > now:
            return None
        delivery.attempts += 1
        delivery.last_attempt_at = now
        # Acts as a lease if the process exits while the network call is in flight.
        delivery.next_attempt_at = now + DELIVERY_LEASE
        delivery.save(
            update_fields=(
                "attempts",
                "last_attempt_at",
                "next_attempt_at",
                "task_queued_at",
                "updated_at",
            )
        )
        return delivery


def deliver_delivery(delivery_id):
    """Attempt one delivery. Returns True when sent, False when the attempt
    failed, and None when no attempt was made (already sent, exhausted, still
    in backoff, or leased by another worker)."""
    delivery = _claim_delivery(delivery_id)
    if delivery is None:
        return None
    try:
        if not delivery.channel.active:
            raise DeliveryError("Notification channel is inactive.")
        _deliver(delivery.channel, delivery)
    except Exception as exc:
        now = timezone.now()
        retryable = delivery.attempts < MAX_DELIVERY_ATTEMPTS
        delay = min(
            timedelta(seconds=30 * (2 ** (delivery.attempts - 1))), MAX_RETRY_DELAY
        )
        AlertDelivery.objects.filter(pk=delivery.pk).update(
            status=AlertDelivery.Status.FAILED,
            error_message=str(exc)[:500]
            if isinstance(exc, DeliveryError)
            else f"Delivery failed ({type(exc).__name__}).",
            next_attempt_at=now + delay if retryable else None,
            task_queued_at=None,
            updated_at=now,
        )
        return False
    now = timezone.now()
    AlertDelivery.objects.filter(pk=delivery.pk).update(
        status=AlertDelivery.Status.SENT,
        delivered_at=now,
        next_attempt_at=None,
        task_queued_at=None,
        error_message="",
        updated_at=now,
    )
    return True


def retry_failed_deliveries(*, limit=100, now=None):
    from apps.alerts.tasks import dispatch_due_alert_deliveries

    return dispatch_due_alert_deliveries(limit=limit)
