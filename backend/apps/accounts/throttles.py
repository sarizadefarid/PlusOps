"""Rate limits for the anonymous account endpoints.

DRF's AnonRateThrottle skips every request that carries valid credentials, so a
caller holding any access token could bypass it (audit finding SEC-02). These
throttles always count, whether the request is authenticated or not:

* ``ClientIPThrottle`` subclasses count per client IP (``get_ident`` honours
  ``NUM_PROXIES``, so a spoofed X-Forwarded-For cannot dodge them);
* ``EmailThrottle`` subclasses count per target email address, so one account
  cannot be brute-forced or mail-bombed from many IPs.
"""

from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle


class SettingsRateMixin:
    """Read the rate from the current settings on every instantiation.

    DRF binds THROTTLE_RATES once at import time; reading api_settings here
    keeps override_settings and environment-specific settings effective, and
    falls back to `default_rate` when a deployment does not set the scope.
    """

    default_rate = None

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope, self.default_rate)


class ClientIPThrottle(SettingsRateMixin, SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class EmailThrottle(SettingsRateMixin, SimpleRateThrottle):
    def get_cache_key(self, request, view):
        email = request.data.get("email") if hasattr(request.data, "get") else None
        if not isinstance(email, str) or not email.strip():
            return None  # The serializer rejects the request anyway.
        return self.cache_format % {
            "scope": self.scope,
            "ident": email.strip().lower()[:254],
        }


class LoginThrottle(ClientIPThrottle):
    scope = "login"
    default_rate = "5/minute"


class LoginEmailThrottle(EmailThrottle):
    scope = "login_email"
    default_rate = "20/hour"


class SensitiveThrottle(ClientIPThrottle):
    scope = "sensitive"
    default_rate = "5/hour"


class SensitiveEmailThrottle(EmailThrottle):
    scope = "sensitive_email"
    default_rate = "5/hour"


class TokenRefreshThrottle(ClientIPThrottle):
    scope = "token_refresh"
    default_rate = "60/minute"


class PasswordChangeThrottle(SettingsRateMixin, UserRateThrottle):
    scope = "password_change"
    default_rate = "10/hour"
