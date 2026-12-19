import hashlib

from rest_framework import status
from rest_framework.test import APITestCase
from django.test import override_settings

from apps.accounts.models import User
from apps.common.crypto import decrypt_secret
from apps.workspaces.models import Invitation, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import create_workspace


@override_settings(APP_ENCRYPTION_KEYS=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="])
class WorkspaceAPITests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="api-owner@example.com", password="Strong-pass-123")
        self.client.force_authenticate(self.owner)

    def test_workspace_create_list_detail_and_soft_delete(self):
        response = self.client.post(
            "/api/v1/workspaces/", {"name": "API Team", "slug": "api-team"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        workspace_id = response.data["id"]
        self.assertEqual(self.client.get("/api/v1/workspaces/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(f"/api/v1/workspaces/{workspace_id}/").status_code, status.HTTP_200_OK)
        response = self.client.delete(f"/api/v1/workspaces/{workspace_id}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_workspace_endpoints_require_authentication(self):
        self.client.force_authenticate(user=None)
        response = self.client.get("/api/v1/workspaces/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_workspace_creation_validates_required_slug(self):
        response = self.client.post("/api/v1/workspaces/", {"name": "Missing slug"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invitation_acceptance_endpoint_creates_membership(self):
        created = self.client.post(
            "/api/v1/workspaces/", {"name": "Invite Team", "slug": "invite-api-team"}, format="json"
        )
        workspace_id = created.data["id"]
        role = ensure_system_roles()[Role.BuiltIn.MEMBER]
        invite = self.client.post(
            f"/api/v1/workspaces/{workspace_id}/invitations/",
            {"email": "invitee@example.com", "role_id": str(role.pk)}, format="json",
        )
        self.assertEqual(invite.status_code, status.HTTP_201_CREATED, invite.data)
        stored = Invitation.objects.get(pk=invite.data["id"])
        self.assertNotIn("token", invite.data)
        token = decrypt_secret(stored.delivery_token_encrypted)
        self.assertEqual(stored.token_hash, hashlib.sha256(token.encode()).hexdigest())
        invitee = User.objects.create_user(email="invitee@example.com", password="Strong-pass-123")
        self.client.force_authenticate(invitee)
        accepted = self.client.post(
            "/api/v1/workspaces/invitations/accept/", {"token": token}, format="json"
        )
        self.assertEqual(accepted.status_code, status.HTTP_201_CREATED, accepted.data)

    def test_role_endpoints_create_custom_role_and_assign_catalog_permissions(self):
        workspace = create_workspace(owner=self.owner, name="Roles", slug="role-api-team")
        roles_url = f"/api/v1/workspaces/{workspace.pk}/roles/"
        created = self.client.post(roles_url, {"name": "Support", "description": "Read access"}, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        role_id = created.data["id"]
        permissions = self.client.put(
            f"{roles_url}{role_id}/permissions/", {"permissions": ["workspace.read"]}, format="json"
        )
        self.assertEqual(permissions.status_code, status.HTTP_200_OK, permissions.data)
        self.assertEqual(permissions.data["permissions"], ["workspace.read"])

    def test_tenant_collection_endpoints_return_paginated_data(self):
        workspace = create_workspace(owner=self.owner, name="Collections", slug="collection-api-team")
        role = ensure_system_roles()[Role.BuiltIn.MEMBER]
        invited = self.client.post(
            f"/api/v1/workspaces/{workspace.pk}/invitations/",
            {"email": "listed-invite@example.com", "role_id": str(role.pk)}, format="json",
        )
        self.assertEqual(invited.status_code, status.HTTP_201_CREATED, invited.data)
        for suffix in ("members/", "invitations/", "roles/", "audit-logs/"):
            response = self.client.get(f"/api/v1/workspaces/{workspace.pk}/{suffix}")
            self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
            self.assertIn("results", response.data)
import hashlib

