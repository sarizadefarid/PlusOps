"""Regression tests for the 2026-12-25 backend audit findings owned by the
workspaces, projects and issues apps: SEC-04, SEC-08, SEC-09, SEC-10, BUG-04
and BUG-08."""

import threading
import uuid

from django.core.cache import cache
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.settings import api_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.issues.models import Issue
from apps.projects import services as project_services
from apps.projects.models import APIKey, Environment
from apps.workspaces.models import AuditLog, Membership, Permission, Role
from apps.workspaces.services.common import ensure_system_roles
from apps.workspaces.services.workspace_service import (
    archive_workspace,
    create_workspace,
    restore_workspace,
)

PASSWORD = "Strong-pass-123"


def make_user(email):
    return User.objects.create_user(email=email, password=PASSWORD)


def add_member(workspace, user, role):
    return Membership.objects.create(
        workspace=workspace, user=user, role=role, joined_at=timezone.now()
    )


class ProjectAuditLogTests(TestCase):
    """SEC-04: project and API key operations are audited, without secrets."""

    def setUp(self):
        self.owner = make_user("audit-owner@example.com")
        self.workspace = create_workspace(
            owner=self.owner, name="Audit", slug="audit-findings"
        )

    def actions(self):
        return list(
            AuditLog.objects.filter(workspace=self.workspace)
            .order_by("created_at")
            .values_list("action", flat=True)
        )

    def test_project_lifecycle_and_key_operations_are_audited(self):
        project, keys = project_services.create_project(
            workspace=self.workspace, actor=self.owner, name="App", platform="Django"
        )
        environment = project.environments.get(name=Environment.Name.PRODUCTION)
        project_services.update_project(project=project, actor=self.owner, name="App 2")
        _, rotated_secret = project_services.rotate_api_key(
            environment=environment, actor=self.owner
        )
        project_services.revoke_api_key(environment=environment, actor=self.owner)
        _, created_secret = project_services.create_api_key(
            environment=environment, actor=self.owner
        )
        project_services.archive_project(project=project, actor=self.owner)
        project_services.restore_project(project=project, actor=self.owner)
        project_services.soft_delete_project(project=project, actor=self.owner)
        project_services.restore_deleted_project(project=project, actor=self.owner)

        self.assertEqual(
            [a for a in self.actions() if a.startswith(("project.", "api_key."))],
            [
                "project.created",
                "project.updated",
                "api_key.rotated",
                "api_key.revoked",
                "api_key.created",
                "project.archived",
                "project.restored",
                "project.deleted",
                "project.undeleted",
            ],
        )
        rotated = AuditLog.objects.get(workspace=self.workspace, action="api_key.rotated")
        self.assertEqual(rotated.target_type, "projects.apikey")
        self.assertEqual(rotated.metadata["environment"], Environment.Name.PRODUCTION)
        self.assertIn("previous_key_id", rotated.metadata)
        self.assertEqual(rotated.actor, self.owner)
        archived = AuditLog.objects.get(workspace=self.workspace, action="project.archived")
        self.assertEqual(archived.metadata["api_keys_revoked"], 3)

        # No secret or its hash is ever stored in audit metadata.
        dumped = str(list(AuditLog.objects.values_list("metadata", flat=True)))
        hashes = APIKey.objects.values_list("key_hash", flat=True)
        for secret in [*keys.values(), rotated_secret, created_secret, *hashes]:
            self.assertNotIn(secret, dumped)


class InvitationThrottleTests(APITestCase):
    """SEC-08: one user cannot send unlimited invitation emails."""

    def setUp(self):
        cache.clear()
        self.roles = ensure_system_roles()
        self.owner = make_user("throttle-owner@example.com")
        self.workspace = create_workspace(
            owner=self.owner, name="Throttle", slug="invite-throttle"
        )
        self.url = f"/api/v1/workspaces/{self.workspace.pk}/invitations/"

    def tearDown(self):
        cache.clear()

    def invite(self, n):
        return self.client.post(
            self.url,
            {
                "email": f"invitee-{n}@example.com",
                "role_id": str(self.roles[Role.BuiltIn.MEMBER].pk),
            },
            format="json",
        )

    def test_invitation_sending_is_rate_limited_per_user(self):
        rates = {**api_settings.DEFAULT_THROTTLE_RATES, "invitation": "2/hour"}
        with override_settings(
            REST_FRAMEWORK={
                **api_settings.user_settings,
                "DEFAULT_THROTTLE_RATES": rates,
            }
        ):
            self.client.force_authenticate(self.owner)
            self.assertEqual(self.invite(1).status_code, status.HTTP_201_CREATED)
            self.assertEqual(self.invite(2).status_code, status.HTTP_201_CREATED)
            self.assertEqual(
                self.invite(3).status_code, status.HTTP_429_TOO_MANY_REQUESTS
            )
            # Resend shares the same budget.
            invitation_id = self.client.get(self.url).data["results"][0]["id"]
            resend = self.client.post(f"{self.url}{invitation_id}/resend/")
            self.assertEqual(resend.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            # Listing is never throttled.
            self.assertEqual(self.client.get(self.url).status_code, status.HTTP_200_OK)


class WorkspaceArchiveReversalTests(APITestCase):
    """SEC-09: an admin cannot undo the owner's archive."""

    def setUp(self):
        self.roles = ensure_system_roles()
        self.owner = make_user("reversal-owner@example.com")
        self.admin = make_user("reversal-admin@example.com")
        self.workspace = create_workspace(
            owner=self.owner, name="Reversal", slug="archive-reversal"
        )
        add_member(self.workspace, self.admin, self.roles[Role.BuiltIn.ADMIN])
        archive_workspace(workspace=self.workspace, actor=self.owner)
        self.url = f"/api/v1/workspaces/{self.workspace.pk}/restore/"

    def test_admin_cannot_restore_owner_archive(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(self.url)
        self.assertIn(
            response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND)
        )
        with self.assertRaises(PermissionDenied):
            restore_workspace(workspace=self.workspace, actor=self.admin)
        self.workspace.refresh_from_db()
        self.assertEqual(self.workspace.status, "archived")

    def test_owner_can_restore(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(self.url).status_code, status.HTTP_200_OK)


class LeaveWithoutMemberReadTests(APITestCase):
    """BUG-04: leaving the workspace does not require member.read."""

    def test_custom_role_without_member_read_can_leave(self):
        ensure_system_roles()
        owner = make_user("leave-owner@example.com")
        user = make_user("leave-user@example.com")
        workspace = create_workspace(owner=owner, name="Leave", slug="leave-findings")
        role = Role.objects.create(workspace=workspace, name="Bare", codename="bare")
        role.permissions.set(Permission.objects.filter(codename="workspace.read"))
        add_member(workspace, user, role)
        self.client.force_authenticate(user)
        response = self.client.post(f"/api/v1/workspaces/{workspace.pk}/members/leave/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(
            Membership.objects.filter(
                workspace=workspace, user=user, status=Membership.Status.ACTIVE
            ).exists()
        )


class IssuePriorityOrderingTests(APITestCase):
    """BUG-08: priority ordering follows severity, not the alphabet."""

    def test_priority_ordering_is_by_severity(self):
        owner = make_user("priority-owner@example.com")
        workspace = create_workspace(owner=owner, name="Priority", slug="priority-order")
        project, _ = project_services.create_project(
            workspace=workspace, actor=owner, name="App", platform="Django"
        )
        environment = project.environments.get(name=Environment.Name.PRODUCTION)
        now = timezone.now()
        for priority in ("normal", "critical", "low", "high"):
            Issue.objects.create(
                project=project, environment=environment, fingerprint=uuid.uuid4().hex,
                title=priority, priority=priority, first_seen=now, last_seen=now,
            )
        self.client.force_authenticate(owner)
        url = f"/api/v1/workspaces/{workspace.pk}/projects/{project.pk}/issues/"
        for ordering, expected in (
            ("-priority", ["critical", "high", "normal", "low"]),
            ("priority", ["low", "normal", "high", "critical"]),
        ):
            with self.subTest(ordering=ordering):
                response = self.client.get(url, {"ordering": ordering})
                self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
                self.assertEqual(
                    [row["title"] for row in response.data["results"]], expected
                )


class ConcurrentKeyRotationTests(TransactionTestCase):
    """SEC-10: concurrent rotations leave exactly one active key."""

    def test_parallel_rotations_leave_one_active_key(self):
        owner = make_user("rotation-owner@example.com")
        workspace = create_workspace(owner=owner, name="Rotation", slug="key-rotation")
        project, _ = project_services.create_project(
            workspace=workspace, actor=owner, name="App", platform="Django"
        )
        environment = project.environments.get(name=Environment.Name.PRODUCTION)
        barrier = threading.Barrier(4)
        errors = []

        def rotate():
            try:
                barrier.wait()
                project_services.rotate_api_key(environment=environment, actor=owner)
            except Exception as exc:  # noqa: BLE001 - surfaced by the assertion
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=rotate) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(errors, [])
        self.assertEqual(
            APIKey.objects.filter(environment=environment, revoked_at__isnull=True).count(),
            1,
        )
        self.assertEqual(APIKey.objects.filter(environment=environment).count(), 5)


class WorkspaceTimezoneValidationTests(TestCase):
    """BUG-10: workspace time zones must be real IANA names."""

    def test_invalid_timezones_are_rejected(self):
        from rest_framework.exceptions import ValidationError as DRFValidationError

        from apps.workspaces.api.serializers.workspace_serializers import (
            WorkspaceCreateSerializer,
            validate_timezone_name,
        )

        self.assertEqual(validate_timezone_name("Asia/Baku"), "Asia/Baku")
        for bad in ("Mars/Olympus", "../../etc/passwd", "", "UTC+4"):
            with self.assertRaises(DRFValidationError):
                validate_timezone_name(bad)
        serializer = WorkspaceCreateSerializer(data={"name": "W", "slug": "w", "timezone": "Nope/Zone"})
        self.assertFalse(serializer.is_valid())
        self.assertIn("timezone", serializer.errors)
