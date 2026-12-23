"""Production settings with secure defaults and explicit deployment checks."""

from django.core.exceptions import ImproperlyConfigured
from apps.common.crypto import _fernet

from .base import *  # noqa: F403


DEBUG = False

if (
    not SECRET_KEY  # noqa: F405
    or SECRET_KEY.startswith("django-insecure")  # noqa: F405
    or len(SECRET_KEY) < 50  # noqa: F405
    or len(set(SECRET_KEY)) < 5  # noqa: F405
):
    raise ImproperlyConfigured(
        "SECRET_KEY must be a long, random, non-development value in production."
    )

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
# Container health checks call Gunicorn directly over the internal network.
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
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

# Number of trusted proxies that append to X-Forwarded-For (Nginx alone: 1).
# DRF throttles read the client IP that many entries from the right, so
# client-supplied X-Forwarded-For values cannot spoof or dodge rate limits.
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT", default=1)  # noqa: F405
if TRUSTED_PROXY_COUNT < 0:
    raise ImproperlyConfigured("TRUSTED_PROXY_COUNT must be 0 or greater.")
REST_FRAMEWORK = {**REST_FRAMEWORK, "NUM_PROXIES": TRUSTED_PROXY_COUNT}  # noqa: F405

if EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":  # noqa: F405
    raise ImproperlyConfigured(
        "Configure a production EMAIL_BACKEND; the console backend is development-only."
    )

# Everything goes to stdout/stderr so `docker compose logs` shows it.
LOG_LEVEL = env("DJANGO_LOG_LEVEL", default="INFO").upper()  # noqa: F405
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "%(asctime)s %(levelname)s [%(name)s] %(message)s",
        },
    },
    "handlers": {
        # sys.__stderr__ (the real stream): Celery replaces sys.stderr with a
        # logging proxy, and a handler bound to that proxy would drop records.
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
            "stream": "ext://sys.__stderr__",
        },
    },
    # The root and "celery" loggers are deliberately left alone: Celery
    # worker/beat configure them from --loglevel, and overriding them here
    # silences Celery's own output.
    "loggers": {
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "django.security": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "apps": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}
