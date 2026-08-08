"""HTTP surface: setup, logging, status and the password gate."""

from __future__ import annotations

from datetime import UTC, datetime

import time_machine

from app.db import get_settings


def test_setup_wizard_configures_the_household(client, session):
    response = client.post(
        "/api/setup",
        json={
            "household_name": "The Grieves",
            "timezone": "Europe/London",
            "pets": [{"name": "Bruce", "species": "dog", "emoji": "🐶"}],
            "people": [{"name": "Sam"}, {"name": "Libbie"}],
            "seed_milestones": False,
        },
    )
    assert response.status_code == 200
    assert response.json()["setup_complete"] is True

    people = client.get("/api/people").json()
    assert [person["name"] for person in people] == ["Sam", "Libbie"]


def test_setup_refuses_to_run_twice(client, session):
    payload = {
        "household_name": "The Grieves",
        "timezone": "Europe/London",
        "pets": [{"name": "Bruce"}],
        "people": [{"name": "Sam"}],
        "seed_milestones": False,
    }
    assert client.post("/api/setup", json=payload).status_code == 200
    assert client.post("/api/setup", json=payload).status_code == 409


def test_setup_rejects_an_unknown_timezone(client, session):
    response = client.post(
        "/api/setup",
        json={
            "household_name": "X",
            "timezone": "Mars/Olympus_Mons",
            "pets": [{"name": "Bruce"}],
            "people": [{"name": "Sam"}],
        },
    )
    assert response.status_code == 422


def test_feed_is_classified_by_local_time_not_utc(client, household):
    """13:30 UTC in July is 14:30 BST — an evening feed."""
    sam = household["people"]["Sam"].id
    with time_machine.travel(datetime(2026, 7, 10, 13, 30, tzinfo=UTC), tick=False):
        response = client.post("/api/feeds", json={"person_id": sam, "source": "kiosk"})
    assert response.status_code == 201
    assert response.json()["meal"] == "evening"

    with time_machine.travel(datetime(2026, 1, 10, 13, 30, tzinfo=UTC), tick=False):
        winter = client.post("/api/feeds", json={"person_id": sam, "source": "kiosk"})
    assert winter.json()["meal"] == "morning"


def test_second_feed_in_a_period_needs_confirmation(client, household):
    sam = household["people"]["Sam"].id
    libbie = household["people"]["Libbie"].id
    with time_machine.travel(datetime(2026, 7, 10, 7, 0, tzinfo=UTC), tick=False):
        first = client.post("/api/feeds", json={"person_id": sam, "source": "kiosk"})
        assert first.status_code == 201

        again = client.post("/api/feeds", json={"person_id": libbie, "source": "kiosk"})
        assert again.status_code == 409
        assert "Sam" in again.json()["detail"]

        confirmed = client.post(
            "/api/feeds", json={"person_id": libbie, "source": "kiosk", "confirm": True}
        )
        assert confirmed.status_code == 201
        assert confirmed.json()["meal"] == "morning"


def test_walk_start_and_end_round_trip(client, household):
    people = household["people"]
    started = client.post(
        "/api/walks/start",
        json={
            "person_id": people["Sam"].id,
            "also_person_ids": [people["Cormac"].id],
            "source": "kiosk",
        },
    )
    assert started.status_code == 201
    body = started.json()
    assert body["in_progress"] is True
    assert [walker["name"] for walker in body["walkers"]] == ["Sam", "Cormac"]

    status = client.get("/api/status").json()
    assert status["walk_in_progress"] is True
    assert status["walkers_out"] == ["Sam", "Cormac"]
    assert status["walks_today"] == 1

    ended = client.post("/api/walks/end", json={})
    assert ended.status_code == 200
    assert ended.json()["in_progress"] is False

    assert client.post("/api/walks/end", json={}).status_code == 404


def test_status_is_serviceable_before_setup(client, session):
    """A fresh install must not 500 the kiosk before anything is configured."""
    response = client.get("/api/status")
    assert response.status_code == 200
    body = response.json()
    assert body["setup_complete"] is False
    assert body["pets"] == []


def test_history_edit_backfills_a_missed_feed(client, household):
    sam = household["people"]["Sam"].id
    created = client.post(
        "/api/feeds",
        json={
            "person_id": sam,
            "occurred_at": "2026-07-08T07:30:00+00:00",
            "source": "manual",
        },
    ).json()
    assert created["meal"] == "morning"

    updated = client.patch(
        f"/api/feeds/{created['id']}",
        json={"occurred_at": "2026-07-08T18:30:00+00:00"},
    ).json()
    assert updated["meal"] == "evening", "moving a feed re-derives which meal it was"
    assert updated["edited_at"] is not None


def test_manual_walk_can_be_backfilled(client, household):
    people = household["people"]
    response = client.post(
        "/api/walks/manual",
        json={
            "person_id": people["Lizzie"].id,
            "started_at": "2026-07-08T07:00:00+00:00",
            "ended_at": "2026-07-08T07:50:00+00:00",
        },
    )
    assert response.status_code == 201
    assert response.json()["duration_mins"] == 50


def test_manual_walk_rejects_backwards_times(client, household):
    response = client.post(
        "/api/walks/manual",
        json={
            "person_id": household["people"]["Sam"].id,
            "started_at": "2026-07-08T08:00:00+00:00",
            "ended_at": "2026-07-08T07:00:00+00:00",
        },
    )
    assert response.status_code == 400


def test_password_gate_is_off_by_default(client, household):
    assert client.get("/api/people").status_code == 200
    assert client.get("/api/auth/state").json()["password_required"] is False


def test_password_gate_blocks_and_then_admits(client, household, session):
    assert client.post("/api/auth/password", json={"password": "biscuits"}).status_code == 200

    # The cookie issued by setting the password keeps that caller in.
    assert client.get("/api/people").status_code == 200
    client.cookies.clear()
    assert client.get("/api/people").status_code == 401

    # Status stays open for Home Assistant's REST sensors.
    assert client.get("/api/status").status_code == 200

    assert client.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": "biscuits"}).status_code == 200
    assert client.get("/api/people").status_code == 200


def test_notification_secrets_are_masked_on_read(client, household):
    client.patch(
        "/api/settings",
        json={
            "notify_channel": "homeassistant",
            "notify_config": {"mode": "rest", "base_url": "http://ha.local", "token": "s3cret"},
        },
    )
    body = client.get("/api/settings").json()
    assert body["notify_config"]["token"] == "••••••••"
    assert body["notify_config"]["base_url"] == "http://ha.local"


def test_masked_secret_is_preserved_on_write(client, household, session):
    client.patch(
        "/api/settings",
        json={
            "notify_channel": "homeassistant",
            "notify_config": {"mode": "rest", "base_url": "http://ha.local", "token": "s3cret"},
        },
    )
    # The admin UI sends the mask back while changing something else.
    client.patch(
        "/api/settings",
        json={
            "notify_config": {
                "mode": "rest",
                "base_url": "http://ha.example",
                "token": "••••••••",
            }
        },
    )
    session.expire_all()
    stored = get_settings(session).notify_config
    assert stored["token"] == "s3cret", "the real token must survive a masked round trip"
    assert stored["base_url"] == "http://ha.example"


def test_person_with_history_is_deactivated_not_deleted(client, household):
    sam = household["people"]["Sam"].id
    client.post("/api/feeds", json={"person_id": sam})

    response = client.delete(f"/api/people/{sam}")
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    # The feed still resolves their name.
    feeds = client.get("/api/feeds").json()
    assert feeds[0]["person_name"] == "Sam"
