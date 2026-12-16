from django.conf import settings
from django.core.mail import send_mail

from .models import AccountToken, User


def send_account_token_email(*, user: User, raw_token: str, purpose: str) -> None:
    if purpose == AccountToken.Purpose.VERIFY_EMAIL:
        subject = "Verify your PlusOps email"
        message = f"Use this verification token in the PlusOps API: {raw_token}"
    elif purpose == AccountToken.Purpose.RESET_PASSWORD:
        subject = "Reset your PlusOps password"
        message = f"Use this password reset token in the PlusOps API: {raw_token}"
    else:
        raise ValueError(f"Unsupported account email purpose: {purpose}")

    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
