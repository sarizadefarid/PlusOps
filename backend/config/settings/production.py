"""Production settings with secure defaults and explicit deployment checks."""

from django.core.exceptions import ImproperlyConfigured
from apps.common.crypto import _fernet

from .base import *  # noqa: F403


DEBUG = False

if not ALLOWED_HOSTS:  # noqa: F405
    raise ImproperlyConfigured(
        "ALLOWED_HOSTS must contain the production hostnames in production."
    )

if not APP_ENCRYPTION_KEYS:  # noqa: F405
    raise ImproperlyConfigured(
        "APP_ENCRYPTION_KEYS must contain the current Fernet key in production."
    )

# Fail during process startup when a malformed key would otherwise make
# invitation, account-token, or webhook operations fail at runtime.
_fernet()

for celery_url_name in ("CELERY_BROKER_URL", "CELERY_RESULT_BACKEND"):
    celery_url = env(celery_url_name, default="")  # noqa: F405
    if not celery_url.startswith(("redis://", "rediss://")):
        raise ImproperlyConfigured(
            f"{celery_url_name} must be configured with a Redis URL in production."
        )

# The database cache is shared by all application workers and makes DRF's
# throttles effective across processes. Create the table once with:
#   python manage.py createcachetable
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": env("CACHE_TABLE", default="django_cache"),  # noqa: F405
        "TIMEOUT": 300,
        "OPTIONS": {"MAX_ENTRIES": 100_000},
    }
}

SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)  # noqa: F405
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31_536_000)  # noqa: F405
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(  # noqa: F405
    "SECURE_HSTS_INCLUDE_SUBDOMAINS", default=True
)
SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=False)  # noqa: F405
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"

# Enable only when a trusted reverse proxy strips client-supplied forwarded
# headers and sets X-Forwarded-Proto itself.
if env.bool("TRUST_PROXY_SSL_HEADER", default=False):  # noqa: F405
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

if EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":  # noqa: F405
    raise ImproperlyConfigured(
        "Configure a production EMAIL_BACKEND; the console backend is development-only."
    )
