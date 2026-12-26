"""API-level analytics tests: these go through the serializer, which converts
timestamps to TIME_ZONE (Asia/Baku) — the path selector tests bypass (BUG-01)."""

from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.events.models import Event
from apps.projects.models import Environment
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


class TimeseriesAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="ts-api@example.com", password="Strong-pass-123")
        self.workspace = create_workspace(owner=self.user, name="TS", slug="ts-api")
        project, _ = create_project(workspace=self.workspace, actor=self.user, name="App", platform="Go")
        env = project.environments.get(name=Environment.Name.PRODUCTION)
        for occurred_at in ("2026-03-02T10:00:00Z", "2026-03-02T11:00:00Z", "2026-03-04T09:00:00Z"):
            Event.objects.create(
                project=project, environment=env, event_type="x",
                category="technical", level="error", occurred_at=occurred_at,
            )
        self.client.force_authenticate(self.user)
        self.url = f"/api/v1/workspaces/{self.workspace.pk}/analytics/timeseries/"

    def series(self, interval, start, end):
        response = self.client.get(self.url, {"interval": interval, "start": start, "end": end})
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def total(self, data):
        rows = data["series"] if isinstance(data, dict) else data
        return sum(row["events"] for row in rows)

    def test_day_buckets_are_not_empty_for_utc_input(self):
        data = self.series("day", "2026-03-01T00:00:00Z", "2026-03-08T00:00:00Z")
        self.assertEqual(self.total(data), 3)

    def test_week_and_month_buckets_count_events(self):
        self.assertEqual(self.total(self.series("week", "2026-03-01T00:00:00Z", "2026-03-15T00:00:00Z")), 3)
        self.assertEqual(self.total(self.series("month", "2026-02-01T00:00:00Z", "2026-04-01T00:00:00Z")), 3)

    def test_offset_input_is_handled(self):
        data = self.series("day", "2026-03-01T04:00:00+04:00", "2026-03-08T04:00:00+04:00")
        self.assertEqual(self.total(data), 3)
