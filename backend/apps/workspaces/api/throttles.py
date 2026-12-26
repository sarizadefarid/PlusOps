from rest_framework.settings import api_settings
from rest_framework.throttling import UserRateThrottle

DEFAULT_INVITATION_RATE = "20/hour"


class InvitationSendThrottle(UserRateThrottle):
    """Limits how many invitation emails one user can trigger (SEC-08).

    Each invitation sends mail carrying the workspace's name to any address,
    so without a cap an authenticated user could spam or phish through us.
    Applies only to POST: listing invitations stays unthrottled. The rate is
    read when the request arrives (not when the module is imported), so a
    settings change or override_settings takes effect, and a missing
    "invitation" entry falls back to a safe default instead of crashing.
    """

    scope = "invitation"

    def allow_request(self, request, view):
        if request.method != "POST":
            return True
        return super().allow_request(request, view)

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(
            self.scope, DEFAULT_INVITATION_RATE
        )
