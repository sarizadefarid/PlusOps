from unittest.mock import patch

from django.db import IntegrityError
from django.test import TestCase
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.projects import selectors, services
from apps.projects.models import APIKey, Environment, Project
from apps.workspaces.models import Membership, Role
from apps.workspaces.services.workspace_service import create_workspace


class ProjectServiceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="service-owner@example.com", password="Strong-pass-123"
        )
        self.workspace = create_workspace(
            owner=self.owner, name="Services", slug="services-workspace"
        )

    def test_create_creates_three_environments_and_one_hashed_key_each(self):
        project, plaintext = services.create_project(
            workspace=self.workspace, actor=self.owner, name="API", platform="Django"
        )
        self.assertEqual(set(plaintext), set(Environment.Name.values))
        self.assertEqual(project.environments.count(), 3)
        for environment in project.environments.all():
            key = APIKey.objects.get(environment=environment, revoked_at__isnull=True)
            self.assertNotEqual(key.key_hash, plaintext[environment.name])
            self.assertEqual(len(key.key_hash), 64)

    def test_project_limit_and_soft_deleted_exclusion(self):
        for index in range(5):
            services.create_project(
                workspace=self.workspace,
                actor=self.owner,
                name=f"Project {index}",
                platform="Node",
            )
        with self.assertRaises(services.ProjectConflict):
            services.create_project(
                workspace=self.workspace,
                actor=self.owner,
                name="Sixth",
                platform="Node",
            )
        project = Project.objects.get(workspace=self.workspace, name="Project 0")
        services.archive_project(project=project, actor=self.owner)
        with self.assertRaises(services.ProjectConflict):
            services.create_project(
                workspace=self.workspace,
                actor=self.owner,
                name="Still full",
                platform="Node",
            )
        services.soft_delete_project(project=project, actor=self.owner)
        services.create_project(
            workspace=self.workspace,
            actor=self.owner,
            name="Replacement",
            platform="Node",
        )

    def test_archive_and_delete_revoke_keys_and_restoration_does_not_reactivate(self):
        project, _ = services.create_project(
            workspace=self.workspace,
            actor=self.owner,
            name="Lifecycle",
            platform="React",
        )
        services.archive_project(project=project, actor=self.owner)
        self.assertFalse(
            APIKey.objects.filter(
                environment__project=project, revoked_at__isnull=True
            ).exists()
        )
        services.restore_project(project=project, actor=self.owner)
        self.assertFalse(
            APIKey.objects.filter(
                environment__project=project, revoked_at__isnull=True
            ).exists()
        )
        services.soft_delete_project(project=project, actor=self.owner)
        restored = services.restore_deleted_project(project=project, actor=self.owner)
        self.assertIsNone(restored.deleted_at)
        self.assertFalse(
            APIKey.objects.filter(
                environment__project=project, revoked_at__isnull=True
            ).exists()
        )

    def test_update_archive_and_duplicate_name_rules(self):
        project, _ = services.create_project(
            workspace=self.workspace, actor=self.owner, name="First", platform="Django"
        )
        services.update_project(
            project=project, actor=self.owner, description="Updated"
        )
        self.assertEqual(Project.objects.get(pk=project.pk).description, "Updated")
        with self.assertRaises(services.ProjectConflict):
            services.create_project(
                workspace=self.workspace,
                actor=self.owner,
                name="First",
                platform="React",
            )
        services.archive_project(project=project, actor=self.owner)
        with self.assertRaises(ValidationError):
            services.update_project(project=project, actor=self.owner, description="No")

    def test_soft_deleted_name_can_be_reused_but_old_project_cannot_restore(self):
        old_project, _ = services.create_project(
            workspace=self.workspace, actor=self.owner, name="Reusable", platform="Django"
        )
        services.soft_delete_project(project=old_project, actor=self.owner)
        replacement, _ = services.create_project(
            workspace=self.workspace, actor=self.owner, name="Reusable", platform="React"
        )
        self.assertNotEqual(old_project.pk, replacement.pk)
        with self.assertRaises(services.ProjectConflict):
            services.restore_deleted_project(project=old_project, actor=self.owner)

    def test_key_rotation_revokes_old_hash_and_preserves_old_record(self):
        project, _initial_keys = services.create_project(
            workspace=self.workspace, actor=self.owner, name="Keys", platform="Node"
        )
        environment = selectors.get_environment(
            project=project, name=Environment.Name.PRODUCTION
        )
        old = APIKey.objects.get(environment=environment, revoked_at__isnull=True)
        replacement, plaintext = services.rotate_api_key(
            environment=environment, actor=self.owner
        )
        old.refresh_from_db()
        self.assertIsNotNone(old.revoked_at)
        self.assertEqual(replacement.environment, environment)
        self.assertNotEqual(replacement.key_hash, plaintext)
        self.assertEqual(APIKey.objects.filter(environment=environment).count(), 2)

    def test_permission_enforcement_and_transaction_rollback(self):
        viewer = User.objects.create_user(
            email="service-viewer@example.com", password="Strong-pass-123"
        )
        role = Role.objects.get(workspace=None, codename=Role.BuiltIn.VIEWER)
        Membership.objects.create(
            workspace=self.workspace,
            user=viewer,
            role=role,
            joined_at=self.workspace.created_at,
        )
        with self.assertRaises(PermissionDenied):
            services.create_project(
                workspace=self.workspace, actor=viewer, name="Denied", platform="Node"
            )

    def test_environment_or_key_failure_rolls_back_project_creation(self):
        with (
            patch(
                "apps.projects.services._create_api_key_record",
                side_effect=IntegrityError("simulated key insert failure"),
            ),
            self.assertRaises(services.ProjectConflict),
        ):
            services.create_project(
                workspace=self.workspace,
                actor=self.owner,
                name="Rollback",
                platform="Node",
            )
        self.assertFalse(
            Project.objects.filter(workspace=self.workspace, name="Rollback").exists()
        )
        self.assertFalse(
            Environment.objects.filter(
                project__workspace=self.workspace, project__name="Rollback"
            ).exists()
        )
