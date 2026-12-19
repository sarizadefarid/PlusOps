from django.test import TestCase

from apps.accounts.models import User
from apps.events.models import Event
from apps.events.selectors import get_project_events
from apps.projects.models import Environment
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


class EventSelectorTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(
            email="selector@example.com", password="Strong-pass-123"
        )
        workspace = create_workspace(owner=user, name="Selector", slug="selector-test")
        self.project, _ = create_project(
            workspace=workspace, actor=user, name="App", platform="Django"
        )
        self.environment = self.project.environments.get(
            name=Environment.Name.DEVELOPMENT
        )
        Event.objects.create(
            project=self.project,
            environment=self.environment,
            event_type="payment_failed",
            category="custom",
            occurred_at="2026-01-01T00:00:00Z",
        )

    def test_search_preserves_project_scope(self):
        other, _ = create_project(
            workspace=self.project.workspace,
            actor=self.project.created_by,
            name="Other",
            platform="Django",
        )
        Event.objects.create(
            project=other,
            environment=other.environments.first(),
            event_type="other",
            category="custom",
            message="needle",
            occurred_at="2026-01-01T00:00:00Z",
        )
        results = get_project_events(project=self.project, filters={"search": "needle"})
        self.assertEqual(results.count(), 0)
