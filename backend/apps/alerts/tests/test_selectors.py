from django.test import TestCase

from apps.accounts.models import User
from apps.alerts import selectors
from apps.alerts.models import AlertInstance, AlertRule
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


class AlertSelectorTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="alert-select@example.com", password="Strong-pass-123")
        self.workspace = create_workspace(owner=self.owner, name="One", slug="alert-selector-one")
        self.other = create_workspace(owner=self.owner, name="Two", slug="alert-selector-two")
        self.project, _ = create_project(workspace=self.workspace, actor=self.owner, name="P", platform="Django")
        self.rule = AlertRule.objects.create(workspace=self.workspace, project=self.project, name="Rule",
            rule_type=AlertRule.Type.ERROR_COUNT, created_by=self.owner)
        self.instance = AlertInstance.objects.create(rule=self.rule, deduplication_key="scope")

    def test_rules_instances_and_details_are_workspace_scoped(self):
        self.assertEqual(list(selectors.get_rules(workspace=self.workspace)), [self.rule])
        self.assertIsNone(selectors.get_rule(workspace=self.other, rule_id=self.rule.pk))
        self.assertEqual(list(selectors.get_instances(workspace=self.workspace)), [self.instance])
        self.assertIsNone(selectors.get_instance(workspace=self.other, instance_id=self.instance.pk))
