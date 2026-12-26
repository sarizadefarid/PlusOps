"""Regression tests for the alerts findings of the 25.12 audit."""

import hashlib
import hmac
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.alerts import services
from apps.alerts.models import AlertDelivery, AlertInstance, AlertRule, NotificationChannel
from apps.alerts.notifications import SIGNATURE_HEADER, deliver_delivery, sign_webhook_body
from apps.alerts.tasks import deliver_alert_delivery_task, dispatch_due_alert_deliveries
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace

KEYS = ["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="]
PASSWORD = "Strong-pass-123"


class Base:
    def make_world(self, slug):
        self.owner = User.objects.create_user(email=f"{slug}@example.com", password=PASSWORD)
        self.workspace = create_workspace(owner=self.owner, name=slug, slug=slug)
        self.project, _ = create_project(
            workspace=self.workspace, actor=self.owner, name="App", platform="Django"
        )

    def make_rule(self, **options):
        defaults = {
            "workspace": self.workspace,
            "project": self.project,
            "name": f"Rule {uuid.uuid4().hex[:6]}",
            "rule_type": AlertRule.Type.ERROR_COUNT,
            "created_by": self.owner,
        }
        defaults.update(options)
        return AlertRule.objects.create(**defaults)


@override_settings(APP_ENCRYPTION_KEYS=KEYS)
class TriggerSavepointTests(Base, TestCase):
    """BUG-05: a concurrent FIRING insert must not break the caller's transaction."""

    def setUp(self):
        self.make_world("alert-savepoint")

    def test_integrity_error_on_create_falls_back_to_existing_instance(self):
        rule = self.make_rule(cooldown_period=0)
        existing = AlertInstance.objects.create(rule=rule, deduplication_key="scope")
        # Simulate the race: our locked lookup saw nothing, then the insert collides.
        with patch.object(services, "_locked_firing_instance", return_value=None):
            instance, created = services._trigger(rule=rule, deduplication_key="scope")
        self.assertFalse(created)
        self.assertEqual(instance.pk, existing.pk)
        # The surrounding transaction is still usable.
        self.assertEqual(AlertInstance.objects.filter(rule=rule).count(), 1)


@override_settings(APP_ENCRYPTION_KEYS=KEYS)
class DeliveryBackoffTests(Base, TestCase):
    """BUG-06: retries follow the backoff schedule; no parallel chains."""

    def setUp(self):
        self.make_world("alert-backoff")
        rule = self.make_rule()
        instance = AlertInstance.objects.create(rule=rule, deduplication_key="scope")
        channel = NotificationChannel.objects.create(
            workspace=self.workspace, name="Mail", channel_type=NotificationChannel.Type.EMAIL,
            email="ops@example.com", created_by=self.owner,
        )
        self.delivery = AlertDelivery.objects.create(instance=instance, channel=channel)

    @patch("apps.alerts.notifications.send_mail", side_effect=RuntimeError("smtp down"))
    def test_failed_attempt_is_not_retried_before_next_attempt_at(self, send_mail):
        self.assertIs(deliver_delivery(self.delivery.pk), False)
        self.delivery.refresh_from_db()
        self.assertGreater(self.delivery.next_attempt_at, timezone.now())
        # A second worker or the dispatcher cannot shortcut the backoff.
        self.assertIsNone(deliver_delivery(self.delivery.pk))
        self.assertEqual(dispatch_due_alert_deliveries(), 0)
        self.delivery.refresh_from_db()
        self.assertEqual(self.delivery.attempts, 1)
        self.assertEqual(send_mail.call_count, 1)

    @patch("apps.alerts.notifications.send_mail", side_effect=RuntimeError("smtp down"))
    def test_task_owns_the_retry_and_dispatcher_does_not_start_a_second_chain(self, send_mail):
        with patch.object(deliver_alert_delivery_task, "retry", side_effect=RuntimeError("retry")):
            with self.assertRaisesMessage(RuntimeError, "retry"):
                deliver_alert_delivery_task(str(self.delivery.pk))
        self.delivery.refresh_from_db()
        self.assertEqual(self.delivery.task_queued_at, self.delivery.next_attempt_at)
        # Once the backoff has passed, the Celery retry is in flight: the
        # dispatcher must not queue a duplicate until that retry is stale.
        later = self.delivery.next_attempt_at + timedelta(seconds=1)
        with patch("apps.alerts.tasks.timezone.now", return_value=later), patch(
            "apps.alerts.tasks.deliver_alert_delivery_task.delay"
        ) as delay:
            self.assertEqual(dispatch_due_alert_deliveries(), 0)
            delay.assert_not_called()
        stale = self.delivery.next_attempt_at + timedelta(minutes=2)
        with patch("apps.alerts.tasks.timezone.now", return_value=stale), patch(
            "apps.alerts.tasks.deliver_alert_delivery_task.delay"
        ) as delay:
            self.assertEqual(dispatch_due_alert_deliveries(), 1)
            delay.assert_called_once()

    def test_task_that_makes_no_attempt_does_not_schedule_a_retry(self):
        AlertDelivery.objects.filter(pk=self.delivery.pk).update(
            next_attempt_at=timezone.now() + timedelta(minutes=5)
        )
        with patch.object(deliver_alert_delivery_task, "retry") as retry:
            self.assertFalse(deliver_alert_delivery_task(str(self.delivery.pk)))
            retry.assert_not_called()


@override_settings(APP_ENCRYPTION_KEYS=KEYS)
class WebhookSignatureTests(Base, TestCase):
    """SEC-07: webhook deliveries carry an HMAC-SHA256 signature."""

    def setUp(self):
        self.make_world("alert-signature")

    def test_signature_format_and_value(self):
        header = sign_webhook_body("whsec_test", b'{"a":1}', timestamp=1700000000)
        expected = hmac.new(b"whsec_test", b'1700000000.{"a":1}', hashlib.sha256).hexdigest()
        self.assertEqual(header, f"t=1700000000,v1={expected}")

    def test_secret_is_generated_encrypted_and_returned_once(self):
        channel = services.create_channel(
            workspace=self.workspace, actor=self.owner, name="Hook",
            channel_type="webhook", webhook_url="https://hooks.example.com/x",
        )
        self.assertTrue(channel.signing_secret.startswith("whsec_"))
        stored = NotificationChannel.objects.get(pk=channel.pk)
        self.assertNotIn(channel.signing_secret, stored.webhook_secret_encrypted)
        self.assertEqual(stored.webhook_secret, channel.signing_secret)

    @patch("apps.alerts.notifications._PinnedHTTPSConnection")
    @patch("apps.alerts.notifications._public_address", return_value="93.184.216.34")
    def test_delivery_sends_signature_header_verifiable_with_channel_secret(self, _addr, conn_cls):
        conn_cls.return_value.getresponse.return_value.status = 200
        channel = services.create_channel(
            workspace=self.workspace, actor=self.owner, name="Hook",
            channel_type="webhook", webhook_url="https://hooks.example.com/x",
        )
        instance = AlertInstance.objects.create(rule=self.make_rule(), deduplication_key="scope")
        delivery = AlertDelivery.objects.create(instance=instance, channel=channel)
        self.assertTrue(deliver_delivery(delivery.pk))
        kwargs = conn_cls.return_value.request.call_args.kwargs
        header = kwargs["headers"][SIGNATURE_HEADER]
        timestamp = header.split(",")[0].removeprefix("t=")
        self.assertEqual(
            header, sign_webhook_body(channel.signing_secret, kwargs["body"], timestamp=int(timestamp))
        )

    @patch("apps.alerts.notifications._post_webhook")
    def test_legacy_channel_without_secret_gets_one_on_first_delivery(self, post):
        channel = NotificationChannel.objects.create(
            workspace=self.workspace, name="Old", channel_type=NotificationChannel.Type.WEBHOOK,
            webhook_url="https://hooks.example.com/old", created_by=self.owner,
        )
        self.assertEqual(channel.webhook_secret_encrypted, "")
        instance = AlertInstance.objects.create(rule=self.make_rule(), deduplication_key="scope")
        delivery = AlertDelivery.objects.create(instance=instance, channel=channel)
        self.assertTrue(deliver_delivery(delivery.pk))
        channel.refresh_from_db()
        self.assertTrue(channel.webhook_secret)
        self.assertEqual(post.call_args.kwargs["secret"], channel.webhook_secret)

    def test_rotation_replaces_the_secret(self):
        channel = services.create_channel(
            workspace=self.workspace, actor=self.owner, name="Hook",
            channel_type="webhook", webhook_url="https://hooks.example.com/x",
        )
        _, new_secret = services.rotate_webhook_secret(channel=channel, actor=self.owner)
        self.assertNotEqual(new_secret, channel.signing_secret)
        channel.refresh_from_db()
        self.assertEqual(channel.webhook_secret, new_secret)


@override_settings(APP_ENCRYPTION_KEYS=KEYS)
class EmailChannelQuotaTests(Base, TestCase):
    """SEC-08: a workspace cannot fan alert mail out to unlimited addresses."""

    def setUp(self):
        self.make_world("alert-quota")

    def test_active_email_channel_cap(self):
        limit = services.MAX_ACTIVE_EMAIL_CHANNELS_PER_WORKSPACE
        channels = [
            services.create_channel(
                workspace=self.workspace, actor=self.owner, name=f"M{i}",
                channel_type="email", email=f"m{i}@example.com",
            )
            for i in range(limit)
        ]
        with self.assertRaises(ValidationError):
            services.create_channel(
                workspace=self.workspace, actor=self.owner, name="Over",
                channel_type="email", email="over@example.com",
            )
        services.disable_channel(channel=channels[0], actor=self.owner)
        services.create_channel(
            workspace=self.workspace, actor=self.owner, name="Replacement",
            channel_type="email", email="new@example.com",
        )
        # Re-activating the disabled one would exceed the cap again.
        with self.assertRaises(ValidationError):
            services.update_channel(channel=channels[0], actor=self.owner, active=True)


@override_settings(APP_ENCRYPTION_KEYS=KEYS)
class AlertAPIAuditTests(Base, APITestCase):
    def setUp(self):
        cache.clear()
        self.make_world("alert-api-audit")
        self.client.force_authenticate(self.owner)
        self.rules_url = f"/api/v1/workspaces/{self.workspace.pk}/alerts/rules/"
        self.channels_url = f"/api/v1/workspaces/{self.workspace.pk}/alerts/channels/"

    def test_rule_list_query_count_is_constant(self):
        """BUG-09: listing rules must not issue a query per rule."""
        channel = NotificationChannel.objects.create(
            workspace=self.workspace, name="Mail", channel_type=NotificationChannel.Type.EMAIL,
            email="ops@example.com", created_by=self.owner,
        )
        for _ in range(2):
            self.make_rule().channels.add(channel)
        with CaptureQueriesContext(connection) as small:
            self.assertEqual(self.client.get(self.rules_url).status_code, status.HTTP_200_OK)
        for _ in range(8):
            self.make_rule().channels.add(channel)
        with CaptureQueriesContext(connection) as large:
            response = self.client.get(self.rules_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 10)
        self.assertEqual(len(large), len(small))
        self.assertEqual(response.data["results"][0]["channel_ids"], [channel.pk])

    def test_foreign_and_missing_project_ids_get_identical_responses(self):
        """SEC-06: the API does not reveal whether a foreign UUID exists."""
        other = create_workspace(owner=self.owner, name="Other", slug="alert-api-audit-other")
        foreign, _ = create_project(workspace=other, actor=self.owner, name="F", platform="Go")
        body = {"name": "R", "rule_type": "error_count", "threshold": "1"}
        foreign_resp = self.client.post(self.rules_url, {**body, "project_id": str(foreign.pk)}, format="json")
        missing_resp = self.client.post(self.rules_url, {**body, "project_id": str(uuid.uuid4())}, format="json")
        self.assertEqual(foreign_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(foreign_resp.status_code, missing_resp.status_code)
        self.assertEqual(foreign_resp.data, missing_resp.data)
        env_body = {**body, "project_id": str(self.project.pk)}
        foreign_env = self.client.post(
            self.rules_url, {**env_body, "environment_id": str(foreign.environments.first().pk)}, format="json"
        )
        missing_env = self.client.post(
            self.rules_url, {**env_body, "environment_id": str(uuid.uuid4())}, format="json"
        )
        self.assertEqual(foreign_env.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(foreign_env.data, missing_env.data)

    def test_outsider_gets_workspace_404_before_any_id_lookup(self):
        outsider = User.objects.create_user(email="alert-outsider@example.com", password=PASSWORD)
        self.client.force_authenticate(outsider)
        response = self.client.post(
            self.rules_url,
            {"name": "R", "rule_type": "error_count", "project_id": str(self.project.pk)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_invalid_rule_id_filter_is_a_400_not_a_500(self):
        url = f"/api/v1/workspaces/{self.workspace.pk}/alerts/instances/?rule_id=not-a-uuid"
        self.assertEqual(self.client.get(url).status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_webhook_returns_signing_secret_once(self):
        created = self.client.post(self.channels_url, {
            "name": "Hook", "channel_type": "webhook", "webhook_url": "https://hooks.example.com/a",
        }, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        self.assertTrue(created.data["signing_secret"].startswith("whsec_"))
        listing = self.client.get(self.channels_url)
        self.assertNotIn("signing_secret", str(listing.data))
        self.assertNotIn(created.data["signing_secret"], str(listing.data))
        rotated = self.client.post(f"{self.channels_url}{created.data['id']}/rotate-secret/")
        self.assertEqual(rotated.status_code, status.HTTP_200_OK, rotated.data)
        self.assertNotEqual(rotated.data["signing_secret"], created.data["signing_secret"])

    @override_settings(REST_FRAMEWORK={
        "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
        "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
        "DEFAULT_THROTTLE_RATES": {"alert_channel": "2/hour"},
    })
    def test_channel_writes_are_throttled_per_user_but_reads_are_not(self):
        """SEC-08: channel creation is rate limited (scope alert_channel)."""
        codes = [
            self.client.post(self.channels_url, {
                "name": f"M{i}", "channel_type": "email", "email": f"t{i}@example.com",
            }, format="json").status_code
            for i in range(3)
        ]
        self.assertEqual(codes, [201, 201, 429])
        self.assertEqual(self.client.get(self.channels_url).status_code, status.HTTP_200_OK)
