import hashlib

from django.test import TestCase, override_settings
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.common.crypto import decrypt_secret
from apps.workspaces.models import Invitation, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.invitation_service import accept_invitation, create_invitation
from apps.workspaces.services.workspace_service import create_workspace


@override_settings(APP_ENCRYPTION_KEYS=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="])
class InvitationServiceTests(TestCase):
    def test_tokens_are_hashed_and_acceptance_checks_email(self):
        owner = User.objects.create_user(email="invite-owner@example.com", password="Strong-pass-123")
        target = User.objects.create_user(email="invite-target@example.com", password="Strong-pass-123")
        workspace = create_workspace(owner=owner, name="Invites", slug="invite-service-team")
        role = ensure_system_roles()[Role.BuiltIn.MEMBER]
        invitation = create_invitation(workspace=workspace, actor=owner, email=target.email, role=role)
        raw_token = decrypt_secret(invitation.delivery_token_encrypted)
        self.assertNotEqual(invitation.token_hash, raw_token)
        self.assertEqual(invitation.token_hash, hashlib.sha256(raw_token.encode()).hexdigest())
        with self.assertRaises(PermissionDenied):
            accept_invitation(raw_token=raw_token, user=owner)
        self.assertEqual(accept_invitation(raw_token=raw_token, user=target).user, target)
        invitation.refresh_from_db()
        self.assertEqual(invitation.delivery_token_encrypted, "")
