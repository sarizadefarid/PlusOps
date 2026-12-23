"""Docker health check for the web container.

Calls /health/ on the local Gunicorn with a Host header taken from
ALLOWED_HOSTS, so production never has to allow "localhost".
"""

import os
import sys
import urllib.request


def _host():
    for host in os.environ.get("ALLOWED_HOSTS", "").split(","):
        host = host.strip().lstrip(".")
        if host and host != "*":
            return host
    return "localhost"


def main():
    request = urllib.request.Request(
        "http://127.0.0.1:8000/health/",
        headers={"Host": _host(), "X-Forwarded-Proto": "https"},
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return 0 if response.status == 200 else 1
    except Exception as exc:  # noqa: BLE001
        print(f"healthcheck failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
