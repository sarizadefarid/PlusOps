"""Issue list API: assignee filtering (BUG-2) and the workspace-wide list."""

import uuid
from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.issues.models import Issue
from apps.projects.models import Environment
from apps.projects.services import archive_project, create_project, soft_delete_project
from apps.workspaces.models import Membership, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import create_workspace

PASSWORD = "Strong-pass-123"


def make_user(email):
    return User.objects.create_user(email=email, password=PASSWORD)


def add_member(workspace, user, role):
    return Membership.objects.create(
        workspace=workspace, user=user, role=role, joined_at=timezone.now()
    )


class IssueFixtureMixin:
    def setUp(self):
        self.roles = ensure_system_roles()
        self.owner = make_user("issues-api-owner@example.com")
        self.assignee = make_user("issues-api-assignee@example.com")
        self.idle = make_user("issues-api-idle@example.com")
        self.outsider = make_user("issues-api-outsider@example.com")
        self.workspace = create_workspace(owner=self.owner, name="Issues API", slug="issues-api")
        add_member(self.workspace, self.assignee, self.roles[Role.BuiltIn.MEMBER])
        add_member(self.workspace, self.idle, self.roles[Role.BuiltIn.MEMBER])
        self.web, _ = create_project(
            workspace=self.workspace, actor=self.owner, name="Web", platform="React"
        )
        self.api, _ = create_project(
            workspace=self.workspace, actor=self.owner, name="API", platform="Django"
        )
        self.other_workspace = create_workspace(
            owner=self.outsider, name="Outside", slug="issues-api-outside"
        )
        self.foreign, _ = create_project(
            workspace=self.other_workspace, actor=self.outsider, name="Foreign", platform="Go"
        )
        self.now = timezone.now()
        self.web_assigned = self.make_issue(
            self.web, "web-assigned", assigned_to=self.assignee, priority=Issue.Priority.HIGH
        )
        self.web_open = self.make_issue(self.web, "web-open")
        self.api_resolved = self.make_issue(
            self.api, "api-resolved", assigned_to=self.assignee,
            status=Issue.Status.RESOLVED, days_ago=10,
        )
        self.foreign_issue = self.make_issue(self.foreign, "foreign", assigned_to=self.outsider)

    def make_issue(self, project, title, *, days_ago=0, **fields):
        environment = project.environments.get(name=Environment.Name.PRODUCTION)
        seen = self.now - timedelta(days=days_ago)
        return Issue.objects.create(
            project=project, environment=environment, fingerprint=uuid.uuid4().hex,
            title=title, first_seen=seen, last_seen=seen, **fields,
        )

    def titles(self, url, params=None, user=None):
        self.client.force_authenticate(user or self.owner)
        response = self.client.get(url, params or {})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return sorted(row["title"] for row in response.data["results"])


class ProjectIssueAssigneeFilterTests(IssueFixtureMixin, APITestCase):
    def url(self, project=None):
        project = project or self.web
        return f"/api/v1/workspaces/{self.workspace.pk}/projects/{project.pk}/issues/"

    def test_integer_user_id_filters_assigned_issues(self):
        self.assertEqual(
            self.titles(self.url(), {"assigned_to_id": self.assignee.pk}), ["web-assigned"]
        )

    def test_member_without_assigned_issues_returns_empty(self):
        self.assertEqual(self.titles(self.url(), {"assigned_to_id": self.idle.pk}), [])

    def test_user_outside_workspace_returns_empty(self):
        self.assertEqual(self.titles(self.url(), {"assigned_to_id": self.outsider.pk}), [])

    def test_unknown_user_id_returns_empty(self):
        self.assertEqual(self.titles(self.url(), {"assigned_to_id": 987654321}), [])

    def test_invalid_user_ids_are_400(self):
        self.client.force_authenticate(self.owner)
        for value in ("abc", str(uuid.uuid4()), "0", "-3", "1.5"):
            with self.subTest(value=value):
                response = self.client.get(self.url(), {"assigned_to_id": value})
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("assigned_to_id", response.data)

    def test_unassigned_filter(self):
        self.assertEqual(self.titles(self.url(), {"unassigned": "true"}), ["web-open"])
        self.assertEqual(
            self.titles(self.url(), {"unassigned": "false"}), ["web-assigned", "web-open"]
        )

    def test_unassigned_cannot_be_combined_with_assignee(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(
            self.url(), {"unassigned": "true", "assigned_to_id": self.assignee.pk}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_existing_filters_still_work_and_combine(self):
        self.assertEqual(self.titles(self.url(), {"priority": "high"}), ["web-assigned"])
        self.assertEqual(self.titles(self.url(), {"search": "OPEN"}), ["web-open"])
        self.assertEqual(
            self.titles(self.url(self.api), {"status": "resolved", "assigned_to_id": self.assignee.pk}),
            ["api-resolved"],
        )
        self.assertEqual(
            self.titles(self.url(), {"status": "resolved", "assigned_to_id": self.assignee.pk}), []
        )

    def test_assignment_accepts_integer_user_id(self):
        self.client.force_authenticate(self.owner)
        url = f"{self.url()}{self.web_open.pk}/assignment/"
        response = self.client.patch(url, {"assigned_to": self.idle.pk}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["assigned_to"], self.idle.pk)
        outsider = self.client.patch(url, {"assigned_to": self.outsider.pk}, format="json")
        self.assertEqual(outsider.status_code, status.HTTP_400_BAD_REQUEST)
        cleared = self.client.patch(url, {"assigned_to": None}, format="json")
        self.assertEqual(cleared.status_code, status.HTTP_200_OK)
        self.assertIsNone(cleared.data["assigned_to"])
        bad = self.client.patch(url, {"assigned_to": "not-a-number"}, format="json")
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)


class WorkspaceIssueListTests(IssueFixtureMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.url = f"/api/v1/workspaces/{self.workspace.pk}/issues/"

    def test_lists_issues_of_all_workspace_projects_only(self):
        self.assertEqual(
            self.titles(self.url), ["api-resolved", "web-assigned", "web-open"]
        )

    def test_project_filter(self):
        self.assertEqual(
            self.titles(self.url, {"project_id": self.api.pk}), ["api-resolved"]
        )

    def test_foreign_or_unknown_project_filter_is_404(self):
        self.client.force_authenticate(self.owner)
        for project_id in (self.foreign.pk, uuid.uuid4()):
            with self.subTest(project_id=project_id):
                response = self.client.get(self.url, {"project_id": project_id})
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_invalid_project_id_is_400(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url, {"project_id": "nope"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_status_priority_assignee_and_unassigned_filters(self):
        self.assertEqual(self.titles(self.url, {"status": "resolved"}), ["api-resolved"])
        self.assertEqual(self.titles(self.url, {"priority": "high"}), ["web-assigned"])
        self.assertEqual(
            self.titles(self.url, {"assigned_to_id": self.assignee.pk}),
            ["api-resolved", "web-assigned"],
        )
        self.assertEqual(
            self.titles(self.url, {"assigned_to_id": self.outsider.pk}), []
        )
        self.assertEqual(self.titles(self.url, {"unassigned": "true"}), ["web-open"])
        self.assertEqual(
            self.titles(
                self.url,
                {"project_id": self.web.pk, "assigned_to_id": self.assignee.pk, "status": "unresolved"},
            ),
            ["web-assigned"],
        )

    def test_date_filters(self):
        since = (self.now - timedelta(days=1)).isoformat()
        self.assertEqual(
            self.titles(self.url, {"first_seen": since}), ["web-assigned", "web-open"]
        )
        until = (self.now - timedelta(days=5)).isoformat()
        self.assertEqual(self.titles(self.url, {"last_seen": until}), ["api-resolved"])
        self.client.force_authenticate(self.owner)
        reversed_range = self.client.get(self.url, {"first_seen": since, "last_seen": until})
        self.assertEqual(reversed_range.status_code, status.HTTP_400_BAD_REQUEST)

    def test_archived_and_deleted_projects_are_excluded(self):
        archive_project(project=self.api, actor=self.owner)
        self.assertEqual(self.titles(self.url), ["web-assigned", "web-open"])
        soft_delete_project(project=self.web, actor=self.owner)
        self.assertEqual(self.titles(self.url), [])

    def test_pagination(self):
        for index in range(5):
            self.make_issue(self.web, f"bulk-{index}")
        self.client.force_authenticate(self.owner)
        first = self.client.get(self.url, {"page_size": 5})
        self.assertEqual(first.data["count"], 8)
        self.assertEqual(len(first.data["results"]), 5)
        second = self.client.get(self.url, {"page_size": 5, "page": 2})
        self.assertEqual(len(second.data["results"]), 3)
        ids = [row["id"] for row in first.data["results"] + second.data["results"]]
        self.assertEqual(len(set(ids)), 8)

    def test_viewer_can_read(self):
        viewer = make_user("issues-api-viewer@example.com")
        add_member(self.workspace, viewer, self.roles[Role.BuiltIn.VIEWER])
        self.assertEqual(len(self.titles(self.url, user=viewer)), 3)

    def test_custom_role_without_issue_read_is_403(self):
        role = Role.objects.create(
            workspace=self.workspace, name="No Issues", codename="no-issues"
        )
        user = make_user("issues-api-noread@example.com")
        add_member(self.workspace, user, role)
        self.client.force_authenticate(user)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_stranger_is_denied(self):
        self.client.force_authenticate(self.outsider)
        response = self.client.get(self.url)
        self.assertIn(response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))

    def test_unauthenticated_is_401(self):
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)
