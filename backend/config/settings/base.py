
from datetime import timedelta
from pathlib import Path

import environ

# BASE_DIR points to the backend directory.
BASE_DIR = Path(__file__).resolve().parents[2]

# Load environment variables from backend/.env
env = environ.Env()
env.read_env(BASE_DIR / ".env")


# Core settings
SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
# Full origins (scheme://host[:port]) allowed to submit CSRF-protected forms,
# e.g. https://plusops.example.com. Required for the admin behind HTTPS.
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])


# Applications
# Applications
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",

    # PlusOps applications
    "apps.accounts.apps.AccountsConfig",
    "apps.workspaces.apps.WorkspacesConfig",
    "apps.projects.apps.ProjectsConfig",
    "apps.events.apps.EventsConfig",
    "apps.issues.apps.IssuesConfig",
    "apps.analytics.apps.AnalyticsConfig",
    "apps.alerts.apps.AlertsConfig",
    
]

AUTH_USER_MODEL = "accounts.User"


# Middleware
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# Database
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env("DB_PORT", default="5432"),
        # Seconds to keep a connection open between requests (0 = close each time).
        "CONN_MAX_AGE": env.int("DB_CONN_MAX_AGE", default=0),
        "CONN_HEALTH_CHECKS": True,
    }
}


# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Baku"
USE_I18N = True
USE_TZ = True


# Static files
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# User-uploaded files. In Docker this directory is a named volume.
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"


# Email
EMAIL_BACKEND = env(
    "EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"
)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="accounts@plusops.local")
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=False)
EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)
# A hung SMTP server must not block a Celery worker indefinitely (INF-18).
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=30)
ANYMAIL = {"BREVO_API_KEY": env("BREVO_API_KEY", default="")}
# Public URL of the frontend SPA; links in emails (verify, reset, invitation)
# point here, e.g. https://app.plusops.com.
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173").rstrip("/")

ACCOUNT_VERIFY_TOKEN_TTL = env.int("ACCOUNT_VERIFY_TOKEN_TTL", default=60 * 60 * 24)
ACCOUNT_PASSWORD_RESET_TOKEN_TTL = env.int("ACCOUNT_PASSWORD_RESET_TOKEN_TTL", default=60 * 30)
APP_ENCRYPTION_KEYS = env.list("APP_ENCRYPTION_KEYS", default=[])
INVITATION_ACCEPT_API_PATH = env(
    "INVITATION_ACCEPT_API_PATH", default="/api/v1/workspaces/invitations/accept/"
)

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = env(
    "CELERY_RESULT_BACKEND", default="redis://localhost:6379/1"
)
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_SEND_SENT_EVENT = True
CELERY_WORKER_SEND_TASK_EVENTS = True
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 3600}
CELERY_RESULT_EXPIRES = 3600
# Hard/soft limits stay well below the broker visibility timeout, so a stuck
# task is killed before Redis redelivers it and the same email goes out twice.
CELERY_TASK_SOFT_TIME_LIMIT = env.int("CELERY_TASK_SOFT_TIME_LIMIT", default=120)
CELERY_TASK_TIME_LIMIT = env.int("CELERY_TASK_TIME_LIMIT", default=180)
CELERY_BEAT_SCHEDULE = {
    "evaluate-active-alert-rules": {
        "task": "apps.alerts.tasks.evaluate_active_alert_rules",
        "schedule": 60.0,
    },
    "dispatch-due-alert-deliveries": {
        "task": "apps.alerts.tasks.dispatch_due_alert_deliveries",
        "schedule": 60.0,
    },
    "dispatch-pending-account-emails": {
        "task": "apps.accounts.tasks.dispatch_pending_account_emails",
        "schedule": 60.0,
    },
    "dispatch-pending-invitations": {
        "task": "apps.workspaces.tasks.dispatch_pending_invitations",
        "schedule": 60.0,
    },
    # Keeps the JWT outstanding/blacklist tables and spent account tokens
    # from growing forever (BUG-10).
    "purge-expired-auth-tokens": {
        "task": "apps.accounts.tasks.purge_expired_auth_tokens",
        "schedule": 6 * 60 * 60.0,
    },
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Every authenticated API call is counted per user; anonymous account
    # endpoints and ingestion use their own throttles instead.
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "user": env("USER_THROTTLE_RATE", default="3000/hour"),
        # Per client IP (authenticated or not) and per target email address.
        "login": "5/minute",
        "login_email": "20/hour",
        "sensitive": "5/hour",
        "sensitive_email": "5/hour",
        "token_refresh": "60/minute",
        "password_change": "10/hour",
        # Endpoints that send email to arbitrary addresses (SEC-08).
        "invitation": "20/hour",
        "alert_channel": "30/hour",
        # Applied per environment/API key on both single and batch ingestion.
        "ingestion": env("INGESTION_THROTTLE_RATE", default="600/minute"),
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=10),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "CHECK_REVOKE_TOKEN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "PlusOps API",
    "DESCRIPTION": "PlusOps REST API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}


# Non-default admin path makes automated admin login probing less trivial.
ADMIN_URL = env("ADMIN_URL", default="admin/")

# Default primary key
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
