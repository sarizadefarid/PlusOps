from django.core import mail
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.common.crypto import decrypt_secret
from apps.workspaces.models import Invitation, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.invitation_service import create_invitation
from apps.workspaces.services.workspace_service import create_workspace
from apps.workspaces.tasks import send_invitation_email_task


@override_settings(
    APP_ENCRYPTION_KEYS=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="],
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="https://app.example.test",
)
class InvitationDeliveryTests(TestCase):
    def test_email_contains_delivery_token_and_database_ciphertext_is_erased(self):
        owner = User.objects.create_user(
            email="sender@example.com", password="Secure-Pass-123!"
        )
        workspace = create_workspace(owner=owner, name="Delivery", slug="delivery-workspace")
        role = ensure_system_roles()[Role.BuiltIn.MEMBER]
        invitation = create_invitation(
            workspace=workspace,
            actor=owner,
            email="recipient@example.com",
            role=role,
        )
        raw_token = decrypt_secret(invitation.delivery_token_encrypted)

        self.assertTrue(send_invitation_email_task.run(str(invitation.pk)))

        invitation.refresh_from_db()
        self.assertEqual(invitation.delivery_status, Invitation.DeliveryStatus.SENT)
        self.assertEqual(invitation.delivery_token_encrypted, "")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(raw_token, mail.outbox[0].body)
        self.assertIn("POST /api/v1/workspaces/invitations/accept/", mail.outbox[0].body)
        link = f"https://app.example.test/invitations/accept?token={raw_token}"
        self.assertIn(link, mail.outbox[0].body)
        html, mimetype = mail.outbox[0].alternatives[0]
        self.assertEqual(mimetype, "text/html")
        self.assertIn(link, html.replace("&amp;", "&"))
