from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.common.crypto import decrypt_secret
from apps.workspaces.models import Membership, Role, Workspace
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.invitation_service import (
    accept_invitation,
    create_invitation,
)
from apps.workspaces.services.membership_service import (
    leave_workspace,
    transfer_ownership,
)
from apps.workspaces.services.role_service import assign_permissions, create_custom_role
from apps.workspaces.services.workspace_service import (
    archive_workspace,
    create_workspace,
    delete_workspace,
    restore_workspace,
)


@override_settings(APP_ENCRYPTION_KEYS=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="])
class WorkspaceServiceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="owner@example.com", password="A-strong-pass-123"
        )
        self.roles = ensure_system_roles()
        self.workspace = create_workspace(
            owner=self.owner, name="Team", slug="service-team"
        )

    def test_creation_creates_owner_membership_and_audit(self):
        owner_membership = Membership.objects.get(
            workspace=self.workspace, user=self.owner
        )
        self.assertTrue(owner_membership.is_owner)
        self.assertEqual(owner_membership.role.codename, Role.BuiltIn.OWNER)
        self.assertTrue(
            self.workspace.audit_logs.filter(action="workspace.created").exists()
        )

    def test_archive_restore_and_soft_delete(self):
        self.workspace = archive_workspace(workspace=self.workspace, actor=self.owner)
        self.assertEqual(self.workspace.status, Workspace.Status.ARCHIVED)
        self.workspace = restore_workspace(workspace=self.workspace, actor=self.owner)
        self.assertEqual(self.workspace.status, Workspace.Status.ACTIVE)
        self.workspace = delete_workspace(workspace=self.workspace, actor=self.owner)
        with self.assertRaises(ValidationError):
            restore_workspace(workspace=self.workspace, actor=self.owner)
        self.assertIsNotNone(Workspace.objects.get(pk=self.workspace.pk).deleted_at)

    def test_invitation_acceptance_is_email_bound_and_single_use(self):
        invitee = User.objects.create_user(
            email="person@example.com", password="A-strong-pass-123"
        )
        invitation = create_invitation(
            workspace=self.workspace,
            actor=self.owner,
            email=invitee.email,
            role=self.roles[Role.BuiltIn.MEMBER],
        )
        token = decrypt_secret(invitation.delivery_token_encrypted)
        with self.assertRaises(PermissionDenied):
            accept_invitation(raw_token=token, user=self.owner)
        membership = accept_invitation(raw_token=token, user=invitee)
        self.assertEqual(membership.user, invitee)
        with self.assertRaises(ValidationError):
            accept_invitation(raw_token=token, user=invitee)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, invitation.Status.ACCEPTED)

    def test_owner_cannot_leave_and_transfer_is_transactional(self):
        with self.assertRaises(PermissionDenied):
            leave_workspace(workspace=self.workspace, actor=self.owner)
        admin = User.objects.create_user(
            email="admin@example.com", password="A-strong-pass-123"
        )
        admin_membership = Membership.objects.create(
            workspace=self.workspace,
            user=admin,
            role=self.roles[Role.BuiltIn.ADMIN],
            joined_at=timezone.now(),
        )
        transfer_ownership(
            workspace=self.workspace,
            target_membership_id=admin_membership.pk,
            actor=self.owner,
        )
        old_owner = Membership.objects.get(
            workspace=self.workspace, user=self.owner, status=Membership.Status.ACTIVE
        )
        admin_membership.refresh_from_db()
        self.assertEqual(old_owner.role.codename, Role.BuiltIn.ADMIN)
        self.assertTrue(admin_membership.is_owner)
        self.assertEqual(
            Membership.objects.filter(
                workspace=self.workspace, status="active", is_owner=True
            ).count(),
            1,
        )

    def test_expired_invitation_cannot_be_accepted(self):
        invitee = User.objects.create_user(email="expired@example.com", password="A-strong-pass-123")
        invitation = create_invitation(
            workspace=self.workspace, actor=self.owner, email=invitee.email,
            role=self.roles[Role.BuiltIn.MEMBER],
        )
        token = decrypt_secret(invitation.delivery_token_encrypted)
        type(invitation).objects.filter(pk=invitation.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        with self.assertRaises(ValidationError):
            accept_invitation(raw_token=token, user=invitee)
        self.assertFalse(Membership.objects.filter(workspace=self.workspace, user=invitee).exists())

    def test_owner_can_assign_permissions_to_custom_role(self):
        role = create_custom_role(workspace=self.workspace, actor=self.owner, name="Read only")
        assign_permissions(workspace=self.workspace, actor=self.owner, role_id=role.pk, codenames=["workspace.read"])
        self.assertEqual(list(role.permissions.values_list("codename", flat=True)), ["workspace.read"])
