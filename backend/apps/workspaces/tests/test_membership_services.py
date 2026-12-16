from django.test import TestCase
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.workspaces.models import Membership, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.membership_service import leave_workspace, transfer_ownership
from apps.workspaces.services.workspace_service import create_workspace


class MembershipServiceTests(TestCase):
    def test_owner_transfer_demotes_old_owner_and_promotes_admin(self):
        owner = User.objects.create_user(email="transfer-owner@example.com", password="Strong-pass-123")
        admin = User.objects.create_user(email="transfer-admin@example.com", password="Strong-pass-123")
        roles = ensure_system_roles()
        workspace = create_workspace(owner=owner, name="Transfer", slug="transfer-team")
        target = Membership.objects.create(workspace=workspace, user=admin, role=roles[Role.BuiltIn.ADMIN], joined_at=timezone.now())
        transfer_ownership(workspace=workspace, target_membership_id=target.pk, actor=owner)
        target.refresh_from_db()
        old = Membership.objects.get(workspace=workspace, user=owner, status=Membership.Status.ACTIVE)
        self.assertTrue(target.is_owner)
        self.assertEqual(old.role.codename, Role.BuiltIn.ADMIN)
        self.assertEqual(Membership.objects.filter(workspace=workspace, status="active", is_owner=True).count(), 1)

    def test_owner_cannot_leave_without_transfer(self):
        owner = User.objects.create_user(email="leave-owner@example.com", password="Strong-pass-123")
        workspace = create_workspace(owner=owner, name="Leave", slug="leave-team")
        with self.assertRaises(PermissionDenied):
            leave_workspace(workspace=workspace, actor=owner)
