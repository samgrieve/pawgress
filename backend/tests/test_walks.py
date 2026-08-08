"""Walk rules: attribution, records and the missed-end watchdog.

These are the failure modes the Home Assistant version actually hit, so they
get tests rather than trust.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import time_machine

from app.db import get_settings
from app.jobs.walk_watchdog import run_walk_watchdog
from app.models import Walk
from app.periods import get_tz, period_bounds
from app.services import stats
from app.services import walks as walk_service

LONDON = get_tz("Europe/London")
START = datetime(2026, 7, 10, 9, 0, tzinfo=UTC)


def start_walk(session, household, primary="Sam", others=(), at=START):
    people = household["people"]
    return walk_service.start_walk(
        session,
        household["settings"],
        pet_id=household["pet"].id,
        person_id=people[primary].id,
        also_person_ids=[people[name].id for name in others],
        started_at=at,
    ).walk


def test_every_walker_gets_credit(session, household):
    """The bug that started this: only the primary walker was credited."""
    walk = start_walk(session, household, "Sam", ["Libbie", "Cormac"])
    walk_service.end_walk(
        session, household["settings"], walk, ended_at=START + timedelta(minutes=45)
    )

    rows = stats.per_person(session, household["pet"].id, None, None)
    per_person = {row.name: row for row in rows}
    for name in ("Sam", "Libbie", "Cormac"):
        assert per_person[name].walks == 1, f"{name} should be credited with the walk"
        assert per_person[name].walk_minutes == 45
    assert per_person["Lizzie"].walks == 0


def test_walk_counted_once_in_totals_despite_multiple_walkers(session, household):
    walk = start_walk(session, household, "Sam", ["Libbie"])
    walk_service.end_walk(
        session, household["settings"], walk, ended_at=START + timedelta(minutes=30)
    )
    totals = stats.totals(session, household["pet"].id, None, None)
    assert totals.walks == 1
    assert totals.walk_minutes == 30


def test_unended_walk_is_auto_closed_as_an_estimate(session, household):
    """No confirmation for 90 + 30 minutes: close it at the estimate."""
    settings = get_settings(session)
    with time_machine.travel(START, tick=False) as traveller:
        walk = start_walk(session, household, "Sam", at=START)

        # Nothing happens before the check-in threshold.
        traveller.move_to(START + timedelta(minutes=89))
        run_walk_watchdog()
        session.expire_all()
        assert session.get(Walk, walk.id).ended_at is None

        # 90 minutes: the family is asked whether the dog is still out.
        traveller.move_to(START + timedelta(minutes=91))
        run_walk_watchdog()
        session.expire_all()
        assert session.get(Walk, walk.id).ended_at is None
        assert walk_service.open_checkin(session, walk.id) is not None

        # Nobody answers within the grace period, so it is closed at 20 minutes
        # rather than the ~2 hours actually elapsed.
        traveller.move_to(START + timedelta(minutes=125))
        run_walk_watchdog()
        session.expire_all()

    closed = session.get(Walk, walk.id)
    assert closed.ended_at is not None
    assert closed.duration_seconds == settings.walk_estimated_duration_mins * 60
    assert closed.is_estimated is True
    assert closed.counts_for_records is False


def test_estimated_walk_cannot_set_a_record(session, household):
    """An auto-closed walk must never appear on the leaderboard."""
    settings = get_settings(session)
    settings.walk_estimated_duration_mins = 200  # absurd, to make the point
    session.commit()

    real = start_walk(session, household, "Libbie", at=START)
    walk_service.end_walk(session, settings, real, ended_at=START + timedelta(minutes=40))

    later = START + timedelta(hours=5)
    with time_machine.travel(later, tick=False) as traveller:
        start_walk(session, household, "Sam", at=later)
        traveller.move_to(later + timedelta(minutes=91))
        run_walk_watchdog()
        traveller.move_to(later + timedelta(minutes=125))
        run_walk_watchdog()

    record = stats.longest_walk(session, household["pet"].id, None, None)
    assert record.duration_mins == 40
    assert record.holders == ["Libbie"]


def test_confirmed_long_walk_records_its_real_duration(session, household):
    """Confirmed twice, genuinely out for 2h30 — that is a real walk."""
    settings = get_settings(session)
    with time_machine.travel(START, tick=False) as traveller:
        walk = start_walk(session, household, "Cormac", at=START)

        traveller.move_to(START + timedelta(minutes=91))
        run_walk_watchdog()
        first = walk_service.open_checkin(session, walk.id)
        assert first is not None
        walk_service.confirm_checkin(session, settings, first.confirm_token)

        # An hour later it asks again, and is confirmed again.
        traveller.move_to(START + timedelta(minutes=152))
        run_walk_watchdog()
        second = walk_service.open_checkin(session, walk.id)
        assert second is not None, "should re-prompt after the repeat interval"
        walk_service.confirm_checkin(session, settings, second.confirm_token)

        # They get home and tap to end it.
        ended = START + timedelta(minutes=150)
        traveller.move_to(ended)
        session.expire_all()
        walk_service.end_walk(session, settings, session.get(Walk, walk.id), ended_at=ended)

    finished = session.get(Walk, walk.id)
    assert finished.duration_seconds == 150 * 60
    assert finished.is_estimated is False
    assert finished.counts_for_records is True

    record = stats.longest_walk(session, household["pet"].id, None, None)
    assert record.duration_mins == 150
    assert record.holders == ["Cormac"]


def test_confirming_prevents_auto_close(session, household):
    settings = get_settings(session)
    with time_machine.travel(START, tick=False) as traveller:
        walk = start_walk(session, household, "Sam", at=START)
        traveller.move_to(START + timedelta(minutes=91))
        run_walk_watchdog()
        checkin = walk_service.open_checkin(session, walk.id)
        walk_service.confirm_checkin(session, settings, checkin.confirm_token)

        # Past the point where an unconfirmed walk would have been closed.
        traveller.move_to(START + timedelta(minutes=125))
        run_walk_watchdog()
        session.expire_all()

    assert session.get(Walk, walk.id).ended_at is None


def test_correcting_an_estimate_restores_record_eligibility(session, household):
    """History editing has to be able to undo a bad auto-close."""
    with time_machine.travel(START, tick=False) as traveller:
        walk = start_walk(session, household, "Lizzie", at=START)
        traveller.move_to(START + timedelta(minutes=91))
        run_walk_watchdog()
        traveller.move_to(START + timedelta(minutes=125))
        run_walk_watchdog()

    session.expire_all()
    walk_service.update_walk(
        session,
        session.get(Walk, walk.id),
        {"ended_at": START + timedelta(minutes=95), "is_estimated": False},
    )

    corrected = session.get(Walk, walk.id)
    assert corrected.counts_for_records is True
    record = stats.longest_walk(session, household["pet"].id, None, None)
    assert record.duration_mins == 95
    assert record.holders == ["Lizzie"]


def test_only_one_walk_at_a_time(session, household):
    from fastapi import HTTPException

    start_walk(session, household, "Sam")
    try:
        start_walk(session, household, "Libbie")
    except HTTPException as exc:
        assert exc.status_code == 409
    else:
        raise AssertionError("a second concurrent walk should be rejected")


def test_walk_in_progress_counts_towards_today(session, household):
    """The evening reminder depends on this: out right now means walked today."""
    with time_machine.travel(START, tick=False):
        start_walk(session, household, "Sam", at=START)
        day_start, day_end = period_bounds("today", LONDON)
        assert stats.count_walks(session, household["pet"].id, day_start, day_end) == 1
        # ...but contributes no minutes until it finishes.
        assert stats.walk_minutes(session, household["pet"].id, day_start, day_end) == 0
