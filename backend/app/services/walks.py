"""Walk lifecycle.

Service functions here do the domain work and *return* the notifications they
imply rather than sending them. That keeps the rules testable without any
network, and lets the caller decide when to dispatch (a request hands them to a
background task; the watchdog sends them inline).
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    HouseholdSettings,
    Milestone,
    Person,
    Walk,
    WalkCheckin,
    WalkParticipant,
)
from ..periods import ensure_aware, get_tz, period_bounds, utcnow
from ..schemas import WalkerOut, WalkOut
from . import messages, stats
from .milestones import record_crossings
from .notify.base import Notification


@dataclass
class WalkResult:
    walk: Walk
    notifications: list[Notification] = field(default_factory=list)
    record_broken: bool = False
    milestones_crossed: list[Milestone] = field(default_factory=list)


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


def serialize(walk: Walk) -> WalkOut:
    walkers = sorted(walk.participants, key=lambda p: (not p.is_primary, p.person.name))
    return WalkOut(
        id=walk.id,
        pet_id=walk.pet_id,
        pet_name=walk.pet.name,
        started_at=walk.started_at,
        ended_at=walk.ended_at,
        duration_seconds=walk.duration_seconds,
        duration_mins=None if walk.duration_seconds is None else walk.duration_seconds // 60,
        is_estimated=walk.is_estimated,
        counts_for_records=walk.counts_for_records,
        in_progress=walk.ended_at is None,
        walkers=[
            WalkerOut(
                person_id=participant.person_id,
                name=participant.person.name,
                colour=participant.person.colour,
                emoji=participant.person.emoji,
                is_primary=participant.is_primary,
            )
            for participant in walkers
        ],
        note=walk.note,
        source=walk.source,
        edited_at=walk.edited_at,
    )


def active_walk(session: Session, pet_id: int | None = None) -> Walk | None:
    """The walk currently in progress, if any."""
    statement = select(Walk).where(Walk.ended_at.is_(None)).order_by(Walk.started_at.desc())
    if pet_id is not None:
        statement = statement.where(Walk.pet_id == pet_id)
    return session.scalars(statement).first()


def walker_names(walk: Walk) -> list[str]:
    ordered = sorted(walk.participants, key=lambda p: (not p.is_primary, p.person.name))
    return [participant.person.name for participant in ordered]


def _link(settings: HouseholdSettings, path: str = "/") -> str | None:
    base = (settings.public_base_url or "").rstrip("/")
    return f"{base}{path}" if base else None


# --------------------------------------------------------------------------
# Writing
# --------------------------------------------------------------------------


def _resolve_people(session: Session, person_ids: list[int]) -> list[Person]:
    people: list[Person] = []
    seen: set[int] = set()
    for person_id in person_ids:
        if person_id in seen:
            continue
        person = session.get(Person, person_id)
        if person is None:
            raise HTTPException(404, f"No such person: {person_id}")
        people.append(person)
        seen.add(person_id)
    return people


def _attach_participants(session: Session, walk: Walk, people: list[Person]) -> None:
    walk.participants.clear()
    session.flush()
    for index, person in enumerate(people):
        session.add(WalkParticipant(walk_id=walk.id, person_id=person.id, is_primary=index == 0))


def start_walk(
    session: Session,
    settings: HouseholdSettings,
    pet_id: int,
    person_id: int,
    also_person_ids: list[int],
    started_at: datetime | None = None,
    source: str = "api",
    note: str = "",
) -> WalkResult:
    if active_walk(session, pet_id) is not None:
        raise HTTPException(409, "A walk is already in progress for this pet")

    people = _resolve_people(session, [person_id, *also_person_ids])
    started = ensure_aware(started_at) if started_at else utcnow()

    walk = Walk(pet_id=pet_id, started_at=started, source=source, note=note)
    session.add(walk)
    session.flush()
    _attach_participants(session, walk, people)
    session.commit()
    session.refresh(walk)

    return WalkResult(
        walk=walk,
        notifications=[messages.walk_started(walk.pet.name, walker_names(walk), _link(settings))],
    )


def end_walk(
    session: Session,
    settings: HouseholdSettings,
    walk: Walk,
    ended_at: datetime | None = None,
) -> WalkResult:
    """Close an in-progress walk with its real duration.

    A walk that ran long because people kept confirming "still walking" is a
    genuine walk: it records its actual duration and stays record-eligible.
    Only the watchdog's auto-close produces an estimate.
    """
    if walk.ended_at is not None:
        raise HTTPException(409, "That walk has already ended")

    ended = ensure_aware(ended_at) if ended_at else utcnow()
    if ended <= walk.started_at:
        raise HTTPException(400, "A walk cannot end before it started")

    tz = get_tz(settings.timezone)
    minutes_before = stats.all_time_walk_minutes(session, walk.pet_id)
    previous_record = stats.longest_walk(session, walk.pet_id, None, None)
    walks_before = stats.count_walks(session, walk.pet_id, None, None) - 1

    walk.ended_at = ended
    walk.duration_seconds = int((ended - walk.started_at).total_seconds())
    session.commit()
    session.refresh(walk)

    return _finish(
        session,
        settings,
        walk,
        tz,
        minutes_before,
        previous_record,
        walks_before,
        estimated=False,
    )


def auto_close_walk(session: Session, settings: HouseholdSettings, walk: Walk) -> WalkResult:
    """Close a walk nobody ended, using an estimated duration.

    Recording the full elapsed time would be worse than useless: an overnight
    forgotten tap would log a 14-hour walk, wreck every average and set a fake
    all-time record. So the walk is logged at the household's estimate and
    permanently barred from records, flagged as an estimate wherever it shows.
    """
    if walk.ended_at is not None:
        return WalkResult(walk=walk)

    tz = get_tz(settings.timezone)
    minutes_before = stats.all_time_walk_minutes(session, walk.pet_id)
    previous_record = stats.longest_walk(session, walk.pet_id, None, None)
    walks_before = stats.count_walks(session, walk.pet_id, None, None) - 1

    estimated_minutes = max(1, settings.walk_estimated_duration_mins)
    walk.ended_at = walk.started_at + timedelta(minutes=estimated_minutes)
    walk.duration_seconds = estimated_minutes * 60
    walk.is_estimated = True
    walk.counts_for_records = False
    session.commit()
    session.refresh(walk)

    result = _finish(
        session,
        settings,
        walk,
        tz,
        minutes_before,
        previous_record,
        walks_before,
        estimated=True,
    )
    result.notifications.insert(
        0, messages.walk_auto_closed(walk.pet.name, estimated_minutes, _link(settings))
    )
    return result


def _finish(
    session: Session,
    settings: HouseholdSettings,
    walk: Walk,
    tz,
    minutes_before: int,
    previous_record,
    walks_before: int,
    estimated: bool,
) -> WalkResult:
    """Shared post-completion work: tally, records, milestones, messages."""
    day_start, day_end = period_bounds("today", tz)
    walks_today = stats.count_walks(session, walk.pet_id, day_start, day_end)
    minutes_after = stats.all_time_walk_minutes(session, walk.pet_id)
    names = walker_names(walk)
    duration_mins = (walk.duration_seconds or 0) // 60

    notifications = [
        messages.walk_ended(
            walk.pet.name, names, duration_mins, walks_today, estimated, _link(settings)
        )
    ]

    record_broken = False
    if walk.counts_for_records and walks_before >= 1:
        previous_seconds = (
            None if previous_record.duration_mins is None else previous_record.duration_mins * 60
        )
        beats_record = previous_record.walk_id is None or (walk.duration_seconds or 0) > (
            previous_seconds or 0
        )
        if beats_record:
            record_broken = True
            notifications.append(
                messages.record_broken(
                    walk.pet.name,
                    names,
                    duration_mins,
                    previous_record.duration_mins,
                    previous_record.holders,
                    _link(settings, "/stats"),
                )
            )

    primary = next(
        (participant.person_id for participant in walk.participants if participant.is_primary),
        None,
    )
    crossed = record_crossings(
        session, walk.pet_id, settings, minutes_before, minutes_after, primary
    )
    total_km = minutes_after / 60 * (settings.walking_pace_kmh or 5.0)
    for milestone in crossed:
        notifications.append(
            messages.milestone_crossed(
                walk.pet.name,
                names[0] if names else None,
                milestone.label,
                milestone.description,
                total_km,
                _link(settings, "/stats"),
            )
        )

    return WalkResult(
        walk=walk,
        notifications=notifications,
        record_broken=record_broken,
        milestones_crossed=crossed,
    )


def create_manual_walk(
    session: Session,
    pet_id: int,
    person_id: int,
    also_person_ids: list[int],
    started_at: datetime,
    ended_at: datetime,
    note: str = "",
    is_estimated: bool = False,
) -> Walk:
    """Backfill a completed walk that happened while the app was unavailable."""
    started = ensure_aware(started_at)
    ended = ensure_aware(ended_at)
    if ended <= started:
        raise HTTPException(400, "A walk cannot end before it started")

    people = _resolve_people(session, [person_id, *also_person_ids])
    walk = Walk(
        pet_id=pet_id,
        started_at=started,
        ended_at=ended,
        duration_seconds=int((ended - started).total_seconds()),
        is_estimated=is_estimated,
        counts_for_records=not is_estimated,
        source="manual",
        note=note,
    )
    session.add(walk)
    session.flush()
    _attach_participants(session, walk, people)
    session.commit()
    session.refresh(walk)
    return walk


def update_walk(session: Session, walk: Walk, changes: dict) -> Walk:
    """Edit a walk after the fact.

    Correcting an auto-closed walk to its real times is the main use: clearing
    `is_estimated` restores record eligibility, so a walk that was wrongly
    guessed at can take its rightful place on the leaderboard.
    """
    if "person_id" in changes or "also_person_ids" in changes:
        primary = changes.get("person_id")
        if primary is None:
            primary = next(
                (p.person_id for p in walk.participants if p.is_primary),
                walk.participants[0].person_id if walk.participants else None,
            )
        others = changes.get("also_person_ids")
        if others is None:
            others = [
                p.person_id
                for p in walk.participants
                if not p.is_primary and p.person_id != primary
            ]
        _attach_participants(session, walk, _resolve_people(session, [primary, *others]))

    if changes.get("started_at") is not None:
        walk.started_at = ensure_aware(changes["started_at"])
    if changes.get("ended_at") is not None:
        walk.ended_at = ensure_aware(changes["ended_at"])
    if changes.get("note") is not None:
        walk.note = changes["note"]
    if changes.get("is_estimated") is not None:
        walk.is_estimated = changes["is_estimated"]
        walk.counts_for_records = not changes["is_estimated"]

    if walk.ended_at is not None:
        if walk.ended_at <= walk.started_at:
            raise HTTPException(400, "A walk cannot end before it started")
        walk.duration_seconds = int((walk.ended_at - walk.started_at).total_seconds())
    else:
        walk.duration_seconds = None

    walk.edited_at = utcnow()
    session.commit()
    session.refresh(walk)
    return walk


# --------------------------------------------------------------------------
# Check-ins
# --------------------------------------------------------------------------


def open_checkin(session: Session, walk_id: int) -> WalkCheckin | None:
    """The unanswered prompt for a walk, if one is outstanding."""
    return session.scalars(
        select(WalkCheckin)
        .where(WalkCheckin.walk_id == walk_id)
        .where(WalkCheckin.confirmed_at.is_(None))
        .order_by(WalkCheckin.prompted_at.desc())
    ).first()


def create_checkin(
    session: Session, settings: HouseholdSettings, walk: Walk
) -> tuple[WalkCheckin, Notification]:
    """Prompt the family to confirm a long-running walk is still going."""
    now = utcnow()
    checkin = WalkCheckin(
        walk_id=walk.id,
        prompted_at=now,
        next_check_at=now + timedelta(minutes=max(1, settings.walk_autoclose_grace_mins)),
        confirm_token=secrets.token_urlsafe(24),
    )
    session.add(checkin)
    session.commit()
    session.refresh(checkin)

    elapsed = int((now - walk.started_at).total_seconds() // 60)
    base = (settings.public_base_url or "").rstrip("/")
    confirm_url = f"{base}/confirm/{checkin.confirm_token}"
    return checkin, messages.walk_checkin(walk.pet.name, elapsed, confirm_url)


def confirm_checkin(
    session: Session, settings: HouseholdSettings, token: str, person_id: int | None = None
) -> Walk:
    """Record a "yes, still walking" response and push the deadline out.

    Repeatable: a genuinely long walk can be confirmed as many times as it
    takes, each one buying another `walk_checkin_repeat_mins`.
    """
    checkin = session.scalars(select(WalkCheckin).where(WalkCheckin.confirm_token == token)).first()
    if checkin is None:
        raise HTTPException(404, "That confirmation link is not valid")

    walk = session.get(Walk, checkin.walk_id)
    if walk is None:
        raise HTTPException(404, "That walk no longer exists")
    if walk.ended_at is not None:
        raise HTTPException(409, "That walk has already ended")

    now = utcnow()
    checkin.confirmed_at = now
    checkin.confirmed_by_person_id = person_id
    checkin.next_check_at = now + timedelta(minutes=max(1, settings.walk_checkin_repeat_mins))
    session.commit()
    session.refresh(walk)
    return walk
