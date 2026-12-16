from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.workspaces.services.workspace_service import create_workspace


class TenantIsolationTests(APITestCase):
    def test_guessed_workspace_id_does_not_expose_another_tenant(self):
        owner = User.objects.create_user(email="tenant-owner@example.com", password="Strong-pass-123")
        stranger = User.objects.create_user(email="tenant-stranger@example.com", password="Strong-pass-123")
        workspace = create_workspace(owner=owner, name="Hidden", slug="hidden-tenant")
        self.client.force_authenticate(stranger)
        for suffix in ("", "members/", "invitations/", "roles/", "audit-logs/"):
            response = self.client.get(f"/api/v1/workspaces/{workspace.pk}/{suffix}")
            self.assertIn(response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))
