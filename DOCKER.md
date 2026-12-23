# PlusOps on Docker

This guide covers running the PlusOps backend with Docker Compose: the Django API, PostgreSQL, Redis, the Celery worker and beat, and Nginx with HTTPS.

> **Data warning.** `docker compose down -v` and `docker volume rm` permanently delete the database, Redis, media and scheduler volumes. Neither is part of any normal deployment or maintenance step in this guide.

## Contents

1. [Required software](#1-required-software)
2. [Architecture](#2-architecture)
3. [Files](#3-files)
4. [Environment configuration](#4-environment-configuration)
5. [HTTPS certificates](#5-https-certificates)
6. [Initial setup](#6-initial-setup)
7. [Everyday commands](#7-everyday-commands)
8. [Migrations](#8-migrations)
9. [Backups and restores](#9-backups-and-restores)
10. [Moving the existing database into Docker](#10-moving-the-existing-database-into-docker)
11. [Running tests](#11-running-tests)
12. [Stopping safely: stop vs down vs down -v](#12-stopping-safely-stop-vs-down-vs-down--v)
13. [Volumes](#13-volumes)
14. [Troubleshooting](#14-troubleshooting)

---

## 1. Required software

- Docker Engine 24+ with Docker Compose v2 (`docker compose`, not `docker-compose`). Docker Desktop on Windows or macOS is fine.
- Free host ports 80 and 443, or other ports set in `.env`.
- Nothing else. Python, PostgreSQL, Redis and OpenSSL all run in containers.

## 2. Architecture

```
                 Internet / browser
                        │  :80 (redirects)  :443 (TLS)
                 ┌──────▼──────┐
                 │    nginx    │  TLS termination, static and media files
                 └──────┬──────┘
            edge network│ (bridge, has outbound access)
                 ┌──────▼──────┐      ┌───────────────┐  ┌─────────────┐
                 │   backend   │      │ celery_worker │  │ celery_beat │
                 │  Gunicorn   │      │  emails,      │  │  schedules  │
                 │  :8000      │      │  webhooks     │  │  (1 only)   │
                 └──────┬──────┘      └──────┬────────┘  └──────┬──────┘
            data network│ (internal: no internet access)        │
                 ┌──────▼──────┐      ┌──────▼──────┐           │
                 │  db (PG 18) │      │ redis (AOF) │◄──────────┘
                 └─────────────┘      └─────────────┘
```

- **One image, three roles.** `backend`, `celery_worker` and `celery_beat` all run `plusops-backend:local` with a different command.
- **Published ports.** Only Nginx publishes ports. PostgreSQL and Redis are reachable only on the internal `data` network, and only by service name (`db`, `redis`).
- **Outbound access.** The worker and beat also join the `edge` network, because SMTP and alert webhooks need outbound access.
- **Settings.** The containers use `config.settings.production`. `DB_HOST`, `DB_PORT`, `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` are fixed by `compose.yaml` to point at the in-network services.

## 3. Files

| File                                    | Purpose                                                                                                                                                           |
| --------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `compose.yaml`                          | All services, networks, volumes, health checks and restart policies.                                                                                              |
| `.env.docker.example`                   | Documented template for `.env`.                                                                                                                                   |
| `backend/Dockerfile`                    | `python:3.13-slim`. Dependencies are installed in their own cached layer, the process runs as non-root user `app` (uid 10001), and the image contains no secrets. |
| `backend/.dockerignore`                 | Keeps `.env*`, venvs, caches, coverage files, media and the git folder out of the build context.                                                                  |
| `backend/gunicorn.conf.py`              | Gunicorn bind address, workers, timeouts and stdout logging. Values can be overridden through env.                                                                |
| `backend/scripts/start-web.sh`          | Web start command: `collectstatic`, then `exec gunicorn`.                                                                                                         |
| `backend/scripts/healthcheck.py`        | Backend container health check, which calls `/health/`.                                                                                                           |
| `backend/apps/common/health.py`         | `GET /health/`: returns 200 `{"status":"ok"}` when the database answers, otherwise 503.                                                                           |
| `nginx/templates/default.conf.template` | Nginx config. It is rendered at container start using `NGINX_SERVER_NAME` and `NGINX_HTTPS_PORT`.                                                                 |
| `nginx/generate-dev-cert.ps1`           | Creates a self-signed certificate in `nginx/certs/`.                                                                                                              |
| `nginx/certs/`                          | `fullchain.pem` and `privkey.pem`. Gitignored.                                                                                                                    |

### How the Dockerfile works

1. `requirements.txt` is copied and installed first. That layer is rebuilt only when the requirements change, so code edits rebuild in seconds.
2. `psycopg[binary]` and `cryptography` install from prebuilt wheels, so no compilers or `apt` packages are needed.
3. The `app` user is created.
4. The code is copied. `.dockerignore` keeps secrets and local artifacts out. The code stays owned by `root`, so the `app` process can read it but not modify it. Only `/app/staticfiles`, `/app/media` and `/var/lib/celery/beat` are created and owned by `app`; new named volumes inherit that ownership.
5. `PYTHONDONTWRITEBYTECODE=1` and `PYTHONUNBUFFERED=1` are set, so logs reach `docker compose logs` immediately.

## 4. Environment configuration

```powershell
Copy-Item .env.docker.example .env      # Windows
# cp .env.docker.example .env           # Linux/macOS
```

Then edit `.env`. Every variable is explained in the file. The ones you must set:

| Variable                            | Notes                                                                                           |
| ----------------------------------- | ----------------------------------------------------------------------------------------------- |
| `SECRET_KEY`                        | 50+ random characters. Production refuses short keys and keys starting with `django-insecure`.  |
| `ALLOWED_HOSTS`                     | Public hostnames, comma-separated.                                                              |
| `CSRF_TRUSTED_ORIGINS`              | For example `https://plusops.example.com`. Add `:port` for a non-443 port.                      |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Used to initialise the `db` container and by Django.                                            |
| `REDIS_PASSWORD`                    | URL-safe characters only. Hex is recommended.                                                   |
| `APP_ENCRYPTION_KEYS`               | Fernet key(s), newest first. **Must match the source environment when you move existing data.** |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL`     | SMTP settings. The console backend is rejected in production.                                   |

Commands to generate the secrets:

```powershell
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_urlsafe(64))"   # SECRET_KEY
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_hex(32))"       # REDIS_PASSWORD / DB_PASSWORD
docker compose run --rm --no-deps backend python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # APP_ENCRYPTION_KEYS
```

Missing required values stop the stack early:

- Compose refuses to start when `DB_NAME`, `DB_USER`, `DB_PASSWORD` or `REDIS_PASSWORD` is missing.
- Django refuses to start without `SECRET_KEY`, `ALLOWED_HOSTS`, valid `APP_ENCRYPTION_KEYS`, Redis Celery URLs, or a non-console email backend.

> `DB_PASSWORD` is applied to PostgreSQL only when the `postgres_data` volume is first created. To change it later, run `ALTER USER` inside the database as well (see [Troubleshooting](#14-troubleshooting)).

## 5. HTTPS certificates

Nginx terminates TLS on port 443 and redirects all HTTP traffic to HTTPS. It expects these two files:

```
nginx/certs/fullchain.pem   # certificate + intermediate chain
nginx/certs/privkey.pem     # private key (never commit; gitignored)
```

### Local or staging: self-signed certificate

```powershell
.\nginx\generate-dev-cert.ps1                         # for localhost
.\nginx\generate-dev-cert.ps1 -ServerName plusops.local -Force
```

To make browsers trust it for your Windows account (a confirmation dialog appears):

```powershell
certutil -user -addstore Root "nginx\certs\fullchain.pem"
```

Keep `SECURE_HSTS_SECONDS=0` while you use a self-signed certificate.

### Public domain: Let's Encrypt (certbot, HTTP-01 webroot)

Prerequisites:

- The domain's DNS points to the server.
- Ports 80 and 443 are open.
- `NGINX_SERVER_NAME`, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` are set to the domain.

Nginx already serves `/.well-known/acme-challenge/` from the `certbot_webroot` volume.

**1. Issue the certificate.** Nginx must be running, with any certificate in place; a self-signed one is fine to start with.

```bash
docker run --rm \
  -v plusops_certbot_webroot:/var/www/certbot \
  -v plusops_letsencrypt:/etc/letsencrypt \
  certbot/certbot certonly --webroot -w /var/www/certbot \
  -d plusops.example.com --email admin@example.com --agree-tos --no-eff-email
```

**2. Copy the certificate into nginx/certs.** `-L` dereferences the live/ symlinks.

```bash
docker run --rm -v plusops_letsencrypt:/etc/letsencrypt -v "$PWD/nginx/certs:/out" alpine \
  sh -c 'cp -L /etc/letsencrypt/live/plusops.example.com/fullchain.pem /etc/letsencrypt/live/plusops.example.com/privkey.pem /out/'
docker compose restart nginx
```

**3. Renew.** Schedule this about every 12 hours, then repeat the copy and restart from step 2.

```bash
docker run --rm -v plusops_certbot_webroot:/var/www/certbot -v plusops_letsencrypt:/etc/letsencrypt certbot/certbot renew
```

Once a CA-issued certificate is verified, set `SECURE_HSTS_SECONDS=31536000` in `.env`, then run `docker compose up -d`.

### Another TLS proxy or load balancer in front

If something in front of Nginx terminates TLS, Nginx must pass on that proxy's `X-Forwarded-Proto` instead of forcing `https`, and must listen on port 80 only. Change the template before you do this; otherwise you get redirect loops.

Also set `TRUSTED_PROXY_COUNT=2` so rate limits still see the real client IP, and make sure that proxy appends the client address to `X-Forwarded-For`.

### Client IP and rate limits

Login, registration and other sensitive endpoints are rate-limited per client IP. Nginx appends the address it sees to `X-Forwarded-For`, and Django reads the client IP `TRUSTED_PROXY_COUNT` entries from the right (default 1). Values a client puts in `X-Forwarded-For` are therefore ignored and cannot be used to dodge the limits.

> **Docker Desktop (Windows/macOS):** published ports go through Docker's port forwarder, so Nginx sees every client as the Docker gateway (e.g. `172.20.0.1`) and all clients share one limit. On a Linux server with the default Docker networking, the real client IP is preserved. Check with `docker compose logs nginx`: the first field of each access-log line is the IP the rate limits use.

## 6. Initial setup

Run from the repository root (where `compose.yaml` is):

```powershell
Copy-Item .env.docker.example .env            # 1. configure, then edit .env
.\nginx\generate-dev-cert.ps1                 # 2. certificate (or install a real one)
docker compose build                          # 3. build the image
docker compose up -d db redis                 # 4. start the data services
docker compose run --rm backend sh -c "python manage.py migrate && python manage.py createcachetable"   # 5. schema (see section 8)
docker compose up -d                          # 6. start everything
docker compose ps                             # 7. all services should show (healthy)
docker compose run --rm backend python manage.py createsuperuser   # 8. optional admin user
```

Open https://localhost/health/. It should return `{"status": "ok"}`.

## 7. Everyday commands

| Task                            | Command                                                                                                                                                    |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Start, or apply config changes  | `docker compose up -d`                                                                                                                                     |
| Rebuild after code changes      | `docker compose up -d --build`                                                                                                                             |
| Status and health               | `docker compose ps`                                                                                                                                        |
| All logs (follow)               | `docker compose logs -f`                                                                                                                                   |
| Logs of one service             | `docker compose logs -f backend` (or `celery_worker`, `celery_beat`, `nginx`, `db`, `redis`)                                                               |
| Last 100 lines                  | `docker compose logs --tail 100 celery_worker`                                                                                                             |
| Restart one service             | `docker compose restart celery_worker`                                                                                                                     |
| Recreate one service            | `docker compose up -d --force-recreate backend`                                                                                                            |
| Django management command       | `docker compose exec backend python manage.py <command>`                                                                                                   |
| Django shell                    | `docker compose exec backend python manage.py shell`                                                                                                       |
| One-off command (new container) | `docker compose run --rm backend python manage.py <command>`                                                                                               |
| psql                            | `docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'`                                                                                |
| Celery task list                | `docker compose exec celery_worker celery -A config inspect registered`                                                                                    |
| Celery worker ping              | `docker compose exec celery_worker celery -A config inspect ping`                                                                                          |
| Rotate encryption keys          | Put the new key first in `APP_ENCRYPTION_KEYS`, run `docker compose up -d`, then `docker compose exec backend python manage.py rotate_app_encryption_keys` |

Logs are kept by Docker with rotation (10 MB × 5 files per container).

**Redis notes**

- Redis runs as the unprivileged `redis` user. The password is written to a private config file inside the container, so it does not appear in process listings.
- Persistence: AOF (`appendfsync everysec`) plus the default RDB snapshots, in the `redis_data` volume. Queued Celery messages survive Redis restarts.
- Check it: `docker compose exec redis redis-cli info persistence`. `REDISCLI_AUTH` is preset in the container, so no password is needed on the command line.

**Celery notes**

- `celery_worker` receives `SIGTERM` on stop or restart and gets up to 120 s to finish running tasks (warm shutdown). Tasks use `acks_late`, so a task interrupted by a crash is delivered again.
- `celery_beat` must run as **exactly one** instance. Never use `--scale celery_beat=N`. Its schedule state is stored in the `celerybeat_data` volume.
- To run more workers: `docker compose up -d --scale celery_worker=2`.

## 8. Migrations

Migrations are **never** run automatically at container start, so a deployment cannot change the schema of real data without your say-so.

```powershell
docker compose run --rm backend python manage.py showmigrations      # current state
docker compose run --rm backend python manage.py migrate --plan      # preview
# back up first (section 9), then:
docker compose run --rm backend sh -c "python manage.py migrate && python manage.py createcachetable"
```

`createcachetable` is idempotent. Production uses the database cache for DRF throttling, so that table is required.

## 9. Backups and restores

### Create a backup

Run `pg_dump` inside the container, then copy the file out.

> **Don't use PowerShell `>` redirection** for dumps. It re-encodes the output and corrupts binary custom-format dumps.

```powershell
$ts = Get-Date -Format yyyyMMdd_HHmmss
New-Item -ItemType Directory -Force backups | Out-Null
docker compose exec db sh -c "pg_dump -U `"`$POSTGRES_USER`" -d `"`$POSTGRES_DB`" -Fc -f /tmp/plusops_$ts.dump"
docker compose cp "db:/tmp/plusops_$ts.dump" "backups/plusops_$ts.dump"
docker compose exec db rm "/tmp/plusops_$ts.dump"
```

Bash equivalent:

```bash
ts=$(date +%Y%m%d_%H%M%S); mkdir -p backups
docker compose exec db sh -c "pg_dump -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -Fc -f /tmp/plusops_$ts.dump"
docker compose cp db:/tmp/plusops_$ts.dump backups/
docker compose exec db rm /tmp/plusops_$ts.dump
```

- Store backups off the machine as well. `backups/` is gitignored.
- A database backup is useless without `APP_ENCRYPTION_KEYS`: back up the keys separately and securely.

### Test a backup without touching the live database

```bash
docker compose cp backups/plusops_X.dump db:/tmp/check.dump
docker compose exec db sh -c 'createdb -U "$POSTGRES_USER" restore_check &&
  pg_restore -U "$POSTGRES_USER" -d restore_check --no-owner --role="$POSTGRES_USER" --exit-on-error /tmp/check.dump &&
  psql -U "$POSTGRES_USER" -d restore_check -Atc "select count(*) from django_migrations" &&
  dropdb -U "$POSTGRES_USER" restore_check && rm /tmp/check.dump'
```

### Restore a backup into the live database (replaces its data)

This is destructive for the current database contents. Take a fresh backup first.

```bash
docker compose stop backend celery_worker celery_beat nginx
docker compose cp backups/plusops_X.dump db:/tmp/restore.dump
docker compose exec db sh -c 'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" &&
  createdb -U "$POSTGRES_USER" -O "$POSTGRES_USER" "$POSTGRES_DB" &&
  pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --role="$POSTGRES_USER" --exit-on-error /tmp/restore.dump &&
  rm /tmp/restore.dump'
docker compose up -d
```

## 10. Moving the existing database into Docker

The existing data lives in the PostgreSQL 18 service on the host machine (`DB_HOST=localhost` in `backend/.env`). Moving it is a **manual, deliberate** operation. Nothing in this setup does it automatically, and the host database is only read, never modified.

1. **Stop writers** to the host database (local `runserver`, Celery processes), so the dump is consistent.
2. **Back up the host database.** Use the PostgreSQL 18 client tools; the dump is read-only on the source.
   ```powershell
   New-Item -ItemType Directory -Force backups | Out-Null
   & "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe" -h localhost -p 5432 -U <DB_USER> -d <DB_NAME> -Fc -f backups\host_plusops_$(Get-Date -Format yyyyMMdd_HHmmss).dump
   ```
   Keep this file. It is your rollback.
3. **Record row counts on the source** for later comparison:
   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h localhost -U <DB_USER> -d <DB_NAME> -Atc "select 'users',count(*) from accounts_user union all select 'workspaces',count(*) from workspaces_workspace union all select 'channels',count(*) from alerts_notificationchannel union all select 'events',count(*) from events_event union all select 'migrations',count(*) from django_migrations"
   ```
4. **Use the same encryption keys.** Set `APP_ENCRYPTION_KEYS` in the root `.env` to **exactly** the keys the source environment used. Otherwise encrypted webhook URLs and pending tokens cannot be decrypted.
   If the source database is older than migration `alerts.0003`, it still stores webhook URLs in plain text. `migrate` (step 6) then encrypts them with the **first** key in `APP_ENCRYPTION_KEYS`, which makes that key mandatory for this data from then on. Back it up before you migrate.
5. **Restore into an empty Docker database.** If the Docker database already holds test data, recreate it first (the `dropdb`/`createdb` lines below). **Restore before running `migrate`.**
   ```bash
   docker compose up -d db
   docker compose cp backups/host_plusops_X.dump db:/tmp/restore.dump
   docker compose exec db sh -c 'dropdb -U "$POSTGRES_USER" --force --if-exists "$POSTGRES_DB" &&
     createdb -U "$POSTGRES_USER" -O "$POSTGRES_USER" "$POSTGRES_DB" &&
     pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --role="$POSTGRES_USER" --exit-on-error /tmp/restore.dump &&
     rm /tmp/restore.dump'
   ```
6. **Verify.**

   ```bash
   # migrations: list unapplied ones; then apply, if any, after reviewing the plan
   docker compose run --rm backend python manage.py showmigrations --plan
   docker compose run --rm backend sh -c "python manage.py migrate && python manage.py createcachetable"

   # triggers: expect the 5 *_scope_guard / *_workspace_guard triggers
   docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "select tgname from pg_trigger where not tgisinternal order by 1"'

   # row counts: compare with step 3 (same query as step 3, run against the container)

   # content: compare md5 fingerprints of key tables on both sides. Set PGTZ=UTC
   # on BOTH sessions; otherwise timestamptz columns render in different time
   # zones and the hashes differ even though the data is identical.
   #   select md5(string_agg(concat_ws('|', id, email, password, is_active, date_joined), ',' order by id)) from accounts_user;

   # encrypted webhook data is readable with the configured keys (expect failures=0)
   docker compose run --rm backend python manage.py shell -c "from apps.alerts.models import NotificationChannel as C; qs=C.objects.exclude(webhook_url_encrypted=''); bad=0
   for c in qs:
       try: c.webhook_url
       except Exception: bad+=1
   print('webhook channels:', qs.count(), 'failures:', bad)"
   ```

7. **Start everything**, then check `https://<host>/health/`, log in through the API, and confirm alerts are delivered (`docker compose logs -f celery_worker`).
8. Point users and clients to the Docker deployment. Keep the host database untouched until you are confident. It stays your rollback.

### Migration log

| Date | Source | Result |
|---|---|---|
| 2026-12-23 | Host PostgreSQL 18.6 (`localhost`), 32 tables, 44 migrations, 10 MB | Dump verified by test restore (row counts identical in all 32 tables). Restored into Docker, then 5 pending migrations applied (`accounts.0003`, `workspaces.0006`, `projects.0003`, `alerts.0003`, `alerts.0004`). All 5 triggers present. Row counts and md5 fingerprints of users, roles, permissions, role-permission links, content types and sessions identical to the host. The source had 0 webhook channels, so no data needed re-encryption. The host database was only read. |

## 11. Running tests

The suite runs inside the image against the Docker PostgreSQL. Django creates and drops a temporary `test_<DB_NAME>` database; the real data is not touched.

```powershell
docker compose up -d db redis
docker compose run --rm -e DJANGO_SETTINGS_MODULE=config.settings.development backend python manage.py test
```

Tests run with development settings because production enforces an HTTPS redirect, which the Django test client does not follow. The image is built from the code at build time, so rebuild after changing tests: `docker compose build backend`.

## 12. Stopping safely: stop vs down vs down -v

| Command                  | Containers    | Networks | Volumes (data) | Use it for                                                                                     |
| ------------------------ | ------------- | -------- | -------------- | ---------------------------------------------------------------------------------------------- |
| `docker compose stop`    | stopped, kept | kept     | **kept**       | Pausing. `docker compose start` resumes.                                                       |
| `docker compose down`    | **removed**   | removed  | **kept**       | Normal shutdown or full recreate. `up -d` brings everything back with all data.                |
| `docker compose down -v` | removed       | removed  | **DELETED**    | **Destroys the database, Redis queue, media and beat state.** Only for throwaway environments. |

> ⚠️ **Never run `docker compose down -v` or `docker volume rm plusops_*` on an environment with real data.** Deleted volumes cannot be recovered without a backup.

## 13. Volumes

| Volume                    | Mounted at                                     | Contents                                                   |
| ------------------------- | ---------------------------------------------- | ---------------------------------------------------------- |
| `plusops_postgres_data`   | db `/var/lib/postgresql`                       | **All application data**                                   |
| `plusops_redis_data`      | redis `/data`                                  | Celery queue (AOF). The database stays the durable record. |
| `plusops_media_data`      | backend/worker `/app/media`, nginx (read-only) | User uploads                                               |
| `plusops_static_data`     | backend `/app/staticfiles`, nginx (read-only)  | `collectstatic` output; regenerated on every backend start |
| `plusops_celerybeat_data` | beat `/var/lib/celery/beat`                    | Beat schedule state                                        |
| `plusops_certbot_webroot` | nginx `/var/www/certbot` (read-only)           | ACME challenge files                                       |

```powershell
docker volume ls --filter name=plusops_
docker volume inspect plusops_postgres_data
```

## 14. Troubleshooting

| Symptom                                                     | Cause and fix                                                                                                                                                                                                              |
| ----------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `required variable DB_NAME is missing a value`              | `.env` is missing or incomplete in the repository root.                                                                                                                                                                    |
| Backend restarting, log says `ImproperlyConfigured`         | A production check failed: SECRET_KEY, ALLOWED_HOSTS, APP_ENCRYPTION_KEYS, EMAIL_BACKEND or a Celery URL. The message names it.                                                                                            |
| `password authentication failed for user`                   | `DB_PASSWORD` changed after the volume was created. Run `docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "ALTER USER \"$POSTGRES_USER\" PASSWORD '"'"'<new>'"'"'"'`, or restore the old value. |
| `relation "django_cache" does not exist`                    | Run `docker compose run --rm backend python manage.py createcachetable`.                                                                                                                                                   |
| 400 Bad Request                                             | The Host header is not in `ALLOWED_HOSTS`.                                                                                                                                                                                 |
| 403 CSRF failed (admin)                                     | Add the exact origin, including any non-443 port, to `CSRF_TRUSTED_ORIGINS`.                                                                                                                                               |
| Admin login does not persist                                | Session and CSRF cookies are `Secure`. Use HTTPS, not HTTP.                                                                                                                                                                |
| Browser certificate warning                                 | Self-signed certificate. Trust it (section 5) or install a CA-issued one.                                                                                                                                                  |
| Redirect loop                                               | A TLS proxy in front of Nginx; see section 5. Or `SECURE_SSL_REDIRECT=True` without `TRUST_PROXY_SSL_HEADER=true`.                                                                                                         |
| 502 from Nginx                                              | The backend is not healthy yet or crashed: check `docker compose logs backend`. Nginx re-resolves `backend` every 10 s, so a recreated backend is picked up automatically.                                                 |
| `bind: address already in use` on 80/443                    | Set `NGINX_HTTP_PORT` and `NGINX_HTTPS_PORT` (e.g. 8080/8443), and add `:8443` to `CSRF_TRUSTED_ORIGINS`.                                                                                                                  |
| Celery tasks never run                                      | Check `docker compose logs celery_worker celery_beat`. Run `docker compose exec celery_worker celery -A config inspect ping`.                                                                                              |
| `exec /app/scripts/start-web.sh: no such file or directory` | The script was checked out with CRLF line endings. `.gitattributes` forces LF; run `git add --renormalize .` and rebuild.                                                                                                  |
| Emails not delivered                                        | Check the `EMAIL_*` values, then inspect the delivery fields on the records. Deliveries stop after five attempts (see `backend/ASYNC_OPERATIONS.md`).                                                                      |
| `Permission denied` writing under `/app` in a container     | Expected: the code is read-only for the `app` user. Only `/app/staticfiles`, `/app/media` and `/var/lib/celery/beat` are writable. Change code on the host and rebuild (`docker compose up -d --build`).                  |
| Worker log: `Connection to broker lost`                     | Redis restarted. The worker reconnects automatically, and queued tasks survive the restart (AOF).                                                                                                                         |
