"""Scheduled nudges and summaries.

Both jobs record the local date they ran for, so a container restart during the
evening cannot send the same reminder twice.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_settings, session_scope
from ..models import HouseholdSettings, JobRun, Pet
from ..periods import get_tz, local_date_of, period_bounds, utcnow
from ..services import messages, stats
from ..services import walks as walk_service
from ..services.announce import announce

logger = logging.getLogger(__name__)


def _claim_run(session: Session, job_key: str, settings: HouseholdSettings) -> bool:
    """Reserve today's run. False when it has already happened."""
    today = local_date_of(utcnow(), get_tz(settings.timezone))
    existing = session.scalars(
        select(JobRun).where(JobRun.job_key == job_key).where(JobRun.local_date == today)
    ).first()
    if existing is not None:
        logger.debug("%s already ran for %s", job_key, today)
        return False
    session.add(JobRun(job_key=job_key, local_date=today))
    session.commit()
    return True


def _active_pets(session: Session) -> list[Pet]:
    return list(
        session.scalars(
            select(Pet).where(Pet.is_active.is_(True)).order_by(Pet.display_order, Pet.name)
        )
    )


def _link(settings: HouseholdSettings, path: str = "/") -> str | None:
    base = (settings.public_base_url or "").rstrip("/")
    return f"{base}{path}" if base else None


def send_evening_reminder() -> None:
    """Nudge if the day is short on walks — unless the dog is already out.

    The tone flip matters: being nagged to walk the dog while you are outside
    walking the dog is exactly the kind of thing that makes people ignore
    notifications entirely.
    """
    with session_scope() as session:
        settings = get_settings(session)
        if not settings.evening_reminder_enabled:
            return
        if not _claim_run(session, "evening_reminder", settings):
            return

        tz = get_tz(settings.timezone)
        day_start, day_end = period_bounds("today", tz)

        for pet in _active_pets(session):
            walks_today = stats.count_walks(session, pet.id, day_start, day_end)
            walk = walk_service.active_walk(session, pet.id)

            if walks_today >= settings.daily_walk_target and walk is None:
                continue

            announce(
                [
                    messages.evening_reminder(
                        pet.name,
                        walks_today,
                        settings.daily_walk_target,
                        walk is not None,
                        walk_service.walker_names(walk) if walk else [],
                        _link(settings),
                    )
                ]
            )


def send_weekly_summary() -> None:
    """The Sunday-evening round-up of the week just ending."""
    with session_scope() as session:
        settings = get_settings(session)
        if not settings.weekly_summary_enabled:
            return
        if not _claim_run(session, "weekly_summary", settings):
            return

        tz = get_tz(settings.timezone)
        week_start, week_end = period_bounds("week", tz)

        for pet in _active_pets(session):
            totals = stats.totals(session, pet.id, week_start, week_end)
            if not (totals.walks or totals.feeds):
                continue

            people = stats.per_person(session, pet.id, week_start, week_end)
            top_walker = next((person.name for person in people if person.walks), None)
            by_feeds = sorted(people, key=lambda person: (-person.feeds, person.name))
            top_feeder = next((person.name for person in by_feeds if person.feeds), None)

            announce(
                [
                    messages.weekly_summary(
                        pet.name,
                        totals.walks,
                        totals.walk_minutes,
                        totals.feeds,
                        stats.current_streak(session, pet.id, tz),
                        top_walker,
                        top_feeder,
                        _link(settings, "/stats"),
                    )
                ]
            )
