from django.core.management.base import BaseCommand, CommandError

from apps.alerts.notifications import retry_failed_deliveries


class Command(BaseCommand):
    help = "Retry due alert notification deliveries, respecting attempt limits and backoff."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if not 1 <= limit <= 1000:
            raise CommandError("--limit must be between 1 and 1000.")
        queued = retry_failed_deliveries(limit=limit)
        self.stdout.write(self.style.SUCCESS(f"Retry pass complete; {queued} delivery/deliveries queued."))
