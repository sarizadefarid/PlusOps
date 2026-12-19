import uuid

from django.core.management.base import BaseCommand, CommandError

from apps.alerts.models import AlertRule
from apps.alerts.services import evaluate_active_rules
from apps.workspaces.models import Workspace


class Command(BaseCommand):
    help = "Evaluate active time-window alert rules once. Safe to run repeatedly."

    def add_arguments(self, parser):
        parser.add_argument("--workspace", type=uuid.UUID)
        parser.add_argument("--rule", type=uuid.UUID)

    def handle(self, *args, **options):
        workspace = None
        if options["workspace"]:
            workspace = Workspace.objects.filter(pk=options["workspace"], deleted_at__isnull=True).first()
            if workspace is None:
                raise CommandError("Workspace not found.")
        if options["rule"]:
            rule = AlertRule.objects.filter(pk=options["rule"]).first()
            if rule is None:
                raise CommandError("Alert rule not found.")
            if workspace is not None and rule.workspace_id != workspace.pk:
                raise CommandError("The rule does not belong to the selected workspace.")
            workspace = rule.workspace
        results = evaluate_active_rules(workspace=workspace, rule_id=options["rule"])
        self.stdout.write(self.style.SUCCESS(f"Evaluation complete; {len(results)} matching firing condition(s)."))
