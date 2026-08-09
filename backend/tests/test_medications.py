"""Medications, the dose log, and reminder skip-if-already-given logic."""

from __future__ import annotations

from datetime import UTC, datetime

import time_machine
from sqlalchemy import select

from app.jobs.medication_reminders import check_medication_doses
from app.models import NotificationLog

NOW = datetime(2026, 7, 10, 9, 0, tzinfo=UTC)


def _create(client, **extra):
    payload = {"name": "Apoquel", "dosage": "16mg", "schedule_times": ["08:00", "20:00"], **extra}
    return client.post("/api/medications", json=payload)


def test_a_medication_needs_a_name(client, household):
    assert client.post("/api/medications", json={"name": ""}).status_code == 422


def test_creating_a_medication_defaults_start_date_to_today(client, household):
    with time_machine.travel(NOW, tick=False):
        body = _create(client).json()

    assert body["start_date"] == "2026-07-10"
    assert body["end_date"] is None
    assert body["schedule_times"] == ["08:00", "20:00"]
    assert body["pet_name"] == "Bruce"
    assert body["is_active"] is True


def test_schedule_times_are_normalised(client, household):
    body = _create(client, schedule_times=["8:0", "20:00"]).json()
    assert body["schedule_times"] == ["08:00", "20:00"]


def test_ending_and_reopening_a_medication(client, household):
    med = _create(client).json()

    ended = client.patch(f"/api/medications/{med['id']}", json={"end_date": "2026-07-20"}).json()
    assert ended["end_date"] == "2026-07-20"

    reopened = client.patch(f"/api/medications/{med['id']}", json={"reopen": True}).json()
    assert reopened["end_date"] is None


def test_inactive_medications_are_hidden_unless_asked_for(client, household):
    med = _create(client).json()
    client.patch(f"/api/medications/{med['id']}", json={"is_active": False})

    assert client.get("/api/medications").json() == []
    all_meds = client.get("/api/medications?include_inactive=true").json()
    assert len(all_meds) == 1


def test_logging_and_listing_doses(client, household):
    med = _create(client).json()
    sam = household["people"]["Sam"].id

    with time_machine.travel(NOW, tick=False):
        dose = client.post(
            f"/api/medications/{med['id']}/doses", json={"person_id": sam, "note": "with breakfast"}
        ).json()

    assert dose["status"] == "given"
    assert dose["person_name"] == "Sam"
    assert dose["medication_name"] == "Apoquel"

    doses = client.get(f"/api/medications/{med['id']}/doses").json()
    assert len(doses) == 1
    assert doses[0]["id"] == dose["id"]


def test_a_dose_can_be_edited_and_deleted(client, household):
    med = _create(client).json()
    dose = client.post(f"/api/medications/{med['id']}/doses", json={"status": "skipped"}).json()

    updated = client.patch(f"/api/medications/doses/{dose['id']}", json={"status": "given"}).json()
    assert updated["status"] == "given"
    assert updated["edited_at"] is not None

    assert client.delete(f"/api/medications/doses/{dose['id']}").status_code == 204
    assert client.get(f"/api/medications/{med['id']}/doses").json() == []


def test_deleting_a_medication_removes_its_doses(client, household):
    med = _create(client).json()
    client.post(f"/api/medications/{med['id']}/doses", json={})

    assert client.delete(f"/api/medications/{med['id']}").status_code == 204
    assert client.get("/api/medications?include_inactive=true").json() == []


# --------------------------------------------------------------------------
# Reminders
# --------------------------------------------------------------------------


def sent(session, kind: str = "reminder.medication") -> list[NotificationLog]:
    session.expire_all()
    return list(session.scalars(select(NotificationLog).where(NotificationLog.kind == kind)))


def test_reminder_fires_after_the_scheduled_time_passes(client, session, household):
    _create(client, schedule_times=["08:00"], start_date="2026-07-01")

    # Household timezone is Europe/London; in July that's BST (UTC+1), so
    # 08:00 local is 07:00 UTC.
    with time_machine.travel(datetime(2026, 7, 10, 7, 10, tzinfo=UTC), tick=False):
        check_medication_doses()

    assert len(sent(session)) == 1
    assert "08:00 dose" in sent(session)[0].title


def test_reminder_is_silent_before_the_scheduled_time(client, session, household):
    _create(client, schedule_times=["08:00"], start_date="2026-07-01")

    with time_machine.travel(datetime(2026, 7, 10, 6, 0, tzinfo=UTC), tick=False):
        check_medication_doses()

    assert sent(session) == []


def test_reminder_stops_once_the_dose_is_logged(client, session, household):
    med = _create(client, schedule_times=["08:00"], start_date="2026-07-01").json()

    with time_machine.travel(datetime(2026, 7, 10, 7, 10, tzinfo=UTC), tick=False):
        client.post(f"/api/medications/{med['id']}/doses", json={})
        check_medication_doses()

    assert sent(session) == []


def test_reminder_does_not_fire_long_after_the_window(client, session, household):
    _create(client, schedule_times=["08:00"], start_date="2026-07-01")

    # Window is 2 hours; four hours late is treated as simply missed, not nagged.
    with time_machine.travel(datetime(2026, 7, 10, 11, 0, tzinfo=UTC), tick=False):
        check_medication_doses()

    assert sent(session) == []


def test_reminder_ignores_an_inactive_medication(client, session, household):
    med = _create(client, schedule_times=["08:00"], start_date="2026-07-01").json()
    client.patch(f"/api/medications/{med['id']}", json={"is_active": False})

    with time_machine.travel(datetime(2026, 7, 10, 7, 10, tzinfo=UTC), tick=False):
        check_medication_doses()

    assert sent(session) == []
