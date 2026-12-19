import re


REDACTED = "[REDACTED]"
SENSITIVE_KEYS = {
    "accesskey",
    "apikey",
    "authorization",
    "clientsecret",
    "cookie",
    "credential",
    "credentials",
    "password",
    "passwd",
    "privatekey",
    "refreshkey",
    "secret",
    "token",
}
BEARER_VALUE = re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9._~+/-]+=*")
INLINE_SECRET = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|access[_-]?key)"
    r"(\s*[=:]\s*)[^\s,;&]+"
)


def _sensitive_key(key):
    normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
    return normalized in SENSITIVE_KEYS or normalized.endswith(
        ("password", "passwd", "secret", "token", "apikey", "accesskey", "privatekey")
    )


def _redact_string(value):
    value = BEARER_VALUE.sub(rf"\1{REDACTED}", value)
    return INLINE_SECRET.sub(rf"\1\2{REDACTED}", value)


def redact_json(value):
    """Return a JSON-shaped copy with secret-bearing fields and strings removed."""
    if isinstance(value, dict):
        return {
            key: REDACTED if _sensitive_key(key) else redact_json(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_json(item) for item in value]
    if isinstance(value, str):
        return _redact_string(value)
    return value
