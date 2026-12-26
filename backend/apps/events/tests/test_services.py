import hashlib

from django.test import TestCase
from django.db import IntegrityError, transaction
from rest_framework.exceptions import AuthenticationFailed

from apps.accounts.models import User
from apps.events.models import Event
from apps.events.services import authenticate_ingestion_key, ingest_batch, ingest_one
from apps.projects.models import APIKey, Environment, Project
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
        self.project = project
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

    def test_ingestion_redacts_nested_payload_and_context_secrets(self):
        event, _ = ingest_one(
            environment=self.environment,
            data=self.event_data(
                payload={"user": {"password": "p@ss", "name": "Ada"}},
                context={"Authorization": "Bearer abc.def", "note": "token=xyz"},
            ),
        )
        self.assertEqual(event.payload["user"]["password"], "[REDACTED]")
        self.assertEqual(event.payload["user"]["name"], "Ada")
        self.assertEqual(event.context["Authorization"], "[REDACTED]")
        self.assertEqual(event.context["note"], "token=[REDACTED]")

    def test_database_rejects_event_environment_from_another_project(self):
        other_project = Project.objects.create(
            workspace=self.project.workspace,
            created_by=self.user,
            name="Other",
            platform="Django",
        )
        other_environment = other_project.environments.create(name=Environment.Name.DEVELOPMENT)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Event.objects.create(
                project=self.project,
                environment=other_environment,
                event_type="invalid_scope",
                category=Event.Category.TECHNICAL,
                occurred_at=self.environment.created_at,
            )


class IngestionHardeningTests(TestCase):
    """Regression tests for audit findings SEC-01, SEC-03 and BUG-02."""

    def setUp(self):
        self.attacker = User.objects.create_user(
            email="attacker@example.com", password="Strong-pass-123"
        )
        self.victim = User.objects.create_user(
            email="victim@example.com", password="Strong-pass-123"
        )
        self.attacker_ws = create_workspace(
            owner=self.attacker, name="Attacker", slug="attacker-ws"
        )
        victim_ws = create_workspace(owner=self.victim, name="Victim", slug="victim-ws")
        project, keys = create_project(
            workspace=self.attacker_ws, actor=self.attacker, name="Mine", platform="Go"
        )
        self.key = keys[Environment.Name.PRODUCTION]
        self.environment = project.environments.get(name=Environment.Name.PRODUCTION)
        self.victim_project, _ = create_project(
            workspace=victim_ws, actor=self.victim, name="Theirs", platform="Go"
        )
        self.victim_env = self.victim_project.environments.get(
            name=Environment.Name.PRODUCTION
        )

    def base(self, **extra):
        return {"event_type": "x", "category": "technical", "level": "error", **extra}

    def test_batch_cannot_write_into_another_tenants_project(self):
        results = ingest_batch(
            environment=self.environment,
            events=[
                self.base(project_id=str(self.victim_project.pk)),
                self.base(environment_id=str(self.victim_env.pk)),
                self.base(project=str(self.victim_project.pk)),
                self.base(issue_id="00000000-0000-0000-0000-000000000000"),
                self.base(received_at="2020-01-01T00:00:00Z"),
            ],
        )
        self.assertEqual({r["status"] for r in results}, {"rejected"})
        self.assertFalse(Event.objects.filter(project=self.victim_project).exists())
        self.assertEqual(Event.objects.count(), 0)

    def test_malformed_batch_items_are_rejected_not_500(self):
        results = ingest_batch(
            environment=self.environment,
            events=[
                self.base(message=123),
                self.base(occurred_at=1700000000),
                self.base(occurred_at="2026-01-01T00:00:00"),
                self.base(external_id=""),
                self.base(external_id=5),
                self.base(level=["error"]),
                self.base(category={"a": 1}),
                self.base(payload=[1, 2]),
                self.base(release=None, sdk_name=None, message=None),
            ],
        )
        self.assertEqual(
            [r["status"] for r in results], ["rejected"] * 8 + ["accepted"]
        )
        self.assertEqual(Event.objects.count(), 1)

    def test_keys_stop_working_for_inactive_workspaces(self):
        from apps.workspaces.models import Workspace

        self.assertEqual(authenticate_ingestion_key(self.key), self.environment)
        for status in (Workspace.Status.ARCHIVED, Workspace.Status.SUSPENDED):
            Workspace.objects.filter(pk=self.attacker_ws.pk).update(status=status)
            with self.assertRaises(AuthenticationFailed):
                authenticate_ingestion_key(self.key)
        Workspace.objects.filter(pk=self.attacker_ws.pk).update(
            status=Workspace.Status.ACTIVE, deleted_at="2026-01-01T00:00:00Z"
        )
        with self.assertRaises(AuthenticationFailed):
            authenticate_ingestion_key(self.key)
