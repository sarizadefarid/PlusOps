import hashlib
import secrets
from functools import partial
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.common.crypto import encrypt_secret

from .models import AccountToken, User


def _digest(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _create_account_token(*, user: User, purpose: str, lifetime: timedelta) -> AccountToken:
    raw_token = secrets.token_urlsafe(32)
    return AccountToken.objects.create(
        user=user,
        purpose=purpose,
        token_hash=_digest(raw_token),
        delivery_token_encrypted=encrypt_secret(raw_token),
        expires_at=timezone.now() + lifetime,
    )


def register_user(*, email: str, password: str) -> User | None:
    """Create an inactive account and email a verification token.

    Returns None when the address is already registered, so the caller can
    answer exactly as for a new account (no account enumeration, SEC-05). An
    unverified existing account simply gets a fresh verification email. A
    concurrent duplicate registration lands on the unique constraint and is
    treated the same way instead of failing with a 500 (BUG-07).
    """
    email = email.strip().lower()
    if User.objects.filter(email__iexact=email).exists():
        resend_verification(email=email)
        return None
    try:
        return _create_unverified_user(email=email, password=password)
    except IntegrityError:
        resend_verification(email=email)
        return None


@transaction.atomic
def _create_unverified_user(*, email: str, password: str) -> User:
    user = User.objects.create_user(email=email, password=password, is_active=False)
    token = _create_account_token(
        user=user,
        purpose=AccountToken.Purpose.VERIFY_EMAIL,
        lifetime=timedelta(seconds=settings.ACCOUNT_VERIFY_TOKEN_TTL),
    )
    transaction.on_commit(partial(_queue_account_email, token.pk))
    return user


def _get_valid_token(*, email: str, raw_token: str, purpose: str) -> AccountToken:
    now = timezone.now()
    try:
        return AccountToken.objects.select_for_update().select_related("user").get(
            user__email__iexact=email,
            purpose=purpose,
            token_hash=_digest(raw_token),
            used_at__isnull=True,
            expires_at__gt=now,
        )
    except AccountToken.DoesNotExist as exc:
        raise ValidationError({"token": "Token is invalid, expired, or already used."}) from exc


@transaction.atomic
def verify_email(*, email: str, raw_token: str) -> User:
    token = _get_valid_token(email=email, raw_token=raw_token, purpose=AccountToken.Purpose.VERIFY_EMAIL)
    token.used_at = timezone.now()
    token.delivery_token_encrypted = ""
    token.save(update_fields=("used_at", "delivery_token_encrypted"))
    user = User.objects.select_for_update().get(pk=token.user_id)
    user.is_active = True
    user.save(update_fields=("is_active",))
    AccountToken.objects.filter(
        user=user, purpose=AccountToken.Purpose.VERIFY_EMAIL, used_at__isnull=True
    ).update(used_at=timezone.now(), delivery_token_encrypted="")
    return user


@transaction.atomic
def resend_verification(*, email: str) -> None:
    user = User.objects.filter(email__iexact=email, is_active=False).first()
    if not user:
        return
    AccountToken.objects.filter(
        user=user, purpose=AccountToken.Purpose.VERIFY_EMAIL, used_at__isnull=True
    ).update(used_at=timezone.now(), delivery_token_encrypted="")
    token = _create_account_token(
        user=user,
        purpose=AccountToken.Purpose.VERIFY_EMAIL,
        lifetime=timedelta(seconds=settings.ACCOUNT_VERIFY_TOKEN_TTL),
    )
    transaction.on_commit(partial(_queue_account_email, token.pk))


def create_token_pair(user: User) -> dict[str, str]:
    refresh = RefreshToken.for_user(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


@transaction.atomic
def change_password(*, user: User, new_password: str) -> None:
    user.set_password(new_password)
    user.save(update_fields=("password",))
    _blacklist_user_refresh_tokens(user)


@transaction.atomic
def request_password_reset(*, email: str) -> None:
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if not user:
        return
    AccountToken.objects.filter(
        user=user, purpose=AccountToken.Purpose.RESET_PASSWORD, used_at__isnull=True
    ).update(used_at=timezone.now())
    token = _create_account_token(
        user=user,
        purpose=AccountToken.Purpose.RESET_PASSWORD,
        lifetime=timedelta(seconds=settings.ACCOUNT_PASSWORD_RESET_TOKEN_TTL),
    )
    transaction.on_commit(partial(_queue_account_email, token.pk))


def _queue_account_email(token_id):
    from apps.accounts.tasks import queue_account_token_email

    queue_account_token_email(token_id)


@transaction.atomic
def reset_password(*, email: str, raw_token: str, new_password: str) -> None:
    token = _get_valid_token(email=email, raw_token=raw_token, purpose=AccountToken.Purpose.RESET_PASSWORD)
    user = User.objects.select_for_update().get(pk=token.user_id)
    try:
        validate_password(new_password, user)
    except DjangoValidationError as exc:
        raise ValidationError({"new_password": list(exc.messages)}) from exc
    user.set_password(new_password)
    user.save(update_fields=("password",))
    _blacklist_user_refresh_tokens(user)
    now = timezone.now()
    AccountToken.objects.filter(
        user=user, purpose=AccountToken.Purpose.RESET_PASSWORD, used_at__isnull=True
    ).update(used_at=now, delivery_token_encrypted="")


def _blacklist_user_refresh_tokens(user: User) -> None:
    for outstanding in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=outstanding)


def blacklist_refresh_token(raw_token: str, *, user: User) -> None:
    try:
        token = RefreshToken(raw_token)
        if str(token.get("user_id")) != str(user.pk):
            raise ValidationError({"refresh": "Refresh token is invalid or already revoked."})
        token.blacklist()
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError({"refresh": "Refresh token is invalid or already revoked."}) from exc
