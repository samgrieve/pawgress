"""Streaks and period aggregation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import time_machine

from app.models import Walk, WalkParticipant
from app.periods import get_tz
from app.services import stats

LONDON = get_tz("Europe/London")


def add_walk(session, household, when: datetime, minutes: int = 30, person: str = "Sam") -> Walk:
    walk = Walk(
        pet_id=household["pet"].id,
        started_at=when,
        ended_at=when + timedelta(minutes=minutes),
        duration_seconds=minutes * 60,
    )
    session.add(walk)
    session.flush()
    session.add(
        WalkParticipant(walk_id=walk.id, person_id=household["people"][person].id, is_primary=True)
    )
    session.commit()
    return walk


def test_streak_counts_consecutive_days(session, household):
    now = datetime(2026, 7, 10, 18, 0, tzinfo=UTC)
    for days_ago in range(4):
        add_walk(session, household, now - timedelta(days=days_ago))
    assert stats.current_streak(session, household["pet"].id, LONDON, now) == 4


def test_streak_breaks_on_a_missed_day(session, household):
    now = datetime(2026, 7, 10, 18, 0, tzinfo=UTC)
    add_walk(session, household, now)
    add_walk(session, household, now - timedelta(days=1))
    # Nothing on day 2.
    add_walk(session, household, now - timedelta(days=3))
    assert stats.current_streak(session, household["pet"].id, LONDON, now) == 2


def test_streak_survives_a_day_not_yet_walked(session, household):
    """At 9am with no walk yet, yesterday's streak still stands."""
    yesterday_evening = datetime(2026, 7, 9, 18, 0, tzinfo=UTC)
    add_walk(session, household, yesterday_evening)
    add_walk(session, household, yesterday_evening - timedelta(days=1))

    this_morning = datetime(2026, 7, 10, 8, 0, tzinfo=UTC)
    assert stats.current_streak(session, household["pet"].id, LONDON, this_morning) == 2


def test_streak_includes_a_late_night_walk_on_the_right_day(session, household):
    """23:55 BST is 22:55 UTC — still today locally."""
    late = datetime(2026, 7, 10, 22, 55, tzinfo=UTC)
    add_walk(session, household, late, minutes=15)
    now = datetime(2026, 7, 10, 23, 30, tzinfo=UTC)
    assert stats.current_streak(session, household["pet"].id, LONDON, now) == 1


def test_streak_is_zero_with_no_walks(session, household):
    now = datetime(2026, 7, 10, 18, 0, tzinfo=UTC)
    assert stats.current_streak(session, household["pet"].id, LONDON, now) == 0


def test_period_totals_respect_local_day_boundaries(session, household):
    """A walk at 00:30 BST belongs to that day, not the previous UTC one."""
    with time_machine.travel(datetime(2026, 7, 10, 12, 0, tzinfo=UTC), tick=False):
        add_walk(session, household, datetime(2026, 7, 9, 23, 30, tzinfo=UTC), minutes=20)
        payload = stats.period_stats(session, household["pet"].id, "today", LONDON)

    # 23:30 UTC on the 9th is 00:30 BST on the 10th — today.
    assert payload["totals"].walks == 1
    assert payload["totals"].walk_minutes == 20


def test_leaderboard_is_ordered_by_walks_then_minutes(session, household):
    now = datetime(2026, 7, 10, 9, 0, tzinfo=UTC)
    add_walk(session, household, now, minutes=20, person="Sam")
    add_walk(session, household, now + timedelta(hours=2), minutes=20, person="Sam")
    add_walk(session, household, now + timedelta(hours=4), minutes=90, person="Libbie")

    leaderboard = stats.per_person(session, household["pet"].id, None, None)
    assert [row.name for row in leaderboard[:2]] == ["Sam", "Libbie"]
    assert leaderboard[0].walks == 2
    assert leaderboard[1].walk_minutes == 90
