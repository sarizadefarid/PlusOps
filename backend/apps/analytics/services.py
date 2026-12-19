from datetime import timedelta

from rest_framework.exceptions import ValidationError

from . import selectors

MAX_RANGE = {
    "hour": timedelta(days=31),
    "day": timedelta(days=366),
    "week": timedelta(days=365 * 3),
    "month": timedelta(days=365 * 10),
}
DEFAULT_MAX_RANGE = timedelta(days=366)


def validate_range(*, start, end, interval=None):
    if start is None or end is None:
        raise ValidationError({"date_range": "Both start and end are required."})
    if start.tzinfo is None or end.tzinfo is None:
        raise ValidationError({"date_range": "Timestamps must include a timezone."})
    if start >= end:
        raise ValidationError({"end": "Must be later than start."})
    max_range = MAX_RANGE[interval] if interval else DEFAULT_MAX_RANGE
    if end - start > max_range:
        raise ValidationError(
            {"date_range": f"Range exceeds the maximum allowed for this query."}
        )


def get_overview(**kwargs):
    if kwargs.get("start") or kwargs.get("end"):
        validate_range(start=kwargs.get("start"), end=kwargs.get("end"))
    return selectors.overview(**kwargs)


def get_timeseries(*, interval, start, end, **kwargs):
    if interval not in selectors.TRUNCATORS:
        raise ValidationError({"interval": "Use hour, day, week, or month."})
    validate_range(start=start, end=end, interval=interval)
    return selectors.timeseries(interval=interval, start=start, end=end, **kwargs)
