"""Distance milestones.

Cumulative walking minutes are converted to a distance at the household's
assumed pace and compared against a table of real-world landmarks.

Seed data lives in `seeds/*.json` and every entry carries a `source` string
recording how its distance was established. That field exists because an
earlier version of this feature shipped estimated distances that turned out to
be wrong by nearly half — a landmark distance without a provenance note is a
guess, and this app treats it as one.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import HouseholdSettings, Milestone, MilestoneAchievement
from ..schemas import MilestoneOut, MilestoneProgress

logger = logging.getLogger(__name__)

SEEDS_DIR = Path(__file__).resolve().parents[2] / "seeds"
DEFAULT_SEED = "milestones_newport_iow.json"


def load_seed(name: str = DEFAULT_SEED) -> list[dict]:
    path = SEEDS_DIR / name
    if not path.exists():
        logger.warning("milestone seed %s not found; skipping", path)
        return []
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    return payload.get("milestones", [])


def seed_default_milestones(session: Session, name: str = DEFAULT_SEED) -> int:
    """Insert the shipped milestones. No-op if any already exist."""
    existing = session.scalar(select(func.count()).select_from(Milestone)) or 0
    if existing:
        return 0

    entries = load_seed(name)
    for index, entry in enumerate(entries):
        session.add(
            Milestone(
                key=entry["key"],
                label=entry["label"],
                description=entry.get("description", ""),
                distance_km=float(entry["distance_km"]),
                source=entry.get("source", ""),
                sort_order=entry.get("sort_order", index),
                is_active=entry.get("is_active", True),
            )
        )
    session.commit()
    logger.info("seeded %d milestones from %s", len(entries), name)
    return len(entries)


def minutes_to_km(minutes: int, pace_kmh: float) -> float:
    """Convert walking minutes to distance at the household's assumed pace."""
    return round(minutes / 60 * pace_kmh, 3)


def active_milestones(session: Session) -> list[Milestone]:
    return list(
        session.scalars(
            select(Milestone)
            .where(Milestone.is_active.is_(True))
            .order_by(Milestone.distance_km, Milestone.sort_order)
        )
    )


def achievements_by_milestone(session: Session, pet_id: int) -> dict[int, MilestoneAchievement]:
    rows = session.scalars(
        select(MilestoneAchievement).where(MilestoneAchievement.pet_id == pet_id)
    )
    return {row.milestone_id: row for row in rows}


def to_milestone_out(
    milestone: Milestone, achievement: MilestoneAchievement | None, person_name: str | None = None
) -> MilestoneOut:
    payload = MilestoneOut.model_validate(milestone)
    if achievement is not None:
        payload.achieved = True
        payload.achieved_at = achievement.achieved_at
        payload.achieved_by = person_name
    return payload


def progress(
    session: Session, pet_id: int, settings: HouseholdSettings, total_minutes: int
) -> MilestoneProgress:
    """Where the pet currently sits between landmarks."""
    pace = settings.walking_pace_kmh or 5.0
    total = minutes_to_km(total_minutes, pace)
    milestones = active_milestones(session)
    achieved = achievements_by_milestone(session, pet_id)

    reached: Milestone | None = None
    upcoming: Milestone | None = None
    for milestone in milestones:
        if milestone.distance_km <= total:
            reached = milestone
        elif upcoming is None:
            upcoming = milestone

    result = MilestoneProgress(
        total_minutes=total_minutes,
        total_km=total,
        pace_kmh=pace,
        reached=to_milestone_out(reached, achieved.get(reached.id)) if reached else None,
        next=to_milestone_out(upcoming, None) if upcoming else None,
    )
    if upcoming is not None:
        floor = reached.distance_km if reached else 0.0
        span = upcoming.distance_km - floor
        result.km_to_next = round(upcoming.distance_km - total, 2)
        result.percent_to_next = (
            round(min(100.0, max(0.0, (total - floor) / span * 100)), 1) if span > 0 else 100.0
        )
    return result


def record_crossings(
    session: Session,
    pet_id: int,
    settings: HouseholdSettings,
    minutes_before: int,
    minutes_after: int,
    person_id: int | None = None,
) -> list[Milestone]:
    """Detect and durably record milestones crossed by the latest walk.

    Bands are half-open on the left, so a milestone fires exactly once — the
    `milestone_achievements` unique constraint is the backstop if the same
    total is ever recomputed.
    """
    if minutes_after <= minutes_before:
        return []

    pace = settings.walking_pace_kmh or 5.0
    km_before = minutes_to_km(minutes_before, pace)
    km_after = minutes_to_km(minutes_after, pace)

    already = achievements_by_milestone(session, pet_id)
    crossed: list[Milestone] = []
    for milestone in active_milestones(session):
        if milestone.id in already:
            continue
        if km_before < milestone.distance_km <= km_after:
            session.add(
                MilestoneAchievement(
                    milestone_id=milestone.id,
                    pet_id=pet_id,
                    total_minutes_at_time=minutes_after,
                    triggered_by_person_id=person_id,
                )
            )
            crossed.append(milestone)

    if crossed:
        session.commit()
    return crossed
