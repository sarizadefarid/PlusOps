from django.test import TestCase

from apps.accounts.models import User
from apps.projects import selectors
from apps.projects.models import APIKey, Environment, Project
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


class ProjectSelectorTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="selector-owner@example.com", password="Strong-pass-123"
        )
        self.workspace = create_workspace(
            owner=self.user, name="Selectors", slug="selectors-workspace"
        )
        self.project, self.keys = create_project(
            workspace=self.workspace, actor=self.user, name="Monitor", platform="Django"
        )

    def test_project_reads_are_workspace_scoped(self):
        other_workspace = create_workspace(
            owner=self.user, name="Other", slug="selectors-other"
        )
        self.assertEqual(
            selectors.get_project(workspace=self.workspace, project_id=self.project.pk),
            self.project,
        )
        self.assertIsNone(
            selectors.get_project(workspace=other_workspace, project_id=self.project.pk)
        )
        self.assertEqual(
            selectors.get_workspace_projects(workspace=self.workspace).count(), 1
        )

    def test_environment_and_active_key_metadata_do_not_expose_hash(self):
        environment = selectors.get_environment(
            project=self.project, name=Environment.Name.STAGING
        )
        self.assertIsNotNone(environment)
        metadata = selectors.get_active_api_key_metadata(environment=environment)
        self.assertEqual(metadata["environment_id"], environment.pk)
        self.assertNotIn("key_hash", metadata)
        self.assertEqual(
            selectors.get_project_environments(project=self.project).count(), 3
        )

    def test_soft_deleted_projects_are_hidden_by_default(self):
        self.project.deleted_at = self.project.created_at
        self.project.save(update_fields=("deleted_at",))
        self.assertFalse(
            selectors.get_workspace_projects(workspace=self.workspace).exists()
        )
        self.assertIsNone(
            selectors.get_project(workspace=self.workspace, project_id=self.project.pk)
        )
        self.assertEqual(selectors.count_billable_projects(workspace=self.workspace), 0)
        self.assertIsNotNone(
            selectors.get_project(
                workspace=self.workspace,
                project_id=self.project.pk,
                include_deleted=True,
            )
        )
