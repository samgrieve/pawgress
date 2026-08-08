"""Scheduled reminders: tone, targets and not sending twice."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import time_machine
from sqlalchemy import select

from app.db import get_settings
from app.jobs.reminders import send_evening_reminder, send_weekly_summary
from app.models import NotificationLog
from app.services import walks as walk_service

EVENING = datetime(2026, 7, 10, 18, 0, tzinfo=UTC)  # 19:00 BST


def sent(session, kind: str) -> list[NotificationLog]:
    session.expire_all()
    return list(session.scalars(select(NotificationLog).where(NotificationLog.kind == kind)))


def log_walk(session, household, at, minutes=30, person="Sam"):
    settings = get_settings(session)
    walk = walk_service.start_walk(
        session,
        settings,
        pet_id=household["pet"].id,
        person_id=household["people"][person].id,
        also_person_ids=[],
        started_at=at,
    ).walk
    walk_service.end_walk(session, settings, walk, ended_at=at + timedelta(minutes=minutes))
    return walk


def test_reminder_nags_when_the_dog_has_not_been_walked(session, household):
    with time_machine.travel(EVENING, tick=False):
        send_evening_reminder()

    messages = sent(session, "reminder.evening")
    assert len(messages) == 1
    assert "hasn't been walked at all today" in messages[0].body


def test_reminder_counts_partial_progress(session, household):
    with time_machine.travel(EVENING, tick=False):
        log_walk(session, household, EVENING - timedelta(hours=8))
        send_evening_reminder()

    body = sent(session, "reminder.evening")[0].body
    assert "1 walk today" in body
    assert "one more" in body


def test_reminder_is_silent_once_the_target_is_met(session, household):
    with time_machine.travel(EVENING, tick=False):
        log_walk(session, household, EVENING - timedelta(hours=9))
        log_walk(session, household, EVENING - timedelta(hours=4))
        send_evening_reminder()

    assert sent(session, "reminder.evening") == []


def test_reminder_celebrates_instead_of_nagging_during_a_walk(session, household):
    """Being nagged to walk the dog while walking the dog is how people learn
    to ignore notifications."""
    settings = get_settings(session)
    with time_machine.travel(EVENING, tick=False):
        walk_service.start_walk(
            session,
            settings,
            pet_id=household["pet"].id,
            person_id=household["people"]["Cormac"].id,
            also_person_ids=[],
            started_at=EVENING - timedelta(minutes=10),
        )
        send_evening_reminder()

    message = sent(session, "reminder.evening")[0]
    assert "out right now" in message.title
    assert "Cormac" in message.body
    assert "hasn't been walked" not in message.body


def test_reminder_does_not_send_twice_on_the_same_day(session, household):
    """A container restart in the evening must not re-nag the family."""
    with time_machine.travel(EVENING, tick=False):
        send_evening_reminder()
        send_evening_reminder()
        send_evening_reminder()

    assert len(sent(session, "reminder.evening")) == 1


def test_reminder_sends_again_the_next_day(session, household):
    with time_machine.travel(EVENING, tick=False):
        send_evening_reminder()
    with time_machine.travel(EVENING + timedelta(days=1), tick=False):
        send_evening_reminder()

    assert len(sent(session, "reminder.evening")) == 2


def test_weekly_summary_names_the_top_walker_and_feeder(session, household):
    from app.services import feeds as feed_service

    settings = get_settings(session)
    sunday = datetime(2026, 7, 12, 18, 0, tzinfo=UTC)
    with time_machine.travel(sunday, tick=False):
        log_walk(session, household, sunday - timedelta(days=2), person="Libbie")
        log_walk(session, household, sunday - timedelta(days=1), person="Libbie")
        log_walk(session, household, sunday - timedelta(hours=6), person="Sam")
        for offset in range(3):
            feed_service.log_feed(
                session,
                settings,
                pet_id=household["pet"].id,
                person_id=household["people"]["Lizzie"].id,
                occurred_at=sunday - timedelta(days=offset, hours=8),
            )
        send_weekly_summary()

    body = sent(session, "summary.weekly")[0].body
    assert "3 walks" in body
    assert "Top walker: Libbie" in body
    assert "Top feeder: Lizzie" in body


def test_weekly_summary_is_skipped_in_a_dead_week(session, household):
    with time_machine.travel(datetime(2026, 7, 12, 18, 0, tzinfo=UTC), tick=False):
        send_weekly_summary()
    assert sent(session, "summary.weekly") == []
