from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.alerts.models import AlertDelivery, AlertInstance, AlertRule, NotificationChannel
from apps.alerts.notifications import DeliveryError, _public_address, deliver_delivery
from apps.alerts.api.serializers import NotificationChannelSerializer
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


@override_settings(APP_ENCRYPTION_KEYS=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="])
class AlertNotificationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="notify@example.com", password="Strong-pass-123")
        self.workspace = create_workspace(owner=self.owner, name="Notify", slug="notify-workspace")
        self.project, _ = create_project(workspace=self.workspace, actor=self.owner, name="App", platform="Django")
        self.rule = AlertRule.objects.create(workspace=self.workspace, project=self.project, name="Errors",
            rule_type=AlertRule.Type.ERROR_COUNT, created_by=self.owner)
        self.instance = AlertInstance.objects.create(rule=self.rule, deduplication_key="scope")

    def make_delivery(self, channel_type=NotificationChannel.Type.EMAIL, **configuration):
        defaults = {"email": "alerts@example.com", "webhook_url": ""}
        defaults.update(configuration)
        channel = NotificationChannel.objects.create(
            workspace=self.workspace, name="Ops", channel_type=channel_type,
            created_by=self.owner, **defaults,
        )
        return AlertDelivery.objects.create(instance=self.instance, channel=channel), channel

    @patch("apps.alerts.notifications.send_mail", return_value=1)
    def test_email_success_is_confirmed_and_idempotent(self, send_mail):
        delivery, _ = self.make_delivery()
        self.assertTrue(deliver_delivery(delivery.pk))
        self.assertFalse(deliver_delivery(delivery.pk))
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertEqual(delivery.attempts, 1)
        send_mail.assert_called_once()

    @patch("apps.alerts.notifications.send_mail", side_effect=RuntimeError("recipient and secret details"))
    def test_email_failure_is_tracked_without_persisting_exception_text(self, send_mail):
        delivery, _ = self.make_delivery()
        self.assertFalse(deliver_delivery(delivery.pk))
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, AlertDelivery.Status.FAILED)
        self.assertNotIn("secret", delivery.error_message)
        self.assertIsNotNone(delivery.next_attempt_at)

    @patch("apps.alerts.notifications._post_webhook")
    def test_webhook_success_uses_single_delivery_record(self, post):
        delivery, channel = self.make_delivery(
            NotificationChannel.Type.WEBHOOK, email="", webhook_url="https://hooks.example.com/secret-token"
        )
        self.assertNotIn("secret-token", channel.webhook_url_encrypted)
        self.assertEqual(channel.webhook_url, "https://hooks.example.com/secret-token")
        self.assertTrue(deliver_delivery(delivery.pk))
        post.assert_called_once()
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        serialized = NotificationChannelSerializer(channel).data
        self.assertTrue(serialized["webhook_configured"])
        self.assertNotIn("webhook_url", serialized)
        self.assertNotIn("secret-token", str(serialized))

    @patch("apps.alerts.notifications.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("10.0.0.8", 443))])
    def test_webhook_dns_private_address_is_rejected(self, getaddrinfo):
        with self.assertRaises(DeliveryError):
            _public_address("hooks.example.com")
        getaddrinfo.assert_called_once()

    @patch("apps.alerts.notifications.send_mail", return_value=0)
    def test_email_backend_must_confirm_success(self, send_mail):
        delivery, _ = self.make_delivery()
        self.assertFalse(deliver_delivery(delivery.pk))
        delivery.refresh_from_db()
        self.assertIn("did not confirm", delivery.error_message)
