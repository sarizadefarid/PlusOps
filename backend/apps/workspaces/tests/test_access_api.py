"""GET /workspaces/<id>/access/: the caller's own membership and effective permissions."""

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.workspaces.models import Membership
from apps.workspaces.models.role import PERMISSION_CATALOG, SYSTEM_ROLE_PERMISSIONS
from apps.workspaces.services import role_service
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import (
    archive_workspace, create_workspace, suspend_workspace,
)

PASSWORD = "Strong-pass-123"


def make_user(email):
    return User.objects.create_user(email=email, password=PASSWORD)


class WorkspaceAccessEndpointTests(APITestCase):
    def setUp(self):
        self.roles = ensure_system_roles()
        self.owner = make_user("access-owner@example.com")
        self.workspace = create_workspace(owner=self.owner, name="Access", slug="access")
        self.members = {}
        for codename in ("admin", "member", "viewer"):
            user = make_user(f"access-{codename}@example.com")
            Membership.objects.create(
                workspace=self.workspace, user=user, role=self.roles[codename],
                joined_at=timezone.now(),
            )
            self.members[codename] = user

    def url(self, workspace=None):
        return f"/api/v1/workspaces/{(workspace or self.workspace).pk}/access/"

    def test_owner_gets_every_permission(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["permissions"], sorted(PERMISSION_CATALOG))
        self.assertTrue(response.data["membership"]["is_owner"])
        self.assertEqual(response.data["membership"]["workspace_id"], self.workspace.pk)

    def test_each_built_in_role_gets_exactly_its_permissions(self):
        # Member and Viewer included: Member lacks role.read, so it cannot read
        # the roles list, but it can always read its own permissions here.
        for codename, user in self.members.items():
            with self.subTest(role=codename):
                self.client.force_authenticate(user)
                response = self.client.get(self.url())
                self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
                self.assertEqual(
                    response.data["permissions"], sorted(SYSTEM_ROLE_PERMISSIONS[codename])
                )
                self.assertFalse(response.data["membership"]["is_owner"])
                self.assertEqual(response.data["membership"]["user_id"], user.pk)

    def test_custom_role_without_workspace_read_still_gets_its_permissions(self):
        role = role_service.create_custom_role(
            workspace=self.workspace, actor=self.owner, name="Triage", description=""
        )
        role_service.assign_permissions(
            workspace=self.workspace, actor=self.owner, role_id=role.pk,
            codenames=["issue.read", "issue.manage"],
        )
        user = make_user("access-custom@example.com")
        Membership.objects.create(
            workspace=self.workspace, user=user, role=role, joined_at=timezone.now()
        )
        self.client.force_authenticate(user)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["permissions"], ["issue.manage", "issue.read"])

    def test_non_member_and_anonymous_are_refused(self):
        outsider = make_user("access-outsider@example.com")
        self.client.force_authenticate(outsider)
        self.assertIn(
            self.client.get(self.url()).status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url()).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_removed_member_is_refused(self):
        member = self.members["member"]
        Membership.objects.filter(workspace=self.workspace, user=member).update(
            status=Membership.Status.REMOVED, removed_at=timezone.now()
        )
        self.client.force_authenticate(member)
        self.assertIn(
            self.client.get(self.url()).status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )

    def test_suspended_workspace_is_readable_archived_is_not(self):
        suspend_workspace(workspace=self.workspace, actor=self.owner)
        self.client.force_authenticate(self.members["viewer"])
        self.assertEqual(self.client.get(self.url()).status_code, status.HTTP_200_OK)
        other = create_workspace(owner=self.owner, name="Gone", slug="gone")
        archive_workspace(workspace=other, actor=self.owner)
        self.client.force_authenticate(self.owner)
        self.assertIn(
            self.client.get(self.url(other)).status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )

    def test_accept_invitation_response_carries_workspace_id(self):
        # MembershipSerializer now includes workspace_id (used after accepting an invite).
        self.client.force_authenticate(self.owner)
        response = self.client.get(f"/api/v1/workspaces/{self.workspace.pk}/members/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            all(row["workspace_id"] == self.workspace.pk for row in response.data["results"])
        )
