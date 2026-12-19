import hashlib

from django.test import TestCase
from rest_framework.exceptions import AuthenticationFailed

from apps.accounts.models import User
from apps.events.models import Event
from apps.events.services import authenticate_ingestion_key, ingest_batch, ingest_one
from apps.projects.models import APIKey, Environment
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


class EventServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="events@example.com", password="Strong-pass-123"
        )
        workspace = create_workspace(owner=self.user, name="Events", slug="events-test")
        project, keys = create_project(
            workspace=workspace, actor=self.user, name="App", platform="Django"
        )
        self.environment = project.environments.get(name=Environment.Name.DEVELOPMENT)
        self.key = keys[Environment.Name.DEVELOPMENT]

    def event_data(self, **overrides):
        data = {
            "event_type": "payment_failed",
            "category": "technical",
            "level": "error",
        }
        data.update(overrides)
        return data

    def test_key_authentication_and_revocation(self):
        self.assertEqual(authenticate_ingestion_key(self.key), self.environment)
        APIKey.objects.filter(
            environment=self.environment, revoked_at__isnull=True
        ).update(revoked_at="2026-01-01T00:00:00Z")
        with self.assertRaises(AuthenticationFailed):
            authenticate_ingestion_key(self.key)
        with self.assertRaises(AuthenticationFailed):
            authenticate_ingestion_key("invalid")

    def test_single_ingestion_is_idempotent(self):
        data = self.event_data(external_id="client-1")
        first, created = ingest_one(environment=self.environment, data=data)
        duplicate, duplicate_created = ingest_one(
            environment=self.environment, data=data
        )
        self.assertTrue(created)
        self.assertFalse(duplicate_created)
        self.assertEqual(first.pk, duplicate.pk)
        self.assertEqual(Event.objects.count(), 1)

    def test_batch_partially_accepts_invalid_events(self):
        results = ingest_batch(
            environment=self.environment,
            events=[
                self.event_data(external_id="ok"),
                self.event_data(event_type=""),
                self.event_data(external_id="ok"),
                [],
            ],
        )
        self.assertEqual(
            [r["status"] for r in results],
            ["accepted", "rejected", "duplicate", "rejected"],
        )
        self.assertEqual(Event.objects.count(), 1)

    def test_key_hash_is_sha256_of_issued_secret(self):
        record = APIKey.objects.get(
            environment=self.environment, revoked_at__isnull=True
        )
        self.assertEqual(record.key_hash, hashlib.sha256(self.key.encode()).hexdigest())
