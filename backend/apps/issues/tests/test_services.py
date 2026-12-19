from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.events.models import Event
from apps.issues.models import Issue, IssueActivity
from apps.issues.services import (
    fingerprint_event,
    group_event,
    ignore_issue,
    resolve_issue,
    unignore_issue,
)
from apps.projects.models import Environment
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


class IssueGroupingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="issue@example.com", password="Strong-pass-123")
        workspace = create_workspace(owner=self.user, name="Issues", slug="issues-test")
        self.project, _ = create_project(workspace=workspace, actor=self.user, name="App", platform="Django")
        self.environment = self.project.environments.get(name=Environment.Name.DEVELOPMENT)

    def make_event(self, **kwargs):
        defaults = {"event_type": "exception", "category": "technical", "level": "error", "message": "Failed 123", "payload": {"exception": {"type": "ValueError", "message": "Failed 123", "frames": [{"file": "app.py", "function": "run", "line": 10}]}}, "context": {}, "occurred_at": "2026-01-02T00:00:00Z"}
        defaults.update(kwargs)
        return Event.objects.create(project=self.project, environment=self.environment, **defaults)

    def test_grouping_and_fingerprint_stability(self):
        first, second = self.make_event(), self.make_event()
        self.assertEqual(fingerprint_event(first), fingerprint_event(second))
        issue = group_event(first)
        self.assertEqual(issue.pk, group_event(second).pk)
        issue.refresh_from_db()
        self.assertEqual(issue.occurrence_count, 2)
        self.assertEqual(issue.events.count(), 2)

    def test_non_error_event_is_not_grouped(self):
        self.assertIsNone(group_event(self.make_event(level="info")))
        self.assertEqual(Issue.objects.count(), 0)

    def test_lifecycle_records_activity(self):
        issue = group_event(self.make_event())
        resolve_issue(issue=issue, actor=self.user)
        with self.assertRaises(ValidationError):
            resolve_issue(issue=issue, actor=self.user)
        ignore_issue(issue=issue, actor=self.user)
        unignore_issue(issue=issue, actor=self.user)
        self.assertEqual(IssueActivity.objects.filter(issue=issue).count(), 4)
