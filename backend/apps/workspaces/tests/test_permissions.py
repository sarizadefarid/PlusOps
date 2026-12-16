from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.workspaces.services.workspace_service import create_workspace


class WorkspacePermissionTests(APITestCase):
    def test_non_member_cannot_access_workspace(self):
        owner = User.objects.create_user(email="permission-owner@example.com", password="Strong-pass-123")
        stranger = User.objects.create_user(email="permission-stranger@example.com", password="Strong-pass-123")
        workspace = create_workspace(owner=owner, name="Private", slug="private-team")
        self.client.force_authenticate(stranger)
        response = self.client.get(f"/api/v1/workspaces/{workspace.pk}/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
