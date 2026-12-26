"""Account emails (verification, password reset) sent as text + HTML."""

from urllib.parse import urlencode

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from .models import AccountToken, User


def frontend_link(path: str, **params: str) -> str:
    """Absolute SPA link built from FRONTEND_URL with url-encoded params."""
    base = settings.FRONTEND_URL.rstrip("/")
    return f"{base}{path}?{urlencode(params)}"


def send_templated_email(*, subject, recipient, text_template, html_template, context):
    context = {"subject": subject, **context}
    message = EmailMultiAlternatives(
        subject=subject,
        body=render_to_string(text_template, context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
    )
    message.attach_alternative(render_to_string(html_template, context), "text/html")
    return message.send(fail_silently=False)


def send_account_token_email(*, user: User, raw_token: str, purpose: str) -> int:
    if purpose == AccountToken.Purpose.VERIFY_EMAIL:
        subject = "Verify your PlusOps email"
        context = {
            "heading": "Confirm your email address",
            "intro": "Thanks for signing up for PlusOps. Confirm your email address to activate your account.",
            "action_label": "Verify email",
            "action_url": frontend_link("/verify-email", email=user.email, token=raw_token),
            "token_label": "verification",
            "footer": "If you did not create a PlusOps account, you can ignore this email.",
        }
    elif purpose == AccountToken.Purpose.RESET_PASSWORD:
        subject = "Reset your PlusOps password"
        context = {
            "heading": "Reset your password",
            "intro": "We received a request to reset your PlusOps password. The link expires soon and can be used once.",
            "action_label": "Choose a new password",
            "action_url": frontend_link("/reset-password", email=user.email, token=raw_token),
            "token_label": "password reset",
            "footer": "If you did not request a password reset, you can ignore this email; your password stays unchanged.",
        }
    else:
        raise ValueError(f"Unsupported account email purpose: {purpose}")

    return send_templated_email(
        subject=subject,
        recipient=user.email,
        text_template="emails/account_token.txt",
        html_template="emails/_layout.html",
        context={**context, "token": raw_token},
    )
