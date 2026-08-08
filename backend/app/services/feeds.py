"""Feed logging.

A feed is a single instant with no start/end — tap a name, done. The only
subtlety is the morning/evening split, which is decided from the *local* clock
at the moment of logging and then frozen on the row.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Feed, HouseholdSettings, Person
from ..periods import ensure_aware, get_tz, meal_for, period_bounds, to_local, utcnow
from ..schemas import FeedOut, LastFedOut


def serialize(feed: Feed) -> FeedOut:
    return FeedOut(
        id=feed.id,
        pet_id=feed.pet_id,
        pet_name=feed.pet.name,
        person_id=feed.person_id,
        person_name=feed.person.name,
        occurred_at=feed.occurred_at,
        meal=feed.meal,
        note=feed.note,
        source=feed.source,
        edited_at=feed.edited_at,
    )


def log_feed(
    session: Session,
    settings: HouseholdSettings,
    pet_id: int,
    person_id: int,
    occurred_at: datetime | None = None,
    note: str = "",
    source: str = "api",
    confirm: bool = False,
) -> Feed:
    person = session.get(Person, person_id)
    if person is None:
        raise HTTPException(404, f"No such person: {person_id}")

    when = ensure_aware(occurred_at) if occurred_at else utcnow()
    tz = get_tz(settings.timezone)
    meal = meal_for(when, tz, settings.feed_cutoff_hour)

    if not confirm:
        existing = _existing_feed(session, pet_id, meal, when, tz)
        if existing is not None:
            raise HTTPException(
                409,
                f"{meal.capitalize()} feed already logged today by {existing.person.name} "
                f"at {to_local(existing.occurred_at, tz).strftime('%H:%M')}. Log another anyway?",
            )

    feed = Feed(
        pet_id=pet_id,
        person_id=person_id,
        occurred_at=when,
        meal=meal,
        note=note,
        source=source,
    )
    session.add(feed)
    session.commit()
    session.refresh(feed)
    return feed


def _existing_feed(
    session: Session, pet_id: int, meal: str, when: datetime, tz
) -> Feed | None:
    """The feed already logged for this pet/meal on the local day of `when`, if any."""
    start, end = period_bounds("today", tz, now=when)
    return session.scalars(
        select(Feed)
        .where(Feed.pet_id == pet_id)
        .where(Feed.meal == meal)
        .where(Feed.occurred_at >= start)
        .where(Feed.occurred_at < end)
        .order_by(Feed.occurred_at.desc())
        .limit(1)
    ).first()


def update_feed(session: Session, settings: HouseholdSettings, feed: Feed, changes: dict) -> Feed:
    """Edit a feed. Moving its time re-derives which meal it was."""
    if changes.get("person_id") is not None:
        if session.get(Person, changes["person_id"]) is None:
            raise HTTPException(404, "No such person")
        feed.person_id = changes["person_id"]
    if changes.get("occurred_at") is not None:
        feed.occurred_at = ensure_aware(changes["occurred_at"])
        feed.meal = meal_for(feed.occurred_at, get_tz(settings.timezone), settings.feed_cutoff_hour)
    if changes.get("note") is not None:
        feed.note = changes["note"]

    feed.edited_at = utcnow()
    session.commit()
    session.refresh(feed)
    return feed


def last_feed_today(
    session: Session, settings: HouseholdSettings, pet_id: int, meal: str
) -> LastFedOut:
    """Most recent feed of a given meal today — drives the kiosk's status row."""
    start, end = period_bounds("today", get_tz(settings.timezone))
    feed = session.scalars(
        select(Feed)
        .where(Feed.pet_id == pet_id)
        .where(Feed.meal == meal)
        .where(Feed.occurred_at >= start)
        .where(Feed.occurred_at < end)
        .order_by(Feed.occurred_at.desc())
        .limit(1)
    ).first()
    if feed is None:
        return LastFedOut()
    return LastFedOut(at=feed.occurred_at, person_name=feed.person.name)
