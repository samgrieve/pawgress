"""CSV import and milestone seeding."""

from __future__ import annotations

from app.cli import import_feeds, import_walks
from app.models import Feed, Walk
from app.services.milestones import seed_default_milestones
from app.services.stats import per_person


def test_shipped_milestones_all_carry_a_source(session, household):
    """A landmark distance without provenance is a guess."""
    count = seed_default_milestones(session)
    assert count > 0

    from app.models import Milestone

    for milestone in session.query(Milestone).all():
        assert milestone.source, f"{milestone.key} has no source"
        assert milestone.distance_km > 0

    distances = [m.distance_km for m in session.query(Milestone).order_by(Milestone.sort_order)]
    assert distances == sorted(distances), "milestones should climb in distance order"


def test_seeding_is_idempotent(session, household):
    assert seed_default_milestones(session) > 0
    assert seed_default_milestones(session) == 0


def test_import_feeds_from_csv(session, household, tmp_path):
    path = tmp_path / "feeds.csv"
    path.write_text(
        "occurred_at,person,note\n"
        "2026-07-08T07:30:00+00:00,Sam,\n"
        "2026-07-08T18:15:00+00:00,Libbie,extra biscuit\n",
        encoding="utf-8",
    )
    assert import_feeds(path, dry_run=False) == 2

    feeds = session.query(Feed).order_by(Feed.occurred_at).all()
    assert [feed.meal for feed in feeds] == ["morning", "evening"]
    assert [feed.source for feed in feeds] == ["import", "import"]
    assert feeds[1].note == "extra biscuit"


def test_import_walks_credits_every_listed_walker(session, household, tmp_path):
    path = tmp_path / "walks.csv"
    path.write_text(
        "started_at,ended_at,people,note,is_estimated\n"
        "2026-07-08T07:00:00+00:00,2026-07-08T07:45:00+00:00,Sam;Cormac,,false\n"
        "2026-07-08T17:00:00+00:00,2026-07-08T17:20:00+00:00,Lizzie,,true\n",
        encoding="utf-8",
    )
    assert import_walks(path, dry_run=False) == 2

    walks = session.query(Walk).order_by(Walk.started_at).all()
    assert walks[0].duration_seconds == 45 * 60
    assert {p.person.name for p in walks[0].participants} == {"Sam", "Cormac"}

    # An imported estimate stays barred from records, same as an auto-close.
    assert walks[1].is_estimated is True
    assert walks[1].counts_for_records is False

    leaderboard = {row.name: row for row in per_person(session, household["pet"].id, None, None)}
    assert leaderboard["Sam"].walks == 1
    assert leaderboard["Cormac"].walks == 1


def test_dry_run_imports_nothing(session, household, tmp_path):
    path = tmp_path / "feeds.csv"
    path.write_text("occurred_at,person\n2026-07-08T07:30:00+00:00,Sam\n", encoding="utf-8")
    assert import_feeds(path, dry_run=True) == 1
    assert session.query(Feed).count() == 0
