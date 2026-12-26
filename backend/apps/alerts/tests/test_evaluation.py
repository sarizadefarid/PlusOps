from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.alerts.models import AlertInstance, AlertRule
from apps.alerts.services import evaluate_rule
from apps.events.models import Event
from apps.issues.models import Issue
from apps.issues.services import reopen_issue, resolve_issue, set_priority
from apps.projects.models import Environment
from apps.projects.services import create_project
from apps.workspaces.services.workspace_service import create_workspace


class AlertEvaluationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="alert-eval@example.com", password="Strong-pass-123")
        self.workspace = create_workspace(owner=self.owner, name="Eval", slug="alert-eval-workspace")
        self.project, _ = create_project(workspace=self.workspace, actor=self.owner, name="App", platform="Django")
        self.environment = self.project.environments.get(name=Environment.Name.PRODUCTION)

    def make_rule(self, rule_type, **options):
        name = options.pop("name", rule_type)
        return AlertRule.objects.create(
            workspace=self.workspace, project=self.project, environment=self.environment,
            name=name, rule_type=rule_type, created_by=self.owner, **options,
        )

    def make_event(self, *, level="error", occurred_at=None, issue=None, received_at=None):
        # Alert windows use received_at; by default the event arrives when it occurs.
        occurred_at = occurred_at or timezone.now()
        event = Event.objects.create(
            project=self.project, environment=self.environment, event_type="exception",
            category=Event.Category.TECHNICAL, level=level, message="test error",
            payload={}, context={}, occurred_at=occurred_at, issue=issue,
        )
        Event.objects.filter(pk=event.pk).update(received_at=received_at or occurred_at)
        return event

    def test_window_uses_receipt_time_not_client_occurred_at(self):
        """BUG-03: a late or clock-skewed event still counts when it is received."""
        rule = self.make_rule(AlertRule.Type.ERROR_COUNT, threshold=1, operator=AlertRule.Operator.GTE,
                              evaluation_window=5, cooldown_period=0)
        now = timezone.now()
        self.make_event(occurred_at=now - timedelta(hours=3), received_at=now - timedelta(seconds=5))
        self.assertEqual(len(evaluate_rule(rule=rule, now=now)), 1)

    def test_event_received_before_window_is_ignored_even_with_recent_occurred_at(self):
        rule = self.make_rule(AlertRule.Type.ERROR_COUNT, threshold=1, operator=AlertRule.Operator.GTE,
                              evaluation_window=5, cooldown_period=0)
        now = timezone.now()
        # A client clock running ahead must not pull an old event into the window.
        self.make_event(occurred_at=now - timedelta(seconds=5), received_at=now - timedelta(hours=1))
        self.assertEqual(evaluate_rule(rule=rule, now=now), [])

    def make_issue(self, *, priority=Issue.Priority.NORMAL, status=Issue.Status.UNRESOLVED):
        now = timezone.now()
        return Issue.objects.create(
            project=self.project, environment=self.environment, fingerprint="f" * 64,
            title="Critical database failure", status=status, priority=priority,
            first_seen=now, last_seen=now,
        )

    def test_error_rate_uses_percentage_and_minimum_sample(self):
        rule = self.make_rule(AlertRule.Type.ERROR_RATE, threshold=Decimal("50"), minimum_sample=10,
                              evaluation_window=5, cooldown_period=0)
        now = timezone.now()
        for index in range(10):
            self.make_event(level="error" if index < 6 else "info", occurred_at=now - timedelta(seconds=2))
        instances = evaluate_rule(rule=rule, now=now)
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0].trigger_value, Decimal("60"))

    def test_error_rate_waits_for_minimum_sample(self):
        rule = self.make_rule(AlertRule.Type.ERROR_RATE, threshold=Decimal("1"), minimum_sample=5)
        now = timezone.now()
        self.make_event(occurred_at=now - timedelta(seconds=2))
        self.assertEqual(evaluate_rule(rule=rule, now=now), [])
        self.assertFalse(AlertInstance.objects.filter(rule=rule).exists())

    def test_error_count_deduplicates_repeated_evaluations_and_resolves_on_recovery(self):
        rule = self.make_rule(AlertRule.Type.ERROR_COUNT, threshold=2, operator=AlertRule.Operator.GTE,
                              evaluation_window=1, cooldown_period=0)
        now = timezone.now()
        for _ in range(2):
            self.make_event(occurred_at=now - timedelta(seconds=2))
        first = evaluate_rule(rule=rule, now=now)
        second = evaluate_rule(rule=rule, now=now + timedelta(seconds=11))
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        self.assertEqual(AlertInstance.objects.filter(rule=rule).count(), 1)
        evaluate_rule(rule=rule, now=now + timedelta(minutes=2))
        instance = AlertInstance.objects.get(rule=rule)
        self.assertEqual(instance.status, AlertInstance.Status.RESOLVED)

    def test_cooldown_suppresses_a_new_breach_until_period_expires(self):
        rule = self.make_rule(AlertRule.Type.ERROR_COUNT, threshold=1, operator=AlertRule.Operator.GTE,
                              evaluation_window=1, cooldown_period=600)
        now = timezone.now()
        self.make_event(occurred_at=now - timedelta(seconds=2))
        evaluate_rule(rule=rule, now=now)
        evaluate_rule(rule=rule, now=now + timedelta(minutes=2))
        self.make_event(occurred_at=now + timedelta(minutes=2, seconds=1))
        self.assertEqual(evaluate_rule(rule=rule, now=now + timedelta(minutes=2, seconds=11)), [])
        self.assertEqual(AlertInstance.objects.filter(rule=rule).count(), 1)

    def test_issue_occurrence_threshold_counts_window_events_not_lifetime_count(self):
        rule = self.make_rule(AlertRule.Type.ISSUE_OCCURRENCES, threshold=2, evaluation_window=5, cooldown_period=0)
        issue = self.make_issue()
        now = timezone.now()
        for _ in range(3):
            self.make_event(occurred_at=now - timedelta(seconds=2), issue=issue)
        instances = evaluate_rule(rule=rule, now=now)
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0].context["occurrences_in_window"], 3)

    def test_critical_priority_and_issue_reopen_integrations(self):
        critical_rule = self.make_rule(AlertRule.Type.CRITICAL_ISSUE, cooldown_period=0)
        reopen_rule = self.make_rule(AlertRule.Type.ISSUE_REOPENED, name="Reopen", cooldown_period=0)
        issue = self.make_issue()
        set_priority(issue=issue, actor=self.owner, priority=Issue.Priority.CRITICAL)
        self.assertTrue(AlertInstance.objects.filter(rule=critical_rule, status=AlertInstance.Status.FIRING).exists())
        resolve_issue(issue=issue, actor=self.owner)
        self.assertEqual(AlertInstance.objects.get(rule=critical_rule).status, AlertInstance.Status.RESOLVED)
        reopen_issue(issue=issue, actor=self.owner)
        self.assertTrue(AlertInstance.objects.filter(rule=reopen_rule, status=AlertInstance.Status.FIRING).exists())

    def test_rule_scope_filters_events_from_other_projects(self):
        other_project, _ = create_project(workspace=self.workspace, actor=self.owner, name="Other", platform="Django")
        other_env = other_project.environments.get(name=Environment.Name.PRODUCTION)
        rule = self.make_rule(AlertRule.Type.ERROR_COUNT, threshold=1)
        Event.objects.create(project=other_project, environment=other_env, event_type="error",
            category=Event.Category.TECHNICAL, level=Event.Level.ERROR, occurred_at=timezone.now(), payload={}, context={})
        self.assertEqual(evaluate_rule(rule=rule), [])
