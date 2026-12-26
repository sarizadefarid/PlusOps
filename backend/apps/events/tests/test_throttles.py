import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.projects.models import Environment
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


class IngestionThrottleTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(
            email="ingestion-throttle@example.com", password="Strong-pass-123"
        )
        workspace = create_workspace(
            owner=self.owner, name="Throttle", slug="ingestion-throttle"
        )
        project, self.keys = create_project(
            workspace=workspace,
            actor=self.owner,
            name="App",
            platform="Django",
        )
        self.environment = project.environments.get(
            name=Environment.Name.DEVELOPMENT
        )

    @staticmethod
    def event(event_id):
        return {
            "event_type": "request_failed",
            "category": "technical",
            "level": "error",
            "external_id": event_id,
        }

    def post_single(self, key, event_id):
        return self.client.post(
            reverse("events:ingest"),
            self.event(event_id),
            format="json",
            HTTP_X_API_KEY=key,
        )

    @patch.dict("apps.events.api.throttles.IngestionKeyThrottle.THROTTLE_RATES", {"ingestion": "1/minute"})
    def test_throttle_is_per_environment_and_shared_by_single_and_batch_routes(self):
        key = self.keys[Environment.Name.DEVELOPMENT]
        first = self.post_single(key, "development-1")
        blocked_single = self.post_single(key, "development-2")
        blocked_batch = self.client.post(
            reverse("events:ingest-batch"),
            {"events": [self.event("development-3")]},
            format="json",
            HTTP_X_API_KEY=key,
        )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        self.assertEqual(blocked_single.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(blocked_batch.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        # A different environment's still-valid key gets an independent bucket.
        staging_key = self.keys[Environment.Name.STAGING]
        staging = self.post_single(staging_key, "staging-1")
        self.assertEqual(staging.status_code, status.HTTP_201_CREATED, staging.data)


PRODUCTION_TEST_SECRET_KEY = "settings-test-secret-key-0123456789abcdefghijklmnopqrstuvwxyz"


class ProductionEntryPointTests(APITestCase):
    def test_production_settings_reject_weak_secret_key(self):
        backend_dir = Path(__file__).resolve().parents[3]
        for weak_key in ("short-key", "django-insecure-" + "x" * 60):
            with self.subTest(secret_key=weak_key[:20]):
                child_env = os.environ.copy()
                child_env.update(
                    {
                        "DJANGO_SETTINGS_MODULE": "config.settings.production",
                        "SECRET_KEY": weak_key,
                        "ALLOWED_HOSTS": "audit.example.test",
                        "DB_NAME": "plusops_test",
                        "DB_USER": "plusops_test",
                        "DB_PASSWORD": "plusops_test",
                    }
                )
                result = subprocess.run(
                    [sys.executable, "-c", "import django; django.setup()"],
                    cwd=backend_dir,
                    env=child_env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("SECRET_KEY must be a long, random", result.stderr)

    def test_wsgi_and_asgi_default_to_hardened_production_settings(self):
        backend_dir = Path(__file__).resolve().parents[3]
        cases = (
            ("wsgi", None, "django.core.cache.backends.db.DatabaseCache"),
            ("asgi", None, "django.core.cache.backends.db.DatabaseCache"),
            ("wsgi", "redis://localhost:6379/2", "django.core.cache.backends.redis.RedisCache"),
        )
        for entrypoint, cache_url, cache_backend in cases:
            with self.subTest(entrypoint=entrypoint, cache_url=cache_url):
                child_env = os.environ.copy()
                # Variables the surrounding environment (e.g. compose) may set
                # and that change the asserted settings.
                for name in (
                    "DJANGO_SETTINGS_MODULE", "TRUSTED_PROXY_COUNT", "CACHE_URL",
                    "SENTRY_DSN", "API_DOCS_PUBLIC", "SECURE_SSL_REDIRECT",
                ):
                    child_env.pop(name, None)
                if cache_url:
                    child_env["CACHE_URL"] = cache_url
                child_env.update(
                    {
                        "SECRET_KEY": PRODUCTION_TEST_SECRET_KEY,
                        "ALLOWED_HOSTS": "audit.example.test",
                        "DB_NAME": "plusops_test",
                        "DB_USER": "plusops_test",
                        "DB_PASSWORD": "plusops_test",
                        "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                        "EMAIL_HOST": "mail.smtp2go.com",
                        "EMAIL_USE_TLS": "True",
                        "EMAIL_USE_SSL": "False",
                        "FRONTEND_URL": "https://app.example.test",
                        "APP_ENCRYPTION_KEYS": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
                        "CELERY_BROKER_URL": "redis://localhost:6379/0",
                        "CELERY_RESULT_BACKEND": "redis://localhost:6379/1",
                    }
                )
                script = (
                    f"import config.{entrypoint}\n"
                    "from django.conf import settings\n"
                    "assert settings.SETTINGS_MODULE == 'config.settings.production'\n"
                    "assert settings.DEBUG is False\n"
                    "assert settings.ALLOWED_HOSTS == ['audit.example.test']\n"
                    "assert settings.SECURE_SSL_REDIRECT is True\n"
                    "assert settings.SESSION_COOKIE_SECURE is True\n"
                    "assert settings.CSRF_COOKIE_SECURE is True\n"
                    f"assert settings.CACHES['default']['BACKEND'] == {cache_backend!r}\n"
                    "assert settings.SPECTACULAR_SETTINGS['SERVE_PERMISSIONS'] == "
                    "['rest_framework.permissions.IsAdminUser']\n"
                    "assert settings.REST_FRAMEWORK['NUM_PROXIES'] == 1\n"
                )
                result = subprocess.run(
                    [sys.executable, "-c", script],
                    cwd=backend_dir,
                    env=child_env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)


class ProductionEmailSettingsTests(SimpleTestCase):
    """Production must refuse email settings that produce broken or unsafe mail."""

    def run_production(self, **overrides):
        backend_dir = Path(__file__).resolve().parents[3]
        child_env = os.environ.copy()
        for name in ("DJANGO_SETTINGS_MODULE", "CACHE_URL", "SENTRY_DSN"):
            child_env.pop(name, None)
        child_env.update(
            {
                "DJANGO_SETTINGS_MODULE": "config.settings.production",
                "SECRET_KEY": PRODUCTION_TEST_SECRET_KEY,
                "ALLOWED_HOSTS": "audit.example.test",
                "DB_NAME": "plusops_test",
                "DB_USER": "plusops_test",
                "DB_PASSWORD": "plusops_test",
                "APP_ENCRYPTION_KEYS": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
                "CELERY_BROKER_URL": "redis://localhost:6379/0",
                "CELERY_RESULT_BACKEND": "redis://localhost:6379/1",
                "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                "EMAIL_HOST": "mail.smtp2go.com",
                "EMAIL_USE_TLS": "True",
                "EMAIL_USE_SSL": "False",
                "FRONTEND_URL": "https://app.example.test",
                **overrides,
            }
        )
        return subprocess.run(
            [sys.executable, "-c", "import django; django.setup()"],
            cwd=backend_dir,
            env=child_env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_valid_smtp2go_configuration_starts(self):
        result = self.run_production()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_non_https_frontend_url(self):
        for url in ("http://app.example.test", "localhost:5173"):
            with self.subTest(url=url):
                result = self.run_production(FRONTEND_URL=url)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("FRONTEND_URL must be the public https://", result.stderr)

    def test_rejects_smtp_without_host_and_tls_with_ssl(self):
        result = self.run_production(EMAIL_HOST="")
        self.assertIn("EMAIL_HOST must be set", result.stderr)
        result = self.run_production(EMAIL_USE_SSL="True")
        self.assertIn("mutually exclusive", result.stderr)
