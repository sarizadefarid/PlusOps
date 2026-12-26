from django.core.management.base import BaseCommand

from apps.accounts.models import AccountToken
from apps.alerts.models import NotificationChannel
from apps.common.crypto import rotate_secret
from apps.workspaces.models import Invitation


class Command(BaseCommand):
    help = "Re-encrypt stored application secrets using the first APP_ENCRYPTION_KEYS entry."

    def handle(self, *args, **options):
        changed = 0
        for model, field in (
            (NotificationChannel, "webhook_url_encrypted"),
            (NotificationChannel, "webhook_secret_encrypted"),
            (AccountToken, "delivery_token_encrypted"),
            (Invitation, "delivery_token_encrypted"),
        ):
            for record in model.objects.exclude(**{field: ""}).only("pk", field).iterator(
                chunk_size=500
            ):
                encrypted = getattr(record, field)
                rotated = rotate_secret(encrypted)
                if rotated != encrypted:
                    setattr(record, field, rotated)
                    record.save(update_fields=(field,))
                    changed += 1
        self.stdout.write(self.style.SUCCESS(f"Rotated {changed} encrypted values."))
