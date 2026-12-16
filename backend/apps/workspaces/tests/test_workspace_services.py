from django.test import TestCase

from apps.accounts.models import User
from apps.workspaces.models import Workspace
from apps.workspaces.services.workspace_service import (
    archive_workspace, create_workspace, delete_workspace, restore_workspace,
)


class WorkspaceLifecycleServiceTests(TestCase):
    def test_lifecycle_and_terminal_soft_delete(self):
        owner = User.objects.create_user(email="lifecycle@example.com", password="Strong-pass-123")
        workspace = create_workspace(owner=owner, name="Lifecycle", slug="lifecycle-team")
        archive_workspace(workspace=workspace, actor=owner)
        restore_workspace(workspace=workspace, actor=owner)
        delete_workspace(workspace=workspace, actor=owner)
        workspace.refresh_from_db()
        self.assertIsNotNone(workspace.deleted_at)
        self.assertTrue(Workspace.objects.filter(pk=workspace.pk).exists())
