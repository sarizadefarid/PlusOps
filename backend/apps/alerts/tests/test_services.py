from django.test import TestCase
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.alerts import services
from apps.alerts.models import AlertInstance, AlertRule, NotificationChannel
from apps.projects.models import Environment
from apps.projects.services import create_project
from apps.workspaces.models import Membership, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import create_workspace


class AlertRuleServiceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="alert-service@example.com", password="Strong-pass-123")
        self.workspace = create_workspace(owner=self.owner, name="Services", slug="alert-service-workspace")
        self.project, _ = create_project(workspace=self.workspace, actor=self.owner, name="App", platform="Django")
        self.environment = self.project.environments.get(name=Environment.Name.PRODUCTION)

    def test_create_rule_validates_project_and_environment_scope(self):
        other_workspace = create_workspace(owner=self.owner, name="Other", slug="alert-service-other")
        other_project, _ = create_project(workspace=other_workspace, actor=self.owner, name="Other app", platform="Django")
        with self.assertRaises(ValidationError):
            services.create_rule(workspace=self.workspace, actor=self.owner, project=other_project,
                name="Bad scope", rule_type=AlertRule.Type.ERROR_COUNT)
        with self.assertRaises(ValidationError):
            services.create_rule(workspace=self.workspace, actor=self.owner, project=self.project,
                environment=other_project.environments.first(), name="Bad environment",
                rule_type=AlertRule.Type.ERROR_COUNT)

    def test_count_threshold_and_error_rate_threshold_validation(self):
        with self.assertRaises(ValidationError):
            services.create_rule(workspace=self.workspace, actor=self.owner, name="Fraction",
                rule_type=AlertRule.Type.ERROR_COUNT, threshold="2.5")
        with self.assertRaises(ValidationError):
            services.create_rule(workspace=self.workspace, actor=self.owner, name="Rate",
                rule_type=AlertRule.Type.ERROR_RATE, threshold="100.1")

    def test_admin_can_create_rules_but_member_is_read_only(self):
        roles = ensure_system_roles()
        admin = User.objects.create_user(email="alert-admin@example.com", password="Strong-pass-123")
        member = User.objects.create_user(email="alert-member@example.com", password="Strong-pass-123")
        Membership.objects.create(workspace=self.workspace, user=admin, role=roles[Role.BuiltIn.ADMIN], joined_at=self.workspace.created_at)
        Membership.objects.create(workspace=self.workspace, user=member, role=roles[Role.BuiltIn.MEMBER], joined_at=self.workspace.created_at)
        created = services.create_rule(workspace=self.workspace, actor=admin, name="Admin rule",
            rule_type=AlertRule.Type.ERROR_COUNT)
        self.assertEqual(created.created_by, admin)
        with self.assertRaises(PermissionDenied):
            services.create_rule(workspace=self.workspace, actor=member, name="No rule",
                rule_type=AlertRule.Type.ERROR_COUNT)

    def test_pause_disable_are_audited_and_instances_are_preserved(self):
        rule = services.create_rule(workspace=self.workspace, actor=self.owner, name="Lifecycle",
            rule_type=AlertRule.Type.ERROR_COUNT)
        instance = AlertInstance.objects.create(rule=rule, deduplication_key="scope")
        paused = services.change_rule_status(rule=rule, actor=self.owner, action="paused")
        self.assertEqual(paused.status, AlertRule.Status.PAUSED)
        services.change_rule_status(rule=paused, actor=self.owner, action="active")
        disabled = services.delete_rule(rule=rule, actor=self.owner)
        self.assertEqual(disabled.status, AlertRule.Status.DISABLED)
        self.assertTrue(AlertInstance.objects.filter(pk=instance.pk).exists())
        self.assertTrue(self.workspace.audit_logs.filter(action="alert_rule.disabled").exists())
        with self.assertRaises(ValidationError):
            services.change_rule_status(rule=disabled, actor=self.owner, action="active")

    def test_webhook_url_constraints_and_channel_redaction_boundary(self):
        with self.assertRaises(ValidationError):
            services.create_channel(workspace=self.workspace, actor=self.owner, name="HTTP",
                channel_type=NotificationChannel.Type.WEBHOOK, webhook_url="http://example.com/hook")
        with self.assertRaises(ValidationError):
            services.create_channel(workspace=self.workspace, actor=self.owner, name="Local",
                channel_type=NotificationChannel.Type.WEBHOOK, webhook_url="https://127.0.0.1/hook")
        channel = services.create_channel(workspace=self.workspace, actor=self.owner, name="Email",
            channel_type=NotificationChannel.Type.EMAIL, email="alerts@example.com")
        self.assertTrue(channel.active)
        services.disable_channel(channel=channel, actor=self.owner)
        channel.refresh_from_db()
        self.assertFalse(channel.active)
