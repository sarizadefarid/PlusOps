"""Workspace-wide event listing API."""

import uuid
from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.events.models import Event
from apps.projects.models import Environment
from apps.projects.services import archive_project, create_project, soft_delete_project
from apps.workspaces.models import Membership, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import create_workspace

PASSWORD = "Strong-pass-123"


def make_user(email):
    return User.objects.create_user(email=email, password=PASSWORD)


class WorkspaceEventListTests(APITestCase):
    def setUp(self):
        self.roles = ensure_system_roles()
        self.owner = make_user("events-api-owner@example.com")
        self.outsider = make_user("events-api-outsider@example.com")
        self.workspace = create_workspace(owner=self.owner, name="Events API", slug="events-api")
        self.web, _ = create_project(
            workspace=self.workspace, actor=self.owner, name="Web", platform="React"
        )
        self.api, _ = create_project(
            workspace=self.workspace, actor=self.owner, name="API", platform="Django"
        )
        other = create_workspace(owner=self.outsider, name="Outside", slug="events-api-outside")
        self.foreign, _ = create_project(
            workspace=other, actor=self.outsider, name="Foreign", platform="Go"
        )
        self.make_event(self.web, "web-error", level="error")
        self.make_event(self.web, "web-info", level="info", category="custom")
        self.make_event(self.api, "api-warning", level="warning", environment="staging")
        self.make_event(self.foreign, "foreign-error", level="error")
        self.url = f"/api/v1/workspaces/{self.workspace.pk}/events/"

    def make_event(self, project, message, *, environment="production", **fields):
        defaults = {"event_type": "exception", "category": "technical"}
        defaults.update(fields)
        return Event.objects.create(
            project=project,
            environment=project.environments.get(name=environment),
            message=message,
            occurred_at=timezone.now(),
            **defaults,
        )

    def messages(self, params=None, user=None):
        self.client.force_authenticate(user or self.owner)
        response = self.client.get(self.url, params or {})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return sorted(row["message"] for row in response.data["results"])

    def test_lists_events_of_all_workspace_projects_only(self):
        self.assertEqual(self.messages(), ["api-warning", "web-error", "web-info"])

    def test_project_filter(self):
        self.assertEqual(self.messages({"project_id": self.api.pk}), ["api-warning"])

    def test_foreign_or_unknown_project_filter_is_404(self):
        self.client.force_authenticate(self.owner)
        for project_id in (self.foreign.pk, uuid.uuid4()):
            with self.subTest(project_id=project_id):
                response = self.client.get(self.url, {"project_id": project_id})
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_existing_filters_apply(self):
        self.assertEqual(self.messages({"level": "error"}), ["web-error"])
        self.assertEqual(self.messages({"category": "custom"}), ["web-info"])
        self.assertEqual(self.messages({"search": "WARN"}), ["api-warning"])
        staging = self.api.environments.get(name=Environment.Name.STAGING)
        self.assertEqual(self.messages({"environment_id": staging.pk}), ["api-warning"])
        self.assertEqual(
            self.messages({"project_id": self.web.pk, "level": "info"}), ["web-info"]
        )

    def test_date_range_filter(self):
        now = timezone.now()
        inside = {
            "from_date": (now - timedelta(hours=1)).isoformat(),
            "to_date": (now + timedelta(hours=1)).isoformat(),
        }
        self.assertEqual(len(self.messages(inside)), 3)
        past = {
            "from_date": (now - timedelta(days=3)).isoformat(),
            "to_date": (now - timedelta(days=2)).isoformat(),
        }
        self.assertEqual(self.messages(past), [])

    def test_invalid_filters_are_400(self):
        self.client.force_authenticate(self.owner)
        for params in (
            {"level": "loud"},
            {"project_id": "nope"},
            {"from_date": timezone.now().isoformat()},
        ):
            with self.subTest(params=params):
                response = self.client.get(self.url, params)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_archived_and_deleted_projects_are_excluded(self):
        archive_project(project=self.api, actor=self.owner)
        self.assertEqual(self.messages(), ["web-error", "web-info"])
        soft_delete_project(project=self.web, actor=self.owner)
        self.assertEqual(self.messages(), [])

    def test_pagination(self):
        for index in range(6):
            self.make_event(self.api, f"bulk-{index}")
        self.client.force_authenticate(self.owner)
        first = self.client.get(self.url, {"page_size": 5})
        self.assertEqual(first.data["count"], 9)
        self.assertEqual(len(first.data["results"]), 5)
        self.assertIsNotNone(first.data["next"])
        second = self.client.get(self.url, {"page_size": 5, "page": 2})
        self.assertEqual(len(second.data["results"]), 4)
        ids = [row["id"] for row in first.data["results"] + second.data["results"]]
        self.assertEqual(len(set(ids)), 9)

    def test_viewer_can_read(self):
        viewer = make_user("events-api-viewer@example.com")
        Membership.objects.create(
            workspace=self.workspace, user=viewer,
            role=self.roles[Role.BuiltIn.VIEWER], joined_at=timezone.now(),
        )
        self.assertEqual(len(self.messages(user=viewer)), 3)

    def test_custom_role_without_project_read_is_403(self):
        role = Role.objects.create(workspace=self.workspace, name="Blind", codename="blind")
        user = make_user("events-api-blind@example.com")
        Membership.objects.create(
            workspace=self.workspace, user=user, role=role, joined_at=timezone.now()
        )
        self.client.force_authenticate(user)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_stranger_is_denied(self):
        self.client.force_authenticate(self.outsider)
        response = self.client.get(self.url)
        self.assertIn(response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))

    def test_unauthenticated_is_401(self):
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_project_scoped_endpoint_is_unchanged(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(
            f"/api/v1/workspaces/{self.workspace.pk}/projects/{self.web.pk}/events/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
