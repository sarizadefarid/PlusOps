# Background delivery operations

PlusOps uses Redis as the Celery broker and result backend. Set
`CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` in every deployment process.
Production requires both values and accepts `redis://` or TLS protected
`rediss://` URLs. Keep credentials in the deployment secret store.

With Docker, `compose.yaml` runs the worker and beat as the `celery_worker` and
`celery_beat` services; see `../DOCKER.md`. Without Docker, run these as
separate long lived processes from the backend directory:

```powershell
python manage.py migrate
python manage.py createcachetable
celery -A config worker --loglevel=INFO --events
celery -A config beat --loglevel=INFO
```

The worker handles account verification/reset email, workspace invitations,
and alert notifications. Beat evaluates alert rules and retries records that
were left pending after a broker or worker interruption. Inspect task states
with Celery events or a separately secured Celery monitoring service. The
database delivery status and attempt fields remain the durable application
record; Redis result expiry is one hour.

Email and alert delivery stop after five total attempts. Alert deliveries stop after
the configured attempt limit and retain a bounded error summary. Account and
invitation tokens are encrypted at rest while pending delivery and erased
after successful delivery. Do not log task arguments containing credentials.

## Encryption key rotation

Generate a Fernet key using a secure secret manager or
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
Set `APP_ENCRYPTION_KEYS` to a comma separated list, with the new key first and
the existing key(s) after it. Deploy that configuration to all application
and worker processes, then run:

```powershell
python manage.py rotate_app_encryption_keys
```

After it completes, remove retired keys only when every environment has
completed rotation and no rollback deployment needs those keys. Keep the
retired key securely backed up until then.
