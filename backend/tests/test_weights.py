"""Weigh-ins, the trend series, and the kg-is-canonical rule."""

from __future__ import annotations

from datetime import UTC, datetime

import time_machine

from app.db import get_settings

NOW = datetime(2026, 7, 10, 9, 0, tzinfo=UTC)


def _log(client, value_kg: float, occurred_at: str | None = None):
    payload: dict = {"value_kg": value_kg}
    if occurred_at:
        payload["occurred_at"] = occurred_at
    return client.post("/api/weights", json=payload)


def test_logging_a_weight(client, household):
    with time_machine.travel(NOW, tick=False):
        response = _log(client, 12.4)

    assert response.status_code == 201
    body = response.json()
    assert body["value_kg"] == 12.4
    assert body["pet_name"] == "Bruce"
    assert body["person_id"] is None


def test_weight_is_bounded(client, household):
    assert _log(client, 0).status_code == 422
    assert _log(client, -3).status_code == 422
    assert _log(client, 500).status_code == 422


def test_series_is_oldest_first_with_both_comparisons(client, household):
    _log(client, 11.0, "2026-04-01T09:00:00+00:00")
    _log(client, 12.0, "2026-05-20T09:00:00+00:00")
    _log(client, 12.5, "2026-07-01T09:00:00+00:00")
    _log(client, 12.8, "2026-07-08T09:00:00+00:00")

    with time_machine.travel(NOW, tick=False):
        series = client.get("/api/weights/series").json()

    assert [point["value_kg"] for point in series["points"]] == [11.0, 12.0, 12.5, 12.8]
    assert series["latest"]["value_kg"] == 12.8
    # Against the reading immediately before.
    assert series["change_kg"] == 0.3
    # Against the newest reading at least 30 days older than 8 July — 20 May,
    # not 1 July, which is only a week back.
    assert series["change_kg_30d"] == 0.8


def test_series_with_one_reading_has_nothing_to_compare(client, household):
    _log(client, 12.4, "2026-07-08T09:00:00+00:00")
    with time_machine.travel(NOW, tick=False):
        series = client.get("/api/weights/series").json()

    assert len(series["points"]) == 1
    assert series["change_kg"] is None
    assert series["change_kg_30d"] is None


def test_series_is_empty_before_the_first_weigh_in(client, household):
    series = client.get("/api/weights/series").json()
    assert series["points"] == []
    assert series["latest"] is None


def test_series_respects_the_window(client, household):
    _log(client, 9.0, "2020-01-01T09:00:00+00:00")
    _log(client, 12.4, "2026-07-08T09:00:00+00:00")

    with time_machine.travel(NOW, tick=False):
        recent = client.get("/api/weights/series?days=365").json()
        everything = client.get("/api/weights/series?days=3650").json()

    assert len(recent["points"]) == 1
    assert len(everything["points"]) == 2


def test_display_unit_never_touches_stored_values(client, session, household):
    """Pounds is a display setting. The rows stay in kilograms."""
    _log(client, 12.4, "2026-07-08T09:00:00+00:00")

    assert client.patch("/api/settings", json={"weight_unit": "lb"}).status_code == 200
    session.expire_all()
    assert get_settings(session).weight_unit == "lb"

    assert client.get("/api/weights").json()[0]["value_kg"] == 12.4
    series = client.get("/api/weights/series?days=3650").json()
    assert series["points"][0]["value_kg"] == 12.4
    assert series["unit"] == "lb", "the unit travels with the payload, the number does not"


def test_only_kg_and_lb_are_accepted(client, household):
    assert client.patch("/api/settings", json={"weight_unit": "stone"}).status_code == 422


def test_status_carries_the_latest_weight(client, household):
    _log(client, 11.0, "2026-06-01T09:00:00+00:00")
    _log(client, 12.4, "2026-07-08T09:00:00+00:00")

    status = client.get("/api/status").json()
    assert status["latest_weight"]["value_kg"] == 12.4
    assert status["weight_unit"] == "kg"


def test_weight_can_be_corrected_and_deleted(client, household):
    created = _log(client, 12.4, "2026-07-08T09:00:00+00:00").json()

    updated = client.patch(
        f"/api/weights/{created['id']}", json={"value_kg": 12.6, "note": "misread the scale"}
    ).json()
    assert updated["value_kg"] == 12.6
    assert updated["edited_at"] is not None

    assert client.delete(f"/api/weights/{created['id']}").status_code == 204
    assert client.get("/api/weights").json() == []
