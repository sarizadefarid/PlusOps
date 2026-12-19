from rest_framework.throttling import SimpleRateThrottle


class IngestionKeyThrottle(SimpleRateThrottle):
    """Throttle ingestion by the authenticated environment's active API key."""

    scope = "ingestion"

    def get_cache_key(self, request, view):
        environment = request.auth
        if environment is None:
            # Authentication failures are rejected before throttling. They
            # should also be limited at the edge by IP to avoid key-guessing.
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": str(environment.pk),
        }
