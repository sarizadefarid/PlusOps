"""Reset the database and load the fixed data set the Playwright suite uses.

Refuses to run unless the active settings are config.settings.e2e, because it
flushes every table.
"""

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction

E2E_PASSWORD = "E2e-Strong-Password-2026!"
USERS = {
    "owner": "owner@e2e.plusops.test",
    "admin": "admin@e2e.plusops.test",
    "member": "member@e2e.plusops.test",
    "viewer": "viewer@e2e.plusops.test",
    "outsider": "outsider@e2e.plusops.test",
}


class Command(BaseCommand):
    help = "Flush the e2e database and seed users, a workspace, a project and events."

    def handle(self, *args, **options):
        if not getattr(settings, "E2E_MODE", False):
            raise CommandError("seed_e2e only runs with DJANGO_SETTINGS_MODULE=config.settings.e2e.")
        call_command("flush", interactive=False, verbosity=0)
        with transaction.atomic():
            self._seed()
        self.stdout.write(self.style.SUCCESS("E2E data seeded."))

    def _seed(self):
        from apps.accounts.models import User
        from apps.events.services import ingest_one
        from apps.projects.models import Environment
        from apps.projects.services import create_project
        from apps.workspaces.models import Role
        from apps.workspaces.services.common import ensure_system_roles
        from apps.workspaces.services.membership_service import add_membership
        from apps.workspaces.services.workspace_service import create_workspace

        roles = ensure_system_roles()
        users = {
            key: User.objects.create_user(
                email=email, password=E2E_PASSWORD, is_active=True,
                first_name=key.capitalize(), last_name="E2E",
            )
            for key, email in USERS.items()
        }
        workspace = create_workspace(owner=users["owner"], name="E2E Workspace", slug="e2e-workspace")
        for key in ("admin", "member", "viewer"):
            add_membership(
                workspace=workspace, user=users[key], role=roles[Role.BuiltIn(key)], actor=users["owner"]
            )
        create_workspace(owner=users["outsider"], name="Outsider Workspace", slug="outsider-workspace")

        project, _ = create_project(
            workspace=workspace, actor=users["owner"], name="Checkout API", platform="Django"
        )
        environment = project.environments.get(name=Environment.Name.PRODUCTION)
        for index in range(3):
            ingest_one(
                environment=environment,
                data={
                    "event_type": "exception",
                    "category": "technical",
                    "level": "error",
                    "message": "PaymentGatewayTimeout: gateway did not respond",
                    "external_id": f"seed-error-{index}",
                },
            )
        ingest_one(
            environment=environment,
            data={
                "event_type": "signup_completed",
                "category": "custom",
                "message": "User completed signup",
                "external_id": "seed-custom-0",
            },
        )
