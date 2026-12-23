from unittest import mock

from django.db import OperationalError
from django.test import TestCase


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
