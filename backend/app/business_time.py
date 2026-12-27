"""Business-time arithmetic: Monday to Friday, 24-hour days, Asia/Kolkata.

Public holidays are deliberately out of scope for the MVP. Every function takes and returns
timezone-aware datetimes, so callers can stay in UTC.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
REVIEW_TARGET_BUSINESS_DAYS = 2
_DAY = timedelta(days=1)


def _require_aware(value: datetime) -> None:
    if value.tzinfo is None:
        raise ValueError("business time needs a timezone-aware datetime")


def midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=IST)


def is_business_day(day: date) -> bool:
    return day.weekday() < 5


def _roll_forward(value: datetime) -> datetime:
    """Move a weekend instant to Monday 00:00 IST; leave weekdays alone."""
    local = value.astimezone(IST)
    while not is_business_day(local.date()):
        local = midnight(local.date() + _DAY)
    return local


def add_business_time(start: datetime, amount: timedelta) -> datetime:
    """The last instant at which exactly `amount` of business time has passed since `start`."""
    _require_aware(start)
    cursor = _roll_forward(start)
    remaining = amount
    while remaining > timedelta(0):
        next_midnight = midnight(cursor.date() + _DAY)
        available = next_midnight - cursor
        if remaining < available:
            return cursor + remaining
        remaining -= available
        cursor = _roll_forward(next_midnight)
    return cursor


def business_time_between(start: datetime, end: datetime) -> timedelta:
    """Elapsed business time. Weekend hours count as zero."""
    _require_aware(start)
    _require_aware(end)
    if end <= start:
        return timedelta(0)
    cursor, stop = start.astimezone(IST), end.astimezone(IST)
    total = timedelta(0)
    while cursor < stop:
        segment_end = min(midnight(cursor.date() + _DAY), stop)
        if is_business_day(cursor.date()):
            total += segment_end - cursor
        cursor = segment_end
    return total


def business_hours_between(start: datetime, end: datetime) -> float:
    return business_time_between(start, end).total_seconds() / 3600


def review_due_at(queue_entered_at: datetime) -> datetime:
    """A review is overdue strictly after this instant."""
    return add_business_time(queue_entered_at, timedelta(days=REVIEW_TARGET_BUSINESS_DAYS))


def day_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """Half-open [start 00:00, day after end 00:00) in IST for an inclusive date range."""
    return midnight(start), midnight(end + _DAY)
