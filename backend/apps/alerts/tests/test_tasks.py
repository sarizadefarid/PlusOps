from datetime import timedelta
from unittest.mock import patch

from django.test import SimpleTestCase
from django.utils import timezone

from apps.alerts.tasks import _retry_countdown


class RetryCountdownTests(SimpleTestCase):
    def test_fractional_delay_rounds_up_so_retry_never_wakes_early(self):
        now = timezone.now()
        with patch("apps.alerts.tasks.timezone.now", return_value=now):
            self.assertEqual(_retry_countdown(now + timedelta(seconds=29.4)), 30)

    def test_whole_second_delay_is_kept(self):
        now = timezone.now()
        with patch("apps.alerts.tasks.timezone.now", return_value=now):
            self.assertEqual(_retry_countdown(now + timedelta(seconds=60)), 60)

    def test_missing_or_past_next_attempt_retries_after_one_second(self):
        now = timezone.now()
        with patch("apps.alerts.tasks.timezone.now", return_value=now):
            self.assertEqual(_retry_countdown(None), 1)
            self.assertEqual(_retry_countdown(now - timedelta(seconds=5)), 1)
