"""Potty logging: the one-tap path, and the guards around it."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import time_machine

NOON = datetime(2026, 7, 10, 12, 0, tzinfo=UTC)


def test_one_tap_logs_without_a_person(client, household):
    """The kiosk sends a kind and nothing else. That has to be enough."""
    with time_machine.travel(NOON, tick=False):
        response = client.post("/api/potty", json={"kind": "poo", "source": "kiosk"})

    assert response.status_code == 201
    body = response.json()
    assert body["kind"] == "poo"
    assert body["person_id"] is None
    assert body["person_name"] is None
    assert body["was_accident"] is False
    assert body["pet_name"] == "Bruce"


def test_detail_can_be_added_afterwards(client, household):
    """ "Add detail" on the toast patches the row the tap already wrote."""
    sam = household["people"]["Sam"].id
    with time_machine.travel(NOON, tick=False):
        created = client.post("/api/potty", json={"kind": "poo", "source": "kiosk"}).json()

    updated = client.patch(
        f"/api/potty/{created['id']}",
        json={"person_id": sam, "consistency": 6, "note": "a bit loose"},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["person_name"] == "Sam"
    assert body["consistency"] == 6
    assert body["note"] == "a bit loose"
    assert body["edited_at"] is not None


def test_double_tap_is_questioned_then_allowed(client, household):
    with time_machine.travel(NOON, tick=False):
        first = client.post("/api/potty", json={"kind": "pee", "source": "kiosk"})
        assert first.status_code == 201

        second = client.post("/api/potty", json={"kind": "pee", "source": "kiosk"})
        assert second.status_code == 409
        assert "Log another anyway?" in second.json()["detail"]

        confirmed = client.post(
            "/api/potty", json={"kind": "pee", "source": "kiosk", "confirm": True}
        )
        assert confirmed.status_code == 201

    assert len(client.get("/api/potty").json()) == 2


def test_a_genuine_second_trip_is_not_questioned(client, household):
    """A dog wees many times a day. Only a tap seconds later is suspicious."""
    with time_machine.travel(NOON, tick=False):
        assert client.post("/api/potty", json={"kind": "pee"}).status_code == 201

    with time_machine.travel(NOON + timedelta(minutes=5), tick=False):
        assert client.post("/api/potty", json={"kind": "pee"}).status_code == 201


def test_a_different_kind_is_never_a_double_tap(client, household):
    with time_machine.travel(NOON, tick=False):
        assert client.post("/api/potty", json={"kind": "pee"}).status_code == 201
        assert client.post("/api/potty", json={"kind": "poo"}).status_code == 201


def test_a_pee_cannot_carry_a_stool_score(client, household):
    response = client.post("/api/potty", json={"kind": "pee", "consistency": 4})
    assert response.status_code == 422


def test_stool_score_is_bounded_to_the_purina_scale(client, household):
    assert client.post("/api/potty", json={"kind": "poo", "consistency": 0}).status_code == 422
    assert client.post("/api/potty", json={"kind": "poo", "consistency": 8}).status_code == 422
    assert client.post("/api/potty", json={"kind": "poo", "consistency": 7}).status_code == 201


def test_changing_a_poo_to_a_pee_drops_its_score(client, household):
    created = client.post("/api/potty", json={"kind": "poo", "consistency": 5}).json()
    updated = client.patch(f"/api/potty/{created['id']}", json={"kind": "pee"}).json()
    assert updated["kind"] == "pee"
    assert updated["consistency"] is None


def test_accidents_are_counted_separately(client, household):
    with time_machine.travel(NOON, tick=False):
        client.post("/api/potty", json={"kind": "pee", "was_accident": True})
        client.post("/api/potty", json={"kind": "poo"})

        status = client.get("/api/status").json()

    assert status["potty_today"] == 2
    assert status["accidents_today"] == 1
    assert status["last_potty"]["kind"] == "poo"


def test_summary_buckets_by_local_day(client, household):
    """Two trips yesterday, one today — in London time, not UTC."""
    with time_machine.travel(datetime(2026, 7, 9, 23, 30, tzinfo=UTC), tick=False):
        # 00:30 BST on the 10th: yesterday in UTC, today locally.
        client.post("/api/potty", json={"kind": "pee"})
    with time_machine.travel(datetime(2026, 7, 10, 8, 0, tzinfo=UTC), tick=False):
        client.post("/api/potty", json={"kind": "poo", "was_accident": True})
        summary = client.get("/api/potty/summary?days=14").json()

    assert summary["total"] == 2
    assert summary["accidents"] == 1
    assert len(summary["days"]) == 14

    today = summary["days"][-1]
    assert today["local_date"] == "2026-07-10"
    assert today["pees"] == 1
    assert today["poos"] == 1
    assert today["accidents"] == 1


def test_both_counts_as_a_pee_and_a_poo(client, household):
    with time_machine.travel(NOON, tick=False):
        client.post("/api/potty", json={"kind": "both"})
        summary = client.get("/api/potty/summary").json()

    today = summary["days"][-1]
    assert today["pees"] == 1
    assert today["poos"] == 1
    assert summary["total"] == 1, "one trip, even though it counted on both rows"


def test_potty_can_be_backfilled_and_deleted(client, household):
    created = client.post(
        "/api/potty",
        json={"kind": "poo", "occurred_at": "2026-07-01T09:00:00+01:00", "source": "manual"},
    ).json()
    assert created["occurred_at"].startswith("2026-07-01T08:00")

    assert client.delete(f"/api/potty/{created['id']}").status_code == 204
    assert client.get("/api/potty").json() == []
    assert client.delete(f"/api/potty/{created['id']}").status_code == 404


def test_unknown_person_is_rejected(client, household):
    assert client.post("/api/potty", json={"kind": "pee", "person_id": 999}).status_code == 404


def test_potty_counts_reach_the_stats_totals(client, household):
    with time_machine.travel(NOON, tick=False):
        client.post("/api/potty", json={"kind": "pee", "was_accident": True})
        client.post("/api/potty", json={"kind": "poo"})
        stats = client.get("/api/stats?period=today").json()

    assert stats["totals"]["potty"] == 2
    assert stats["totals"]["accidents"] == 1
    assert stats["all_time"]["potty"] == 2
