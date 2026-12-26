#!/bin/sh
# Web container entrypoint: apply the release steps, publish static files to
# the shared volume, then replace this shell with Gunicorn so it receives
# signals directly.
#
# RUN_MIGRATIONS=1 (default) applies migrations on start (INF-07). Set it to 0
# when several web replicas start at once and a separate release job runs
# `python manage.py migrate` instead.
set -eu

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
    python manage.py migrate --noinput
    # No-op unless a DatabaseCache is configured (no CACHE_URL).
    python manage.py createcachetable
fi

python manage.py collectstatic --noinput

exec gunicorn --config gunicorn.conf.py config.wsgi:application
