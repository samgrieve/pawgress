"""The bits other systems depend on.

`/api/status` is polled by Home Assistant REST sensors and the confirm link is
tapped from a push notification, so both have to keep working regardless of
whether the household has turned the password on.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import time_machine

from app.db import get_settings
from app.jobs.walk_watchdog import run_walk_watchdog
from app.models import Walk
from app.services import walks as walk_service

START = datetime(2026, 7, 10, 9, 0, tzinfo=UTC)

#: Keys Home Assistant templates read. Renaming any of these silently breaks
#: someone's dashboard, so they are pinned here deliberately.
STATUS_CONTRACT = {
    "walk_in_progress",
    "walkers_out",
    "walks_today",
    "walk_minutes_today",
    "feeds_today",
    "fed_morning",
    "fed_evening",
    "streak_days",
    "daily_walk_target",
    "current_walk",
    "household_name",
    "timezone",
    "local_time",
    "setup_complete",
    # Added in 0.2 alongside potty and health logging.
    "last_potty",
    "potty_today",
    "accidents_today",
    "latest_weight",
    "weight_unit",
    "open_health_notes",
}


def test_status_exposes_the_documented_keys(client, household):
    body = client.get("/api/status").json()
    missing = STATUS_CONTRACT - set(body)
    assert not missing, f"/api/status lost keys Home Assistant depends on: {missing}"


def test_status_reflects_a_walk_in_progress(client, household):
    people = household["people"]
    client.post(
        "/api/walks/start",
        json={"person_id": people["Sam"].id, "also_person_ids": [people["Lizzie"].id]},
    )
    body = client.get("/api/status").json()
    assert body["walk_in_progress"] is True
    assert set(body["walkers_out"]) == {"Sam", "Lizzie"}
    assert body["current_walk"]["in_progress"] is True


def test_confirm_link_works_without_logging_in(client, session, household):
    """Tapped from a push notification on a phone that has never logged in."""
    settings = get_settings(session)
    with time_machine.travel(START, tick=False) as traveller:
        walk = walk_service.start_walk(
            session,
            settings,
            pet_id=household["pet"].id,
            person_id=household["people"]["Sam"].id,
            also_person_ids=[],
            started_at=START,
        ).walk
        traveller.move_to(START + timedelta(minutes=91))
        run_walk_watchdog()
        checkin = walk_service.open_checkin(session, walk.id)
        assert checkin is not None

        # Turn the password on, then confirm with no session cookie at all.
        client.post("/api/auth/password", json={"password": "biscuits"})
        client.cookies.clear()
        assert client.get("/api/people").status_code == 401

        response = client.post(f"/api/walks/confirm/{checkin.confirm_token}")
        assert response.status_code == 200

        # And the walk survives the deadline that would otherwise close it.
        traveller.move_to(START + timedelta(minutes=125))
        run_walk_watchdog()

    session.expire_all()
    assert session.get(Walk, walk.id).ended_at is None


def test_confirm_rejects_a_bogus_token(client, household):
    assert client.post("/api/walks/confirm/not-a-real-token").status_code == 404


def test_confirm_is_refused_once_the_walk_has_ended(client, session, household):
    settings = get_settings(session)
    with time_machine.travel(START, tick=False) as traveller:
        walk = walk_service.start_walk(
            session,
            settings,
            pet_id=household["pet"].id,
            person_id=household["people"]["Sam"].id,
            also_person_ids=[],
            started_at=START,
        ).walk
        traveller.move_to(START + timedelta(minutes=91))
        run_walk_watchdog()
        token = walk_service.open_checkin(session, walk.id).confirm_token

        session.expire_all()
        walk_service.end_walk(
            session, settings, session.get(Walk, walk.id), ended_at=START + timedelta(minutes=95)
        )

    assert client.post(f"/api/walks/confirm/{token}").status_code == 409
