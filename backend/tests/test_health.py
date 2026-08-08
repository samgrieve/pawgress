"""Health notes, the open/resolved state, and tag hygiene."""

from __future__ import annotations

from datetime import UTC, datetime

import time_machine

from app.services.health import SUGGESTED_TAGS, slugify

NOW = datetime(2026, 7, 10, 9, 0, tzinfo=UTC)


def _note(client, body="Limping on the back left", kind="symptom", **extra):
    return client.post("/api/health/notes", json={"kind": kind, "body": body, **extra})


# --------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------


def test_a_note_needs_a_body(client, household):
    assert client.post("/api/health/notes", json={"kind": "symptom", "body": ""}).status_code == 422


def test_a_note_starts_open(client, household):
    with time_machine.travel(NOW, tick=False):
        body = _note(client).json()

    assert body["resolved_at"] is None
    assert body["kind"] == "symptom"
    assert client.get("/api/status").json()["open_health_notes"] == 1


def test_resolving_a_note_closes_it_and_reopening_works(client, household):
    created = _note(client).json()

    resolved = client.patch(
        f"/api/health/notes/{created['id']}", json={"resolved_at": "2026-07-19T09:00:00+00:00"}
    ).json()
    assert resolved["resolved_at"] is not None
    assert client.get("/api/status").json()["open_health_notes"] == 0

    # A PATCH cannot distinguish `resolved_at: null` from "not supplied", so
    # reopening is an explicit flag.
    reopened = client.patch(f"/api/health/notes/{created['id']}", json={"reopen": True}).json()
    assert reopened["resolved_at"] is None
    assert client.get("/api/status").json()["open_health_notes"] == 1


def test_notes_filter_by_kind_tag_and_open_state(client, household):
    _note(client, "Limping", kind="symptom", tags=["limping"])
    _note(client, "Barked at the postman", kind="behaviour", tags=["reactive"])
    vet = _note(client, "Annual jab", kind="vet", tags=["limping"]).json()
    client.patch(
        f"/api/health/notes/{vet['id']}", json={"resolved_at": "2026-07-11T09:00:00+00:00"}
    )

    by_kind = client.get("/api/health/notes?kind=behaviour").json()
    assert [note["body"] for note in by_kind] == ["Barked at the postman"]

    by_tag = client.get("/api/health/notes?tag=limping").json()
    assert {note["body"] for note in by_tag} == {"Limping", "Annual jab"}

    still_open = client.get("/api/health/notes?open=true").json()
    assert {note["body"] for note in still_open} == {"Limping", "Barked at the postman"}

    combined = client.get("/api/health/notes?tag=limping&open=true").json()
    assert [note["body"] for note in combined] == ["Limping"]


def test_notes_can_be_backfilled_edited_and_deleted(client, household):
    sam = household["people"]["Sam"].id
    created = _note(
        client, occurred_at="2026-07-01T09:00:00+01:00", person_id=sam, source="manual"
    ).json()
    assert created["person_name"] == "Sam"
    assert created["occurred_at"].startswith("2026-07-01T08:00")

    edited = client.patch(
        f"/api/health/notes/{created['id']}", json={"body": "Limping on the back right"}
    ).json()
    assert edited["body"] == "Limping on the back right"
    assert edited["edited_at"] is not None

    assert client.delete(f"/api/health/notes/{created['id']}").status_code == 204
    assert client.get("/api/health/notes").json() == []


# --------------------------------------------------------------------------
# Tags
# --------------------------------------------------------------------------


def test_suggested_tags_are_seeded_by_the_migration(client, household):
    tags = client.get("/api/health/tags").json()
    seeded = {tag["slug"] for tag in tags if tag["is_suggested"]}
    assert seeded == set(SUGGESTED_TAGS)
    assert all(tag["note_count"] == 0 for tag in tags)


def test_slugify_folds_the_obvious_near_duplicates():
    assert slugify("Left Ear") == "left-ear"
    assert slugify("  LEFT   ear ") == "left-ear"
    assert slugify("left-ear") == "left-ear"
    assert slugify("Off Food!") == "off-food"
    assert slugify("!!!") == ""


def test_a_tag_is_created_on_first_use_and_reused_after(client, household):
    first = _note(client, "Scratching at it", tags=["Left Ear"]).json()
    assert first["tags"] == ["Left Ear"]

    second = _note(client, "Still at it", tags=["left-ear"]).json()
    assert second["tags"] == ["Left Ear"], "the first spelling wins for display"

    left_ear = [tag for tag in client.get("/api/health/tags").json() if tag["slug"] == "left-ear"]
    assert len(left_ear) == 1, "one row, not two near-duplicates"
    assert left_ear[0]["note_count"] == 2


def test_duplicate_tags_on_one_note_collapse(client, household):
    note = _note(client, "Itchy", tags=["itchy", "Itchy", "  itchy  "]).json()
    assert note["tags"] == ["itchy"]


def test_orphan_tags_are_pruned_but_suggested_ones_survive(client, household):
    note = _note(client, "Sore paw", tags=["left-paw", "limping"]).json()
    assert {"left-paw", "limping"} <= {tag["slug"] for tag in client.get("/api/health/tags").json()}

    client.delete(f"/api/health/notes/{note['id']}")
    slugs = {tag["slug"] for tag in client.get("/api/health/tags").json()}
    assert "left-paw" not in slugs, "an unused ad-hoc tag goes"
    assert "limping" in slugs, "a suggested tag stays as a chip on the form"


def test_retagging_prunes_the_tag_it_left_behind(client, household):
    note = _note(client, "Sore paw", tags=["left-paw"]).json()
    client.patch(f"/api/health/notes/{note['id']}", json={"tags": ["right-paw"]})

    slugs = {tag["slug"] for tag in client.get("/api/health/tags").json()}
    assert "left-paw" not in slugs
    assert "right-paw" in slugs


def test_renaming_a_tag_keeps_its_notes(client, household):
    _note(client, "Sore paw", tags=["left-paw"])
    tag = next(t for t in client.get("/api/health/tags").json() if t["slug"] == "left-paw")

    renamed = client.patch(f"/api/health/tags/{tag['id']}", json={"label": "Front Left Paw"}).json()
    assert renamed["slug"] == "front-left-paw"
    assert renamed["note_count"] == 1

    assert len(client.get("/api/health/notes?tag=front-left-paw").json()) == 1


def test_renaming_onto_an_existing_tag_merges_them(client, household):
    """ "limp" and "limping" both get typed eventually. One has to absorb the other."""
    _note(client, "Favouring the back leg", tags=["limp"])
    _note(client, "Still limping", tags=["limping"])
    _note(client, "Both words", tags=["limp", "limping"])

    limp = next(t for t in client.get("/api/health/tags").json() if t["slug"] == "limp")
    merged = client.patch(f"/api/health/tags/{limp['id']}", json={"label": "limping"}).json()

    assert merged["slug"] == "limping"
    assert merged["note_count"] == 3, "all three notes, and the shared one counted once"

    slugs = [tag["slug"] for tag in client.get("/api/health/tags").json()]
    assert "limp" not in slugs
    assert slugs.count("limping") == 1


def test_a_tag_cannot_be_renamed_to_nothing(client, household):
    tag = client.get("/api/health/tags").json()[0]
    assert client.patch(f"/api/health/tags/{tag['id']}", json={"label": "!!!"}).status_code == 422
    assert client.patch(f"/api/health/tags/{tag['id']}", json={"label": ""}).status_code == 422


def test_deleting_a_tag_leaves_its_notes_alone(client, household):
    note = _note(client, "Itchy ear", tags=["itchy"]).json()
    tag = next(t for t in client.get("/api/health/tags").json() if t["slug"] == "itchy")

    assert client.delete(f"/api/health/tags/{tag['id']}").status_code == 204

    remaining = client.get("/api/health/notes").json()
    assert len(remaining) == 1
    assert remaining[0]["id"] == note["id"]
    assert remaining[0]["tags"] == [], "the tag is gone, the note is not"
