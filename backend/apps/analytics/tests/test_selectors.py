from datetime import UTC, datetime, timedelta

from django.test import TestCase

from apps.accounts.models import User
from apps.analytics.selectors import overview, timeseries
from apps.events.models import Event
from apps.issues.models import Issue
from apps.projects.models import Environment
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


class AnalyticsSelectorTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(email="analytics@example.com", password="Strong-pass-123")
        self.workspace = create_workspace(owner=user, name="Analytics", slug="analytics-test")
        self.project, _ = create_project(workspace=self.workspace, actor=user, name="App", platform="Django")
        self.environment = self.project.environments.get(name=Environment.Name.DEVELOPMENT)

    def test_overview_counts_error_warning_and_issue_status(self):
        for level in ("error", "fatal", "warning", "info"):
            Event.objects.create(project=self.project, environment=self.environment, event_type="test", category="technical", level=level, occurred_at="2026-01-01T12:00:00Z")
        for status, priority in (("unresolved", "critical"), ("resolved", "normal"), ("ignored", "high")):
            Issue.objects.create(project=self.project, environment=self.environment, fingerprint=status, title=status, status=status, priority=priority, first_seen="2026-01-01T12:00:00Z", last_seen="2026-01-01T12:00:00Z")
        result = overview(workspace=self.workspace)
        self.assertEqual(result["events"]["total"], 4)
        self.assertEqual(result["events"]["errors"], 2)
        self.assertEqual(result["events"]["warnings"], 1)
        self.assertEqual(result["events"]["error_rate"], 50.0)
        self.assertEqual(result["issues"]["unresolved"], 1)
        self.assertEqual(result["issues"]["critical"], 1)

    def test_empty_scope_returns_zero_error_rate(self):
        self.assertEqual(overview(workspace=self.workspace)["events"]["error_rate"], 0.0)

    def test_timeseries_buckets_events_by_hour_and_day(self):
        for level, occurred_at in (
            ("error", "2026-01-01T12:10:00Z"),
            ("info", "2026-01-01T12:50:00Z"),
            ("warning", "2026-01-01T14:00:00Z"),
        ):
            Event.objects.create(project=self.project, environment=self.environment, event_type="test", category="technical", level=level, occurred_at=occurred_at)
        start = datetime(2026, 1, 1, 12, tzinfo=UTC)

        hourly = timeseries(workspace=self.workspace, interval="hour", start=start, end=start + timedelta(hours=3))
        self.assertEqual([row["events"] for row in hourly], [2, 0, 1])
        self.assertEqual(hourly[0]["errors"], 1)
        self.assertEqual(hourly[0]["error_rate"], 50.0)
        self.assertEqual(hourly[2]["warnings"], 1)

        daily = timeseries(workspace=self.workspace, interval="day", start=start, end=start + timedelta(days=1))
        # 12:00 on Jan 1 to 12:00 on Jan 2 touches two calendar days.
        self.assertEqual([row["events"] for row in daily], [3, 0])
        self.assertEqual(daily[0]["bucket"], datetime(2026, 1, 1, tzinfo=UTC))
