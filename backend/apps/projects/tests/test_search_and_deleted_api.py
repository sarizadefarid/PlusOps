"""Server-side project search and the soft-deleted project listing."""

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.events.models import Event
from apps.issues.models import Issue
from apps.projects.models import Environment, Project
from apps.projects.services import archive_project, create_project, soft_delete_project
from apps.workspaces.models import Membership, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import create_workspace, suspend_workspace

PASSWORD = "Strong-pass-123"


def make_user(email):
    return User.objects.create_user(email=email, password=PASSWORD)


def add_member(workspace, user, role):
    return Membership.objects.create(
        workspace=workspace, user=user, role=role, joined_at=timezone.now()
    )


class ProjectSearchTests(APITestCase):
    def setUp(self):
        self.owner = make_user("project-search@example.com")
        self.workspace = create_workspace(owner=self.owner, name="Search", slug="project-search")
        for name, platform in (
            ("Checkout API", "Django"),
            ("checkout-web", "React"),
            ("Billing", "Go"),
            ("Mobile", "react-native"),
        ):
            create_project(workspace=self.workspace, actor=self.owner, name=name, platform=platform)
        archived, _ = create_project(
            workspace=self.workspace, actor=self.owner, name="Checkout Legacy", platform="PHP"
        )
        archive_project(project=archived, actor=self.owner)
        other_owner = make_user("project-search-other@example.com")
        other = create_workspace(owner=other_owner, name="Other", slug="project-search-other")
        create_project(workspace=other, actor=other_owner, name="Checkout Foreign", platform="Django")
        self.url = f"/api/v1/workspaces/{self.workspace.pk}/projects/"
        self.client.force_authenticate(self.owner)

    def names(self, params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [row["name"] for row in response.data["results"]]

    def test_exact_match(self):
        self.assertEqual(self.names({"search": "Billing"}), ["Billing"])

    def test_partial_and_case_insensitive_match(self):
        self.assertCountEqual(self.names({"search": "CHECKOUT"}), ["Checkout API", "checkout-web"])
        self.assertCountEqual(self.names({"search": "eckou"}), ["Checkout API", "checkout-web"])

    def test_platform_is_searchable(self):
        self.assertCountEqual(self.names({"search": "react"}), ["checkout-web", "Mobile"])

    def test_no_results(self):
        self.assertEqual(self.names({"search": "does-not-exist"}), [])

    def test_search_respects_include_archived(self):
        self.assertCountEqual(
            self.names({"search": "checkout", "include_archived": "true"}),
            ["Checkout API", "Checkout Legacy", "checkout-web"],
        )

    def test_search_is_scoped_to_workspace(self):
        self.assertNotIn("Checkout Foreign", self.names({"search": "foreign"}))

    def test_empty_search_returns_all_active(self):
        self.assertEqual(len(self.names({"search": ""})), 4)
        self.assertEqual(len(self.names({"search": "   "})), 4)

    def test_overlong_search_is_400(self):
        response = self.client.get(self.url, {"search": "x" * 151})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("search", response.data)

    def test_pagination_combined_with_search(self):
        first = self.client.get(self.url, {"search": "e", "page_size": 2})
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        # "Checkout API", "checkout-web", "Mobile" contain "e"; Billing does not.
        self.assertEqual(first.data["count"], 3)
        self.assertEqual(len(first.data["results"]), 2)
        self.assertIn("search=e", first.data["next"])
        second = self.client.get(self.url, {"search": "e", "page_size": 2, "page": 2})
        self.assertEqual(len(second.data["results"]), 1)
        self.assertIsNone(second.data["next"])
        self.assertCountEqual(
            [row["name"] for row in first.data["results"] + second.data["results"]],
            ["Checkout API", "checkout-web", "Mobile"],
        )

    def test_stranger_cannot_search_workspace(self):
        stranger = make_user("project-search-stranger@example.com")
        self.client.force_authenticate(stranger)
        response = self.client.get(self.url, {"search": "checkout"})
        self.assertIn(response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))


class DeletedProjectListTests(APITestCase):
    def setUp(self):
        self.roles = ensure_system_roles()
        self.owner = make_user("deleted-projects@example.com")
        self.workspace = create_workspace(owner=self.owner, name="Deleted", slug="deleted-projects")
        self.kept, _ = create_project(
            workspace=self.workspace, actor=self.owner, name="Kept", platform="Django"
        )
        self.gone, _ = create_project(
            workspace=self.workspace, actor=self.owner, name="Gone", platform="Django"
        )
        environment = self.gone.environments.get(name=Environment.Name.PRODUCTION)
        now = timezone.now()
        self.issue = Issue.objects.create(
            project=self.gone, environment=environment, fingerprint="f" * 64,
            title="Boom", first_seen=now, last_seen=now,
        )
        self.event = Event.objects.create(
            project=self.gone, environment=environment, event_type="exception",
            category="technical", level="error", occurred_at=now, issue=self.issue,
        )
        soft_delete_project(project=self.gone, actor=self.owner)
        self.url = f"/api/v1/workspaces/{self.workspace.pk}/projects/deleted/"
        self.active_url = f"/api/v1/workspaces/{self.workspace.pk}/projects/"

    def ids(self, response):
        return [row["id"] for row in response.data["results"]]

    def test_lists_only_deleted_projects(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.ids(response), [str(self.gone.pk)])
        self.assertIsNotNone(response.data["results"][0]["deleted_at"])
        active = self.client.get(self.active_url, {"include_archived": "true"})
        self.assertEqual(self.ids(active), [str(self.kept.pk)])

    def test_restore_returns_project_to_active_list_with_its_data(self):
        self.client.force_authenticate(self.owner)
        restore = self.client.post(f"{self.active_url}{self.gone.pk}/restore-deleted/")
        self.assertEqual(restore.status_code, status.HTTP_200_OK, restore.data)
        self.assertEqual(self.ids(self.client.get(self.url)), [])
        self.assertCountEqual(
            self.ids(self.client.get(self.active_url)), [str(self.kept.pk), str(self.gone.pk)]
        )
        # Soft delete and restore never touch related rows.
        self.assertTrue(Issue.objects.filter(pk=self.issue.pk, project=self.gone).exists())
        self.assertTrue(Event.objects.filter(pk=self.event.pk, project=self.gone).exists())
        self.assertTrue(Project.objects.filter(pk=self.gone.pk).exists())

    def test_related_data_survives_while_deleted(self):
        self.assertTrue(Issue.objects.filter(pk=self.issue.pk).exists())
        self.assertTrue(Event.objects.filter(pk=self.event.pk).exists())

    def test_admin_allowed_member_and_viewer_forbidden(self):
        expectations = {
            Role.BuiltIn.ADMIN: status.HTTP_200_OK,
            Role.BuiltIn.MEMBER: status.HTTP_403_FORBIDDEN,
            Role.BuiltIn.VIEWER: status.HTTP_403_FORBIDDEN,
        }
        for codename, expected in expectations.items():
            with self.subTest(role=codename):
                user = make_user(f"deleted-{codename}@example.com")
                add_member(self.workspace, user, self.roles[codename])
                self.client.force_authenticate(user)
                self.assertEqual(self.client.get(self.url).status_code, expected)

    def test_workspace_isolation(self):
        other_owner = make_user("deleted-other@example.com")
        other = create_workspace(owner=other_owner, name="Other Deleted", slug="other-deleted")
        foreign, _ = create_project(workspace=other, actor=other_owner, name="Foreign", platform="Go")
        soft_delete_project(project=foreign, actor=other_owner)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.ids(self.client.get(self.url)), [str(self.gone.pk)])
        # Not a member of the other workspace.
        response = self.client.get(f"/api/v1/workspaces/{other.pk}/projects/deleted/")
        self.assertIn(response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))
        # A foreign project cannot be restored through this workspace.
        restore = self.client.post(f"{self.active_url}{foreign.pk}/restore-deleted/")
        self.assertEqual(restore.status_code, status.HTTP_404_NOT_FOUND)

    def test_pagination_and_search(self):
        for index in range(4):
            project, _ = create_project(
                workspace=self.workspace, actor=self.owner, name=f"Temp {index}", platform="Go"
            )
            soft_delete_project(project=project, actor=self.owner)
        self.client.force_authenticate(self.owner)
        first = self.client.get(self.url, {"page_size": 3})
        self.assertEqual(first.data["count"], 5)
        self.assertEqual(len(first.data["results"]), 3)
        second = self.client.get(self.url, {"page_size": 3, "page": 2})
        self.assertEqual(len(second.data["results"]), 2)
        self.assertFalse(set(self.ids(first)) & set(self.ids(second)))
        searched = self.client.get(self.url, {"search": "temp", "page_size": 3})
        self.assertEqual(searched.data["count"], 4)

    def test_listing_works_on_suspended_workspace_but_restore_does_not(self):
        suspend_workspace(workspace=self.workspace, actor=self.owner)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_200_OK)
        restore = self.client.post(f"{self.active_url}{self.gone.pk}/restore-deleted/")
        self.assertEqual(restore.status_code, status.HTTP_403_FORBIDDEN)

    def test_unauthenticated_request_is_401(self):
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)
