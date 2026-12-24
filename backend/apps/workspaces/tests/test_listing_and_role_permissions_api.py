"""Regression tests for the role-permissions endpoint (BUG-1), the archived
workspace listing and workspace search."""

import uuid

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.workspaces.models import Membership, Role
from apps.workspaces.models.role import SYSTEM_ROLE_PERMISSIONS
from apps.workspaces.services import role_service
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import archive_workspace, create_workspace

PASSWORD = "Strong-pass-123"


def make_user(email):
    return User.objects.create_user(email=email, password=PASSWORD)


def add_member(workspace, user, role):
    return Membership.objects.create(
        workspace=workspace, user=user, role=role, joined_at=timezone.now()
    )


class RolePermissionsEndpointTests(APITestCase):
    def setUp(self):
        self.roles = ensure_system_roles()
        self.owner = make_user("bug1-owner@example.com")
        self.workspace = create_workspace(owner=self.owner, name="Bug One", slug="bug-one")
        self.other_owner = make_user("bug1-other@example.com")
        self.other_workspace = create_workspace(
            owner=self.other_owner, name="Bug One Other", slug="bug-one-other"
        )
        self.custom = role_service.create_custom_role(
            workspace=self.workspace, actor=self.owner, name="Support", description=""
        )
        role_service.assign_permissions(
            workspace=self.workspace, actor=self.owner, role_id=self.custom.pk,
            codenames=["issue.read", "workspace.read"],
        )
        self.foreign_custom = role_service.create_custom_role(
            workspace=self.other_workspace, actor=self.other_owner, name="Foreign", description=""
        )

    def url(self, role_id, workspace=None):
        workspace = workspace or self.workspace
        return f"/api/v1/workspaces/{workspace.pk}/roles/{role_id}/permissions/"

    def test_owner_reads_custom_role_permissions(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url(self.custom.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            [row["codename"] for row in response.data], ["issue.read", "workspace.read"]
        )

    def test_built_in_role_permissions_are_returned_sorted(self):
        self.client.force_authenticate(self.owner)
        for codename in ("admin", "member", "viewer"):
            with self.subTest(role=codename):
                response = self.client.get(self.url(self.roles[codename].pk))
                self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
                self.assertEqual(
                    [row["codename"] for row in response.data],
                    sorted(SYSTEM_ROLE_PERMISSIONS[codename]),
                )

    def test_viewer_with_role_read_can_read_permissions(self):
        viewer = make_user("bug1-viewer@example.com")
        add_member(self.workspace, viewer, self.roles[Role.BuiltIn.VIEWER])
        self.client.force_authenticate(viewer)
        self.assertEqual(self.client.get(self.url(self.custom.pk)).status_code, status.HTTP_200_OK)

    def test_member_without_role_read_is_forbidden(self):
        member = make_user("bug1-member@example.com")
        add_member(self.workspace, member, self.roles[Role.BuiltIn.MEMBER])
        self.client.force_authenticate(member)
        response = self.client.get(self.url(self.custom.pk))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_unknown_role_id_is_404(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url(uuid.uuid4()))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_role_of_another_workspace_is_404(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url(self.foreign_custom.pk))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_non_member_cannot_read_another_workspace_roles(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url(self.foreign_custom.pk, self.other_workspace))
        self.assertIn(response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))

    def test_unauthenticated_request_is_401(self):
        response = self.client.get(self.url(self.custom.pk))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_malformed_role_id_does_not_route(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url("not-a-uuid"))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ArchivedWorkspaceListTests(APITestCase):
    url = "/api/v1/workspaces/archived/"
    active_url = "/api/v1/workspaces/"

    def setUp(self):
        self.roles = ensure_system_roles()
        self.owner = make_user("archive-owner@example.com")
        self.active = create_workspace(owner=self.owner, name="Active One", slug="active-one")
        self.archived = create_workspace(owner=self.owner, name="Archived One", slug="archived-one")
        archive_workspace(workspace=self.archived, actor=self.owner)

    def ids(self, response):
        return [row["id"] for row in response.data["results"]]

    def test_owner_lists_archived_but_not_active(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.ids(response), [str(self.archived.pk)])
        self.assertEqual(response.data["results"][0]["status"], "archived")
        active = self.client.get(self.active_url)
        self.assertEqual(self.ids(active), [str(self.active.pk)])

    def test_restore_moves_workspace_back_to_active_list(self):
        self.client.force_authenticate(self.owner)
        restored = self.client.post(f"/api/v1/workspaces/{self.archived.pk}/restore/")
        self.assertEqual(restored.status_code, status.HTTP_200_OK, restored.data)
        self.assertEqual(self.ids(self.client.get(self.url)), [])
        self.assertCountEqual(
            self.ids(self.client.get(self.active_url)),
            [str(self.active.pk), str(self.archived.pk)],
        )

    def test_admin_with_workspace_update_sees_it_member_and_viewer_do_not(self):
        admin = make_user("archive-admin@example.com")
        member = make_user("archive-member@example.com")
        viewer = make_user("archive-viewer@example.com")
        add_member(self.archived, admin, self.roles[Role.BuiltIn.ADMIN])
        add_member(self.archived, member, self.roles[Role.BuiltIn.MEMBER])
        add_member(self.archived, viewer, self.roles[Role.BuiltIn.VIEWER])
        self.client.force_authenticate(admin)
        self.assertEqual(self.ids(self.client.get(self.url)), [str(self.archived.pk)])
        for user in (member, viewer):
            with self.subTest(user=user.email):
                self.client.force_authenticate(user)
                self.assertEqual(self.ids(self.client.get(self.url)), [])
                # And they cannot restore it either: the listing matches restore.
                response = self.client.post(f"/api/v1/workspaces/{self.archived.pk}/restore/")
                self.assertIn(response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))

    def test_removed_member_and_stranger_see_nothing(self):
        stranger = make_user("archive-stranger@example.com")
        removed = make_user("archive-removed@example.com")
        membership = add_member(self.archived, removed, self.roles[Role.BuiltIn.ADMIN])
        membership.status = Membership.Status.REMOVED
        membership.save(update_fields=("status",))
        other = create_workspace(owner=stranger, name="Stranger Archive", slug="stranger-archive")
        archive_workspace(workspace=other, actor=stranger)
        for user, expected in ((stranger, [str(other.pk)]), (removed, [])):
            with self.subTest(user=user.email):
                self.client.force_authenticate(user)
                self.assertEqual(self.ids(self.client.get(self.url)), expected)

    def test_soft_deleted_workspace_is_not_listed(self):
        self.archived.deleted_at = timezone.now()
        self.archived.save(update_fields=("deleted_at",))
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.ids(self.client.get(self.url)), [])

    def test_pagination_and_search(self):
        for index in range(5):
            workspace = create_workspace(
                owner=self.owner, name=f"Old Team {index}", slug=f"old-team-{index}"
            )
            archive_workspace(workspace=workspace, actor=self.owner)
        self.client.force_authenticate(self.owner)
        first = self.client.get(self.url, {"page_size": 4})
        self.assertEqual(first.data["count"], 6)
        self.assertEqual(len(first.data["results"]), 4)
        self.assertIsNotNone(first.data["next"])
        second = self.client.get(self.url, {"page_size": 4, "page": 2})
        self.assertEqual(len(second.data["results"]), 2)
        self.assertIsNone(second.data["next"])
        self.assertFalse(set(self.ids(first)) & set(self.ids(second)))
        searched = self.client.get(self.url, {"search": "OLD TEAM", "page_size": 2})
        self.assertEqual(searched.data["count"], 5)
        self.assertEqual(len(searched.data["results"]), 2)

    def test_unauthenticated_request_is_401(self):
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_search_longer_than_limit_is_400(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url, {"search": "x" * 151})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class WorkspaceSearchTests(APITestCase):
    url = "/api/v1/workspaces/"

    def setUp(self):
        self.owner = make_user("search-ws-owner@example.com")
        create_workspace(owner=self.owner, name="Payments Core", slug="payments-core")
        create_workspace(owner=self.owner, name="Marketing", slug="growth-site")
        stranger = make_user("search-ws-stranger@example.com")
        create_workspace(owner=stranger, name="Payments Rival", slug="payments-rival")
        self.client.force_authenticate(self.owner)

    def names(self, params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [row["name"] for row in response.data["results"]]

    def test_search_matches_name_or_slug_case_insensitively_within_membership(self):
        self.assertEqual(self.names({"search": "payments"}), ["Payments Core"])
        self.assertEqual(self.names({"search": "GROWTH"}), ["Marketing"])
        self.assertEqual(self.names({"search": "nothing-like-this"}), [])

    def test_blank_search_lists_everything(self):
        self.assertEqual(self.names({"search": "  "}), ["Marketing", "Payments Core"])
