"""Period boundaries must survive daylight-saving transitions.

Europe/London has a 23-hour day (2026-03-29) and a 25-hour day (2026-10-25).
Any implementation that computes "tomorrow" by adding 24 hours miscounts on
both, dropping or double-counting an hour of walks. These tests pin that down.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from app.periods import (
    day_bounds,
    get_tz,
    local_date_of,
    local_midnight,
    meal_for,
    month_bounds,
    parse_hhmm,
    period_bounds,
    week_bounds,
)

LONDON = get_tz("Europe/London")

SPRING_FORWARD = date(2026, 3, 29)  # 01:00 GMT -> 02:00 BST, 23-hour day
FALL_BACK = date(2026, 10, 25)  # 02:00 BST -> 01:00 GMT, 25-hour day


def hours(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() / 3600


def test_normal_day_is_24_hours():
    start, end = day_bounds(date(2026, 6, 15), LONDON)
    assert hours(start, end) == 24


def test_spring_forward_day_is_23_hours():
    start, end = day_bounds(SPRING_FORWARD, LONDON)
    assert hours(start, end) == 23
    # Local midnight is still GMT, the next one is already BST.
    assert start == datetime(2026, 3, 29, 0, 0, tzinfo=UTC)
    assert end == datetime(2026, 3, 29, 23, 0, tzinfo=UTC)


def test_fall_back_day_is_25_hours():
    start, end = day_bounds(FALL_BACK, LONDON)
    assert hours(start, end) == 25
    # Starts at 00:00 BST, ends at 00:00 GMT — 25 hours apart.
    assert start == datetime(2026, 10, 24, 23, 0, tzinfo=UTC)
    assert end == datetime(2026, 10, 26, 0, 0, tzinfo=UTC)


def test_week_containing_spring_forward_is_167_hours():
    start, end = week_bounds(SPRING_FORWARD, LONDON)
    # Week starts Monday.
    assert local_date_of(start, LONDON) == date(2026, 3, 23)
    assert local_date_of(end, LONDON) == date(2026, 3, 30)
    assert hours(start, end) == 167


def test_week_containing_fall_back_is_169_hours():
    start, end = week_bounds(FALL_BACK, LONDON)
    assert local_date_of(start, LONDON) == date(2026, 10, 19)
    assert hours(start, end) == 169


def test_sunday_belongs_to_the_week_that_started_monday():
    # A walk on Sunday evening must land in the week just ending, not the next.
    sunday = date(2026, 3, 29)
    start, end = week_bounds(sunday, LONDON)
    sunday_evening = datetime(2026, 3, 29, 21, 0, tzinfo=UTC)
    assert start <= sunday_evening < end


def test_month_containing_spring_forward_loses_an_hour():
    start, end = month_bounds(date(2026, 3, 10), LONDON)
    assert hours(start, end) == 31 * 24 - 1


def test_month_bounds_roll_over_december():
    start, end = month_bounds(date(2026, 12, 20), LONDON)
    assert local_date_of(start, LONDON) == date(2026, 12, 1)
    assert local_date_of(end, LONDON) == date(2027, 1, 1)


def test_midnight_that_does_not_exist_uses_first_real_instant():
    # America/Santiago springs forward at 00:00 on 2026-09-06, so that date has
    # no midnight at all. The day has to start at 01:00 local.
    santiago = get_tz("America/Santiago")
    start = local_midnight(date(2026, 9, 6), santiago)
    assert start.astimezone(santiago).hour == 1
    assert start.astimezone(santiago).date() == date(2026, 9, 6)


def test_ambiguous_midnight_uses_the_earlier_occurrence():
    # America/Havana falls back at 01:00 on 2026-11-01, so local midnight
    # happens twice. The day genuinely started at the first one.
    havana = get_tz("America/Havana")
    start, end = day_bounds(date(2026, 11, 1), havana)
    assert start == datetime(2026, 11, 1, 4, 0, tzinfo=UTC)
    assert hours(start, end) == 25


@pytest.mark.parametrize(
    ("utc_time", "expected"),
    [
        # Winter (GMT): local == UTC.
        (datetime(2026, 1, 10, 7, 30, tzinfo=UTC), "morning"),
        (datetime(2026, 1, 10, 13, 59, tzinfo=UTC), "morning"),
        (datetime(2026, 1, 10, 14, 0, tzinfo=UTC), "evening"),
        # Summer (BST): 13:30 UTC is 14:30 local, which is an evening feed.
        # Classifying on the UTC hour would call this morning — the bug this
        # parametrisation exists to catch.
        (datetime(2026, 7, 10, 13, 30, tzinfo=UTC), "evening"),
        (datetime(2026, 7, 10, 12, 30, tzinfo=UTC), "morning"),
    ],
)
def test_meal_classification_uses_local_time(utc_time: datetime, expected: str):
    assert meal_for(utc_time, LONDON, cutoff_hour=14) == expected


def test_period_bounds_all_is_unbounded():
    assert period_bounds("all", LONDON) == (None, None)


def test_period_bounds_rejects_nonsense():
    with pytest.raises(ValueError):
        period_bounds("fortnight", LONDON)


def test_late_evening_walk_belongs_to_that_local_day():
    # 23:55 BST is 22:55 UTC — still "today" locally, and the streak depends
    # on it being counted that way.
    instant = datetime(2026, 7, 10, 22, 55, tzinfo=UTC)
    assert local_date_of(instant, LONDON) == date(2026, 7, 10)
    start, end = day_bounds(date(2026, 7, 10), LONDON)
    assert start <= instant < end


def test_naive_datetimes_are_rejected():
    with pytest.raises(ValueError):
        local_date_of(datetime(2026, 7, 10, 12, 0), LONDON)


def test_parse_hhmm():
    assert parse_hhmm("07:05").hour == 7
    assert parse_hhmm("07:05").minute == 5
    with pytest.raises(ValueError):
        parse_hhmm("half past seven")


def test_consecutive_days_tile_without_gaps_or_overlaps():
    # Every instant across the transition weekend belongs to exactly one day.
    day = date(2026, 10, 24)
    cursor = local_midnight(day, LONDON)
    for _ in range(3):
        start, end = day_bounds(day, LONDON)
        assert start == cursor
        cursor = end
        day += timedelta(days=1)
