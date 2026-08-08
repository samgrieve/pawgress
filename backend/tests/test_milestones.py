"""Milestone crossing detection."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.db import get_settings
from app.models import Milestone, MilestoneAchievement
from app.services import walks as walk_service
from app.services.milestones import minutes_to_km, progress, record_crossings

START = datetime(2026, 7, 10, 9, 0, tzinfo=UTC)


def seed(session):
    session.add_all(
        [
            Milestone(key="ten", label="Ten kilometres", distance_km=10, sort_order=0),
            Milestone(key="marathon", label="A marathon", distance_km=42.195, sort_order=1),
            Milestone(key="hundred", label="One hundred km", distance_km=100, sort_order=2),
        ]
    )
    session.commit()


def test_minutes_convert_at_the_household_pace(session, household):
    assert minutes_to_km(60, 5.0) == 5.0
    assert minutes_to_km(120, 4.0) == 8.0


def test_crossing_a_band_records_an_achievement(session, household):
    seed(session)
    settings = get_settings(session)
    # 0 -> 150 minutes at 5 km/h is 0 -> 12.5 km, crossing only the 10 km mark.
    crossed = record_crossings(session, household["pet"].id, settings, 0, 150)
    assert [milestone.key for milestone in crossed] == ["ten"]


def test_a_single_long_walk_can_cross_several_at_once(session, household):
    seed(session)
    settings = get_settings(session)
    crossed = record_crossings(session, household["pet"].id, settings, 0, 600)  # 50 km
    assert [milestone.key for milestone in crossed] == ["ten", "marathon"]


def test_a_milestone_fires_exactly_once(session, household):
    seed(session)
    settings = get_settings(session)
    record_crossings(session, household["pet"].id, settings, 0, 150)

    # Same band recomputed — for example after an edit or a job re-run.
    again = record_crossings(session, household["pet"].id, settings, 0, 150)
    assert again == []

    achievements = session.query(MilestoneAchievement).all()
    assert len(achievements) == 1


def test_crossing_credits_the_person_who_tipped_it_over(session, household):
    seed(session)
    settings = get_settings(session)
    sam = household["people"]["Sam"]
    record_crossings(session, household["pet"].id, settings, 0, 150, person_id=sam.id)

    achievement = session.query(MilestoneAchievement).one()
    assert achievement.triggered_by_person_id == sam.id
    assert achievement.total_minutes_at_time == 150


def test_progress_reports_the_next_landmark(session, household):
    seed(session)
    settings = get_settings(session)
    result = progress(session, household["pet"].id, settings, total_minutes=150)  # 12.5 km

    assert result.total_km == 12.5
    assert result.reached.key == "ten"
    assert result.next.key == "marathon"
    assert result.km_to_next == round(42.195 - 12.5, 2)
    assert 0 < result.percent_to_next < 100


def test_walk_completion_reports_crossings(session, household):
    """End-to-end: finishing a walk detects the milestone it crosses."""
    seed(session)
    settings = get_settings(session)
    people = household["people"]

    walk = walk_service.start_walk(
        session,
        settings,
        pet_id=household["pet"].id,
        person_id=people["Libbie"].id,
        also_person_ids=[],
        started_at=START,
    ).walk
    result = walk_service.end_walk(session, settings, walk, ended_at=START + timedelta(minutes=130))

    assert [milestone.key for milestone in result.milestones_crossed] == ["ten"]
    assert any(note.kind == "milestone.crossed" for note in result.notifications)
