from unittest import mock

from django.db import OperationalError
from django.test import SimpleTestCase, TestCase


class HealthEndpointTests(TestCase):
    def test_returns_ok_when_database_reachable(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertIn("no-cache", response["Cache-Control"])

    def test_returns_503_without_details_when_database_fails(self):
        with mock.patch(
            "apps.common.health.connection.cursor",
            side_effect=OperationalError("connection refused: secret-host"),
        ), self.assertLogs("apps.common.health", level="ERROR"):
            response = self.client.get("/health/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})
        self.assertNotIn(b"secret-host", response.content)

    def test_rejects_non_get_methods(self):
        response = self.client.post("/health/")

        self.assertEqual(response.status_code, 405)


class SecuritySettingsPresenceTests(SimpleTestCase):
    """Guards settings the audit fixes rely on (they once silently failed to land)."""

    def test_throttle_scopes_and_global_user_throttle_are_configured(self):
        from django.conf import settings

        rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        for scope in (
            "user", "login", "login_email", "sensitive", "sensitive_email",
            "token_refresh", "password_change", "invitation", "alert_channel", "ingestion",
        ):
            self.assertIn(scope, rates)
        self.assertIn(
            "rest_framework.throttling.UserRateThrottle",
            settings.REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"],
        )

    def test_celery_limits_and_token_purge_schedule_are_configured(self):
        from django.conf import settings

        self.assertLess(settings.CELERY_TASK_TIME_LIMIT, settings.CELERY_BROKER_TRANSPORT_OPTIONS["visibility_timeout"])
        self.assertLess(settings.CELERY_TASK_SOFT_TIME_LIMIT, settings.CELERY_TASK_TIME_LIMIT)
        self.assertEqual(
            settings.CELERY_BEAT_SCHEDULE["purge-expired-auth-tokens"]["task"],
            "apps.accounts.tasks.purge_expired_auth_tokens",
        )
        self.assertGreater(settings.EMAIL_TIMEOUT, 0)
