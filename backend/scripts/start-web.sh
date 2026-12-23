#!/bin/sh
# Web container entrypoint: publish static files to the shared volume, then
# replace this shell with Gunicorn so it receives signals directly.
set -eu

python manage.py collectstatic --noinput

exec gunicorn --config gunicorn.conf.py config.wsgi:application
