from datetime import UTC, datetime, timedelta

import pytest

from app.business_time import (
    IST,
    add_business_time,
    business_hours_between,
    day_bounds,
    review_due_at,
)
from tests.conftest import ist

# November 2026: 16 Mon, 17 Tue, 18 Wed, 19 Thu, 20 Fri, 21 Sat, 22 Sun, 23 Mon.


@pytest.mark.parametrize(
    ("entered", "due"),
    [
        (ist(11, 16, 11), ist(11, 18, 11)),  # midweek
        (ist(11, 20, 15), ist(11, 24, 15)),  # Friday skips the weekend
        (ist(11, 21, 9), ist(11, 25, 0)),  # Saturday starts counting on Monday 00:00
        (ist(11, 22, 23, 59), ist(11, 25, 0)),  # and so does Sunday night
        (ist(11, 19, 0), ist(11, 23, 0)),  # ends at Friday midnight, so due as Monday starts
    ],
)
def test_review_due_date(entered, due):
    assert review_due_at(entered) == due


def test_threshold_is_exclusive():
    entered = ist(11, 16, 11)
    due = review_due_at(entered)
    assert business_hours_between(entered, due) == 48
    assert not due > due  # exactly on the threshold is still on time
    assert business_hours_between(entered, due + timedelta(minutes=1)) > 48


def test_weekend_hours_do_not_count():
    assert business_hours_between(ist(11, 21, 0), ist(11, 23, 0)) == 0
    assert business_hours_between(ist(11, 20, 23), ist(11, 23, 1)) == 2


def test_weekend_is_decided_in_india_not_utc():
    # Friday 19:00 UTC is already Saturday 00:30 in India.
    friday_utc = datetime(2026, 11, 20, 19, 0, tzinfo=UTC)
    assert review_due_at(friday_utc) == ist(11, 25, 0)
    # Sunday 18:30 UTC is Monday 00:00 in India, so the clock is running.
    sunday_utc = datetime(2026, 11, 22, 18, 30, tzinfo=UTC)
    assert business_hours_between(sunday_utc, sunday_utc + timedelta(hours=1)) == 1


def test_add_and_between_agree_for_every_hour_of_two_weeks():
    start = ist(11, 9, 0)
    for hour in range(14 * 24):
        entered = start + timedelta(hours=hour, minutes=17)
        due = add_business_time(entered, timedelta(hours=48))
        assert business_hours_between(entered, due) == pytest.approx(48)
        assert business_hours_between(entered, due + timedelta(minutes=1)) > 48


def test_day_bounds_cover_whole_india_days():
    lower, upper = day_bounds(ist(11, 1).date(), ist(11, 2).date())
    assert lower.astimezone(UTC) == datetime(2026, 10, 31, 18, 30, tzinfo=UTC)
    assert upper - lower == timedelta(days=2)
    assert lower.tzinfo is IST


def test_naive_datetimes_are_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        review_due_at(datetime(2026, 11, 16))
