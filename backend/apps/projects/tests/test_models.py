from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import User
from apps.projects.models import APIKey, Environment, Project
from apps.workspaces.services.workspace_service import create_workspace


class ProjectsModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="model-owner@example.com", password="Strong-pass-123"
        )
        self.workspace = create_workspace(
            owner=self.user, name="Model workspace", slug="model-workspace"
        )

    def make_project(self, *, workspace=None, name="Portal"):
        return Project.objects.create(
            workspace=workspace or self.workspace,
            name=name,
            platform="Django",
            created_by=self.user,
        )

    def test_uuid_keys_and_relations(self):
        project = self.make_project()
        environment = Environment.objects.create(
            project=project, name=Environment.Name.DEVELOPMENT
        )
        key = APIKey.objects.create(environment=environment, key_hash="a" * 64)
        self.assertIsInstance(project.pk, __import__("uuid").UUID)
        self.assertEqual(environment.project, project)
        self.assertEqual(key.environment, environment)

    def test_project_name_is_unique_per_workspace_only(self):
        self.make_project()
        other_workspace = create_workspace(
            owner=self.user, name="Other", slug="other-model-workspace"
        )
        self.make_project(workspace=other_workspace)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_project()

    def test_environment_name_is_unique_per_project(self):
        project = self.make_project()
        Environment.objects.create(project=project, name=Environment.Name.STAGING)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Environment.objects.create(project=project, name=Environment.Name.STAGING)

    def test_one_active_key_but_multiple_revoked_keys_are_allowed(self):
        project = self.make_project()
        environment = Environment.objects.create(
            project=project, name=Environment.Name.PRODUCTION
        )
        APIKey.objects.create(environment=environment, key_hash="1" * 64)
        with self.assertRaises(IntegrityError), transaction.atomic():
            APIKey.objects.create(environment=environment, key_hash="2" * 64)
        APIKey.objects.filter(environment=environment).update(
            revoked_at=project.created_at
        )
        APIKey.objects.create(environment=environment, key_hash="3" * 64)
        self.assertEqual(APIKey.objects.filter(environment=environment).count(), 2)
        self.assertEqual(
            APIKey.objects.filter(
                environment=environment, revoked_at__isnull=True
            ).count(),
            1,
        )
