from django.test import TestCase
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.workspaces.models import Membership, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.role_service import assign_permissions, create_custom_role
from apps.workspaces.services.workspace_service import create_workspace


class RoleServiceTests(TestCase):
    def test_owner_can_create_role_and_assign_catalog_permissions(self):
        owner = User.objects.create_user(email="role-owner@example.com", password="Strong-pass-123")
        workspace = create_workspace(owner=owner, name="Roles", slug="role-service-team")
        role = create_custom_role(workspace=workspace, actor=owner, name="Read only")
        assign_permissions(workspace=workspace, actor=owner, role_id=role.pk, codenames=["workspace.read"])
        self.assertEqual(list(role.permissions.values_list("codename", flat=True)), ["workspace.read"])

    def test_admin_cannot_create_custom_roles(self):
        owner = User.objects.create_user(email="role-admin-owner@example.com", password="Strong-pass-123")
        admin = User.objects.create_user(email="role-admin@example.com", password="Strong-pass-123")
        roles = ensure_system_roles()
        workspace = create_workspace(owner=owner, name="Roles", slug="role-admin-team")
        Membership.objects.create(workspace=workspace, user=admin, role=roles[Role.BuiltIn.ADMIN], joined_at=workspace.created_at)
        with self.assertRaises(PermissionDenied):
            create_custom_role(workspace=workspace, actor=admin, name="Forbidden")
