"""Potty logging.

Like a feed, a potty is a single instant logged with one tap. Unlike a feed,
it happens six or eight times a day, so the once-a-day duplicate guard feeds
use would be actively wrong here — it would ask "already logged today, log
another anyway?" on every trip after the first.

What *is* worth catching is a double tap: two of the same thing within a
minute or so, from a tablet that didn't visibly respond fast enough. That gets
the same 409-and-confirm treatment feeds use for their own duplicate case, so
the frontend needs no new machinery.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from ..models import HouseholdSettings, Person, PottyEvent
from ..periods import (
    day_bounds,
    ensure_aware,
    get_tz,
    local_date_of,
    to_local,
    utcnow,
)
from ..schemas import LastPottyOut, PottyDayOut, PottyOut, PottySummaryOut

#: Two identical logs closer together than this are treated as one tap that
#: didn't look like it worked. Long enough to catch an impatient double tap,
#: short enough that a genuine second wee is never questioned.
DOUBLE_TAP_WINDOW = timedelta(seconds=90)


def serialize(event: PottyEvent) -> PottyOut:
    return PottyOut(
        id=event.id,
        pet_id=event.pet_id,
        pet_name=event.pet.name,
        person_id=event.person_id,
        person_name=event.person.name if event.person else None,
        occurred_at=event.occurred_at,
        kind=event.kind,
        consistency=event.consistency,
        was_accident=event.was_accident,
        note=event.note,
        source=event.source,
        edited_at=event.edited_at,
    )


def log_potty(
    session: Session,
    settings: HouseholdSettings,
    pet_id: int,
    kind: str,
    person_id: int | None = None,
    occurred_at: datetime | None = None,
    consistency: int | None = None,
    was_accident: bool = False,
    note: str = "",
    source: str = "api",
    confirm: bool = False,
) -> PottyEvent:
    if person_id is not None and session.get(Person, person_id) is None:
        raise HTTPException(404, f"No such person: {person_id}")

    when = ensure_aware(occurred_at) if occurred_at else utcnow()

    if not confirm:
        recent = _recent_duplicate(session, pet_id, kind, when)
        if recent is not None:
            tz = get_tz(settings.timezone)
            seconds = int(abs((when - recent.occurred_at).total_seconds()))
            raise HTTPException(
                409,
                f"A {kind} was logged {seconds}s ago at "
                f"{to_local(recent.occurred_at, tz).strftime('%H:%M')}. Log another anyway?",
            )

    event = PottyEvent(
        pet_id=pet_id,
        person_id=person_id,
        occurred_at=when,
        kind=kind,
        consistency=consistency,
        was_accident=was_accident,
        note=note,
        source=source,
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    return event


def _recent_duplicate(
    session: Session, pet_id: int, kind: str, when: datetime
) -> PottyEvent | None:
    """The same kind of event logged within `DOUBLE_TAP_WINDOW` of `when`."""
    return session.scalars(
        select(PottyEvent)
        .where(PottyEvent.pet_id == pet_id)
        .where(PottyEvent.kind == kind)
        .where(PottyEvent.occurred_at > when - DOUBLE_TAP_WINDOW)
        .where(PottyEvent.occurred_at < when + DOUBLE_TAP_WINDOW)
        .order_by(PottyEvent.occurred_at.desc(), PottyEvent.id.desc())
        .limit(1)
    ).first()


def update_potty(session: Session, event: PottyEvent, changes: dict) -> PottyEvent:
    if "person_id" in changes:
        person_id = changes["person_id"]
        if person_id is not None and session.get(Person, person_id) is None:
            raise HTTPException(404, "No such person")
        event.person_id = person_id
    if changes.get("occurred_at") is not None:
        event.occurred_at = ensure_aware(changes["occurred_at"])
    if changes.get("kind") is not None:
        event.kind = changes["kind"]
    if "consistency" in changes:
        event.consistency = changes["consistency"]
    if changes.get("was_accident") is not None:
        event.was_accident = changes["was_accident"]
    if changes.get("note") is not None:
        event.note = changes["note"]

    # A pee has nothing to score, so moving an event to `pee` drops the score
    # rather than leaving an orphaned number the check constraint would allow
    # but nothing would ever display.
    if event.kind == "pee":
        event.consistency = None

    event.edited_at = utcnow()
    session.commit()
    session.refresh(event)
    return event


def last_potty(session: Session, pet_id: int) -> LastPottyOut:
    """Most recent trip, at any time — the kiosk shows "last: 💩 14:32".

    Ties break on `id` so two events logged in the same second resolve to the
    one written last, rather than to whichever the query planner happened to
    reach first.
    """
    event = session.scalars(
        select(PottyEvent)
        .where(PottyEvent.pet_id == pet_id)
        .order_by(PottyEvent.occurred_at.desc(), PottyEvent.id.desc())
        .limit(1)
    ).first()
    if event is None:
        return LastPottyOut()
    return LastPottyOut(
        at=event.occurred_at,
        kind=event.kind,
        person_name=event.person.name if event.person else None,
    )


def summary(session: Session, pet_id: int, tz: ZoneInfo, days: int = 14) -> PottySummaryOut:
    """Per-local-day tallies for the last `days` days, most recent last.

    Bucketed in Python from raw rows rather than with a SQL date function:
    SQLite would have to be told the timezone, and the whole point of
    `periods.py` is that only one module works out where a local day starts.
    """
    today = local_date_of(utcnow(), tz)
    first = today - timedelta(days=days - 1)
    start, _ = day_bounds(first, tz)
    _, end = day_bounds(today, tz)

    buckets: dict[str, PottyDayOut] = {}
    for offset in range(days):
        current = first + timedelta(days=offset)
        buckets[current.isoformat()] = PottyDayOut(local_date=current, pees=0, poos=0, accidents=0)

    events = session.scalars(
        select(PottyEvent)
        .where(PottyEvent.pet_id == pet_id)
        .where(PottyEvent.occurred_at >= start)
        .where(PottyEvent.occurred_at < end)
    )
    total = 0
    accidents = 0
    for event in events:
        bucket = buckets.get(local_date_of(event.occurred_at, tz).isoformat())
        if bucket is None:  # pragma: no cover — outside the window we selected
            continue
        if event.kind in ("pee", "both"):
            bucket.pees += 1
        if event.kind in ("poo", "both"):
            bucket.poos += 1
        if event.was_accident:
            bucket.accidents += 1
            accidents += 1
        total += 1

    return PottySummaryOut(
        days=list(buckets.values()),
        total=total,
        accidents=accidents,
        per_day=round(total / days, 1),
    )


def count_today(session: Session, pet_id: int, tz: ZoneInfo) -> tuple[int, int]:
    """`(trips, accidents)` so far today — two numbers, one scan."""
    start, end = day_bounds(local_date_of(utcnow(), tz), tz)
    row = session.execute(
        select(
            func.count(),
            func.coalesce(func.sum(cast(PottyEvent.was_accident, Integer)), 0),
        )
        .select_from(PottyEvent)
        .where(PottyEvent.pet_id == pet_id)
        .where(PottyEvent.occurred_at >= start)
        .where(PottyEvent.occurred_at < end)
    ).one()
    return int(row[0] or 0), int(row[1] or 0)
