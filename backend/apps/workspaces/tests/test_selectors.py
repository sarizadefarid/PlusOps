from django.test import TestCase

from apps.accounts.models import User
from apps.workspaces.models import Role
from apps.workspaces.selectors.membership_selectors import get_user_memberships
from apps.workspaces.selectors.workspace_selectors import get_user_workspaces
from apps.workspaces.services.workspace_service import create_workspace


class WorkspaceSelectorTests(TestCase):
    def test_user_queries_only_return_their_active_memberships(self):
        owner = User.objects.create_user(email="selector-owner@example.com", password="Strong-pass-123")
        stranger = User.objects.create_user(email="selector-stranger@example.com", password="Strong-pass-123")
        workspace = create_workspace(owner=owner, name="One", slug="selector-one")
        self.assertEqual(list(get_user_workspaces(user=owner)), [workspace])
        self.assertFalse(get_user_workspaces(user=stranger).exists())
        self.assertEqual(get_user_memberships(user=owner).count(), 1)
        self.assertEqual(get_user_memberships(user=owner).first().role.codename, Role.BuiltIn.OWNER)
