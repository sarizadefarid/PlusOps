"""Gunicorn settings for the containerised backend (values overridable by env)."""

import os

bind = "0.0.0.0:8000"
workers = int(os.environ.get("GUNICORN_WORKERS", "3"))
threads = int(os.environ.get("GUNICORN_THREADS", "1"))
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "60"))
graceful_timeout = int(os.environ.get("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = 5

# Recycle workers periodically to contain memory growth.
max_requests = int(os.environ.get("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = 100

# Heartbeat files on tmpfs avoid stalls on slow container filesystems.
worker_tmp_dir = "/dev/shm"
# The default control socket lives under /app, which the unprivileged runtime
# user cannot write; keep it on tmpfs as well.
control_socket = "/dev/shm/gunicorn.ctl"

# Peers whose X-Forwarded-* headers Gunicorn trusts. Django reads the scheme
# itself (TRUST_PROXY_SSL_HEADER) and the client IP via TRUSTED_PROXY_COUNT, so
# Gunicorn does not need to trust anyone by default; set e.g. the Nginx
# address or subnet only if a deployment relies on Gunicorn doing it.
forwarded_allow_ips = os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1")

accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")
