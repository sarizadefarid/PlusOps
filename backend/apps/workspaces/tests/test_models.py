from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.workspaces.models import AuditLog, Invitation, Membership, Role, Workspace
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import create_workspace


class WorkspaceModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="owner@example.com", password="A-strong-pass-123"
        )

    def test_names_can_repeat_but_slugs_must_be_unique(self):
        one = create_workspace(owner=self.user, name="Same", slug="same-one")
        two = create_workspace(owner=self.user, name="Same", slug="same-two")
        self.assertEqual(one.name, two.name)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Workspace.objects.create(
                name="Other", slug="same-one", created_by=self.user
            )

    def test_membership_active_constraint_and_rejoin_history(self):
        workspace = create_workspace(owner=self.user, name="Team", slug="team")
        member = User.objects.create_user(
            email="member@example.com", password="A-strong-pass-123"
        )
        role = ensure_system_roles()[Role.BuiltIn.MEMBER]
        Membership.objects.create(
            workspace=workspace, user=member, role=role, joined_at=timezone.now()
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Membership.objects.create(
                workspace=workspace, user=member, role=role, joined_at=timezone.now()
            )
        Membership.objects.filter(workspace=workspace, user=member).update(
            status=Membership.Status.LEFT, left_at=timezone.now()
        )
        Membership.objects.create(
            workspace=workspace, user=member, role=role, joined_at=timezone.now()
        )
        self.assertEqual(
            Membership.objects.filter(workspace=workspace, user=member).count(), 2
        )

    def test_pending_invitation_is_unique_case_insensitively(self):
        workspace = create_workspace(owner=self.user, name="Team", slug="invite-team")
        role = ensure_system_roles()[Role.BuiltIn.MEMBER]
        Invitation.objects.create(
            workspace=workspace,
            email="new@example.com",
            role=role,
            token_hash="a" * 64,
            invited_by=self.user,
            expires_at=timezone.now() + timedelta(days=1),
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Invitation.objects.create(
                workspace=workspace,
                email="NEW@example.com",
                role=role,
                token_hash="b" * 64,
                invited_by=self.user,
                expires_at=timezone.now() + timedelta(days=1),
            )

    def test_audit_log_is_append_only(self):
        workspace = create_workspace(owner=self.user, name="Team", slug="audit-team")
        event = AuditLog.objects.filter(workspace=workspace).first()
        event.action = "tampered"
        with self.assertRaises(TypeError):
            event.save()
        with self.assertRaises(TypeError):
            event.delete()
        with self.assertRaises(TypeError):
            AuditLog.objects.filter(pk=event.pk).update(action="tampered")
        with self.assertRaises(TypeError):
            AuditLog.objects.filter(pk=event.pk).delete()
