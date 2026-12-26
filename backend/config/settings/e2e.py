"""Settings for the Playwright end-to-end suite (frontend/e2e).

Development settings plus what a browser-driven test run needs:
* Celery tasks run inline, so emails are sent during the request;
* emails are written as files to E2E_MAIL_DIR, where the tests read the
  verification/reset tokens;
* throttles are effectively off (the suite logs in many times from one IP);
* a process-local cache, so no Redis is required.

Never use this module outside a disposable test database.
"""

from .development import *  # noqa: F403

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
EMAIL_FILE_PATH = env("E2E_MAIL_DIR", default=str(BASE_DIR / "e2e-mail"))  # noqa: F405

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

REST_FRAMEWORK = {  # noqa: F405
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        scope: "100000/minute"
        for scope in REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]  # noqa: F405
    },
}

E2E_MODE = True
