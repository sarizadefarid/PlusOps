from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.alerts.models import AlertInstance, AlertRule, NotificationChannel
from apps.projects.models import Environment
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


@override_settings(APP_ENCRYPTION_KEYS=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="])
class AlertModelTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="alert-model@example.com", password="Strong-pass-123")
        self.workspace = create_workspace(owner=self.owner, name="Alerts", slug="alert-model-workspace")
        self.project, _ = create_project(workspace=self.workspace, actor=self.owner, name="App", platform="Django")
        self.environment = self.project.environments.get(name=Environment.Name.PRODUCTION)
        self.rule = AlertRule.objects.create(
            workspace=self.workspace, project=self.project, environment=self.environment,
            name="Errors", rule_type=AlertRule.Type.ERROR_COUNT,
            created_by=self.owner,
        )

    def test_firing_instance_database_constraint_prevents_duplicates(self):
        AlertInstance.objects.create(rule=self.rule, deduplication_key="scope")
        with self.assertRaises(IntegrityError), transaction.atomic():
            AlertInstance.objects.create(rule=self.rule, deduplication_key="scope")

    def test_resolved_instance_allows_a_later_occurrence(self):
        instance = AlertInstance.objects.create(rule=self.rule, deduplication_key="scope")
        instance.status = AlertInstance.Status.RESOLVED
        instance.resolved_at = timezone.now()
        instance.save(update_fields=("status", "resolved_at"))
        self.assertNotEqual(
            AlertInstance.objects.create(rule=self.rule, deduplication_key="scope").pk,
            instance.pk,
        )

    def test_channel_configuration_constraint_rejects_mixed_channel_data(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            NotificationChannel.objects.create(
                workspace=self.workspace, name="Bad", channel_type=NotificationChannel.Type.EMAIL,
                email="alerts@example.com", webhook_url="https://example.com/hook", created_by=self.owner,
            )

    def test_rule_database_checks_reject_unbounded_windows(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            AlertRule.objects.create(
                workspace=self.workspace, name="Too wide", rule_type=AlertRule.Type.ERROR_RATE,
                evaluation_window=10081, created_by=self.owner,
            )
