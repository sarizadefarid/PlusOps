from datetime import timedelta

from django.utils import timezone
from apps.analytics.api.serializers import AnalyticsQuerySerializer
from django.test import SimpleTestCase


class AnalyticsQuerySerializerTests(SimpleTestCase):
    def test_date_range_requires_both_bounds_and_valid_order(self):
        now = timezone.now()
        serializer = AnalyticsQuerySerializer(data={"start": now.isoformat()})
        self.assertFalse(serializer.is_valid())
        serializer = AnalyticsQuerySerializer(
            data={"start": now.isoformat(), "end": (now - timedelta(seconds=1)).isoformat()}
        )
        self.assertFalse(serializer.is_valid())

    def test_date_range_is_capped_at_366_days(self):
        now = timezone.now()
        serializer = AnalyticsQuerySerializer(
            data={"start": now.isoformat(), "end": (now + timedelta(days=367)).isoformat()}
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("date_range", serializer.errors)

    def test_valid_date_range_is_accepted(self):
        now = timezone.now()
        serializer = AnalyticsQuerySerializer(
            data={"start": now.isoformat(), "end": (now + timedelta(days=30)).isoformat()}
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
