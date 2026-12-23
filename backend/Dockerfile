# syntax=docker/dockerfile:1
#
# One image for every backend process. The container command selects the role:
#   web (default)  -> scripts/start-web.sh  (collectstatic + Gunicorn)
#   celery worker  -> celery -A config worker ...
#   celery beat    -> celery -A config beat ...
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.production

WORKDIR /app

# psycopg[binary] and cryptography ship manylinux wheels, so no compiler or
# libpq system packages are required.

# Dependencies first: this layer is reused until requirements.txt changes.
COPY requirements.txt .
RUN pip install --requirement requirements.txt

# Unprivileged runtime user. Application code stays owned by root (read-only
# for "app"); only the directories that become named volumes are writable, and
# they are created here so a fresh volume inherits this ownership.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --no-create-home app

COPY . .
RUN chmod 0755 /app/scripts/start-web.sh \
    && mkdir -p /app/staticfiles /app/media /var/lib/celery/beat \
    && chown app:app /app/staticfiles /app/media /var/lib/celery/beat

USER app

EXPOSE 8000

CMD ["/app/scripts/start-web.sh"]
