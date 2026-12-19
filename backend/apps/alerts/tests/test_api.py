from rest_framework import status
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.alerts.models import AlertDelivery, AlertInstance, AlertRule, NotificationChannel
from apps.projects.services import create_project
from apps.workspaces.models import Membership, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import create_workspace


@override_settings(APP_ENCRYPTION_KEYS=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="])
class AlertAPITests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="alerts-api@example.com", password="Strong-pass-123")
        self.workspace = create_workspace(owner=self.owner, name="API", slug="alerts-api-workspace")
        self.project, _ = create_project(workspace=self.workspace, actor=self.owner, name="App", platform="Django")
        self.environment = self.project.environments.first()
        self.client.force_authenticate(self.owner)
        self.params = f"?workspace_id={self.workspace.pk}"
        self.base = "/api/v1/alerts/"

    def test_rule_create_list_pause_activate_disable(self):
        response = self.client.post(self.base + "rules/" + self.params, {
            "name": "High errors", "rule_type": "error_count", "threshold": "10",
            "project_id": str(self.project.pk), "environment_id": str(self.environment.pk),
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        rule_id = response.data["id"]
        self.assertEqual(str(response.data["environment_id"]), str(self.environment.pk))
        self.assertEqual(self.client.get(self.base + "rules/" + self.params).status_code, status.HTTP_200_OK)
        detail = f"{self.base}rules/{rule_id}/"
        self.assertEqual(self.client.post(detail + "pause/" + self.params).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(detail + "activate/" + self.params).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(detail + "disable/" + self.params).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(detail + "activate/" + self.params).status_code, status.HTTP_400_BAD_REQUEST)

    def test_channel_endpoint_never_returns_webhook_url(self):
        url = "https://hooks.example.com/path/private-token"
        response = self.client.post(self.base + "channels/" + self.params, {
            "name": "On-call", "channel_type": "webhook", "webhook_url": url,
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(response.data["webhook_configured"])
        self.assertNotIn("webhook_url", response.data)
        self.assertNotIn("private-token", str(response.data))

    def test_api_authentication_rbac_and_tenant_scoping(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(self.base + "rules/" + self.params)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        member = User.objects.create_user(email="alerts-member@example.com", password="Strong-pass-123")
        role = ensure_system_roles()[Role.BuiltIn.MEMBER]
        Membership.objects.create(workspace=self.workspace, user=member, role=role, joined_at=self.workspace.created_at)
        self.client.force_authenticate(member)
        listing = self.client.get(self.base + "rules/" + self.params)
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        create = self.client.post(self.base + "rules/" + self.params, {
            "name": "Nope", "rule_type": "error_count", "threshold": 10,
        }, format="json")
        self.assertEqual(create.status_code, status.HTTP_403_FORBIDDEN)
        foreign_workspace = create_workspace(owner=self.owner, name="Foreign", slug="alerts-api-foreign")
        self.assertEqual(self.client.get(f"{self.base}rules/?workspace_id={foreign_workspace.pk}").status_code,
                         status.HTTP_404_NOT_FOUND)

    def test_nested_workspace_route_and_delivery_history_are_scoped(self):
        rule = AlertRule.objects.create(workspace=self.workspace, project=self.project, name="Rule",
            rule_type=AlertRule.Type.ERROR_COUNT, created_by=self.owner)
        channel = NotificationChannel.objects.create(workspace=self.workspace, name="Mail",
            channel_type=NotificationChannel.Type.EMAIL, email="alerts@example.com", created_by=self.owner)
        instance = AlertInstance.objects.create(rule=rule, deduplication_key="scope")
        AlertDelivery.objects.create(instance=instance, channel=channel)
        nested = f"/api/v1/workspaces/{self.workspace.pk}/alerts/instances/{instance.pk}/deliveries/"
        response = self.client.get(nested)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["results"][0]["channel_name"], "Mail")
