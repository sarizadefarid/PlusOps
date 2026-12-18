from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.projects.models import APIKey, Environment, Project
from apps.workspaces.services.workspace_service import create_workspace


class ProjectsAPITests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="api-owner@example.com", password="Strong-pass-123"
        )
        self.workspace = create_workspace(
            owner=self.owner, name="API", slug="api-workspace"
        )
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        self.collection = reverse(
            "projects:project-list-create", kwargs={"workspace_id": self.workspace.pk}
        )

    def create_project(self):
        response = self.client.post(
            self.collection, {"name": "Portal", "platform": "Django"}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        return response

    def test_create_list_detail_and_plaintext_is_not_returned_again(self):
        created = self.create_project()
        self.assertEqual(len(created.data["api_keys"]), 3)
        key_hashes = set(APIKey.objects.values_list("key_hash", flat=True))
        self.assertTrue(
            all(row["key"] not in key_hashes for row in created.data["api_keys"])
        )
        self.assertEqual(self.client.get(self.collection).status_code, 200)
        detail_url = reverse(
            "projects:project-detail",
            kwargs={
                "workspace_id": self.workspace.pk,
                "project_id": created.data["project"]["id"],
            },
        )
        detail = self.client.get(detail_url)
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn("key_hash", str(detail.data))
        self.assertNotIn("key", detail.data)
        updated = self.client.patch(
            detail_url, {"description": "Updated"}, format="json"
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["description"], "Updated")

    def test_archive_restore_and_soft_delete_restore(self):
        created = self.create_project()
        project_id = created.data["project"]["id"]
        kwargs = {"workspace_id": self.workspace.pk, "project_id": project_id}
        self.assertEqual(
            self.client.post(
                reverse("projects:project-archive", kwargs=kwargs)
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                reverse("projects:project-restore", kwargs=kwargs)
            ).status_code,
            200,
        )
        detail = reverse("projects:project-detail", kwargs=kwargs)
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertEqual(
            self.client.post(
                reverse("projects:project-restore-deleted", kwargs=kwargs)
            ).status_code,
            200,
        )

    def test_environment_and_key_rotation_endpoints(self):
        created = self.create_project()
        project_id = created.data["project"]["id"]
        project = Project.objects.get(pk=project_id)
        environment = project.environments.get(name=Environment.Name.DEVELOPMENT)
        prefix = f"workspaces/{self.workspace.pk}/projects/{project.pk}/environments/{environment.pk}/"
        list_url = reverse(
            "projects:environment-list",
            kwargs={"workspace_id": self.workspace.pk, "project_id": project.pk},
        )
        self.assertEqual(self.client.get(list_url).status_code, 200)
        self.assertEqual(
            self.client.post(list_url, {"name": "CUSTOM"}, format="json").status_code,
            405,
        )
        key_url = "/api/v1/" + prefix + "api-keys/"
        self.assertEqual(self.client.post(key_url).status_code, 409)
        rotate_url = key_url + "rotate/"
        rotated = self.client.post(rotate_url)
        self.assertEqual(rotated.status_code, 200)
        self.assertIn("key", rotated.data)
        self.assertNotIn("key_hash", rotated.data)
        revoke_url = key_url + "revoke/"
        revoked = self.client.post(revoke_url)
        self.assertEqual(revoked.status_code, 200)
        self.assertNotIn("key_hash", revoked.data)
        self.assertEqual(self.client.post(revoke_url).status_code, 204)
        self.assertEqual(self.client.post(key_url).status_code, 201)

    def test_authentication_and_cross_workspace_access(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(self.collection).status_code, (401, 403))
        self.client.force_authenticate(self.owner)
        other = create_workspace(owner=self.owner, name="Other", slug="api-other")
        project, _ = __import__(
            "apps.projects.services", fromlist=["create_project"]
        ).create_project(
            workspace=other, actor=self.owner, name="Private", platform="Node"
        )
        detail = reverse(
            "projects:project-detail",
            kwargs={"workspace_id": self.workspace.pk, "project_id": project.pk},
        )
        self.assertEqual(self.client.get(detail).status_code, 404)
