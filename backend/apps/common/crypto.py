from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _fernet():
    keys = getattr(settings, "APP_ENCRYPTION_KEYS", ())
    if not keys:
        raise ImproperlyConfigured(
            "Configure APP_ENCRYPTION_KEYS before storing encrypted application data."
        )
    try:
        return MultiFernet([Fernet(key.encode("ascii")) for key in keys])
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured(
            "APP_ENCRYPTION_KEYS must contain valid Fernet keys."
        ) from exc


def encrypt_secret(value):
    if not value:
        return ""
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value):
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ImproperlyConfigured(
            "Encrypted application data cannot be decrypted with APP_ENCRYPTION_KEYS."
        ) from exc


def rotate_secret(value):
    if not value:
        return ""
    try:
        return _fernet().rotate(value.encode("ascii")).decode("ascii")
    except InvalidToken as exc:
        raise ImproperlyConfigured(
            "Encrypted application data cannot be rotated with APP_ENCRYPTION_KEYS."
        ) from exc
