from django.conf import settings
from rest_framework.throttling import UserRateThrottle

DEFAULT_ALERT_CHANNEL_RATE = "30/hour"


class AlertChannelThrottle(UserRateThrottle):
    """Per-user limit on notification channel writes (SEC-08).

    Channel creation, edits and secret rotation decide where alert mail and
    webhooks go, so they are rate limited per user. Reads are not throttled.
    The rate comes from REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["alert_channel"],
    falling back to 30/hour when it is not configured.
    """

    scope = "alert_channel"

    def get_rate(self):
        rates = getattr(settings, "REST_FRAMEWORK", {}).get(
            "DEFAULT_THROTTLE_RATES", {}
        )
        return rates.get(self.scope) or DEFAULT_ALERT_CHANNEL_RATE

    def allow_request(self, request, view):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return super().allow_request(request, view)
