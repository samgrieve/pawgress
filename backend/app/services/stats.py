"""Aggregate queries.

Everything here is derived from the `feeds` and `walks` tables at read time.
Nothing is cached and nothing is stored, which is the whole point: the system
this replaces kept ~50 hand-maintained counters in sync from automations, and
they drifted. A query cannot drift.

Two conventions worth stating, because they show up in every number the app
displays:

* A walk **counts** toward a period based on when it *started*, including one
  that is still in progress — if the dog is out right now, that is a walk
  today.
* A walk's **minutes** only count once it has finished, since an unfinished
  walk has no duration yet.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from ..models import Feed, Person, PottyEvent, Walk, WalkParticipant
from ..periods import local_date_of, period_bounds, utcnow
from ..schemas import PersonStat, RecordOut, TotalsOut

Bound = datetime | None


def _apply_window(statement: Select, column, start: Bound, end: Bound) -> Select:
    if start is not None:
        statement = statement.where(column >= start)
    if end is not None:
        statement = statement.where(column < end)
    return statement


def count_walks(session: Session, pet_id: int, start: Bound, end: Bound) -> int:
    statement = select(func.count()).select_from(Walk).where(Walk.pet_id == pet_id)
    return session.scalar(_apply_window(statement, Walk.started_at, start, end)) or 0


def walk_minutes(session: Session, pet_id: int, start: Bound, end: Bound) -> int:
    statement = (
        select(func.coalesce(func.sum(Walk.duration_seconds), 0))
        .where(Walk.pet_id == pet_id)
        .where(Walk.ended_at.is_not(None))
    )
    seconds = session.scalar(_apply_window(statement, Walk.started_at, start, end)) or 0
    return int(seconds // 60)


def count_feeds(session: Session, pet_id: int, start: Bound, end: Bound) -> int:
    statement = select(func.count()).select_from(Feed).where(Feed.pet_id == pet_id)
    return session.scalar(_apply_window(statement, Feed.occurred_at, start, end)) or 0


def count_potty(session: Session, pet_id: int, start: Bound, end: Bound) -> int:
    statement = select(func.count()).select_from(PottyEvent).where(PottyEvent.pet_id == pet_id)
    return session.scalar(_apply_window(statement, PottyEvent.occurred_at, start, end)) or 0


def count_accidents(session: Session, pet_id: int, start: Bound, end: Bound) -> int:
    statement = (
        select(func.count())
        .select_from(PottyEvent)
        .where(PottyEvent.pet_id == pet_id)
        .where(PottyEvent.was_accident.is_(True))
    )
    return session.scalar(_apply_window(statement, PottyEvent.occurred_at, start, end)) or 0


def totals(session: Session, pet_id: int, start: Bound, end: Bound) -> TotalsOut:
    return TotalsOut(
        walks=count_walks(session, pet_id, start, end),
        walk_minutes=walk_minutes(session, pet_id, start, end),
        feeds=count_feeds(session, pet_id, start, end),
        potty=count_potty(session, pet_id, start, end),
        accidents=count_accidents(session, pet_id, start, end),
    )


def per_person(session: Session, pet_id: int, start: Bound, end: Bound) -> list[PersonStat]:
    """Per-walker and per-feeder totals.

    Walk credit goes through `walk_participants`, so every walker on a
    multi-walker walk is counted — not just whoever started it.
    """
    walk_statement = (
        select(
            WalkParticipant.person_id,
            func.count(func.distinct(Walk.id)),
            func.coalesce(
                func.sum(func.coalesce(Walk.duration_seconds, 0)),
                0,
            ),
        )
        .join(Walk, Walk.id == WalkParticipant.walk_id)
        .where(Walk.pet_id == pet_id)
        .group_by(WalkParticipant.person_id)
    )
    walk_rows = session.execute(_apply_window(walk_statement, Walk.started_at, start, end)).all()

    feed_statement = (
        select(Feed.person_id, func.count()).where(Feed.pet_id == pet_id).group_by(Feed.person_id)
    )
    feed_rows = session.execute(_apply_window(feed_statement, Feed.occurred_at, start, end)).all()

    walks_by_person = {row[0]: (row[1], int(row[2] // 60)) for row in walk_rows}
    feeds_by_person = {row[0]: row[1] for row in feed_rows}

    people = session.scalars(select(Person).order_by(Person.display_order, Person.name)).all()

    stats: list[PersonStat] = []
    for person in people:
        walks, minutes = walks_by_person.get(person.id, (0, 0))
        feeds = feeds_by_person.get(person.id, 0)
        # Inactive people stay visible only while they still have numbers.
        if not person.is_active and not (walks or feeds):
            continue
        stats.append(
            PersonStat(
                person_id=person.id,
                name=person.name,
                colour=person.colour,
                emoji=person.emoji,
                walks=walks,
                walk_minutes=minutes,
                feeds=feeds,
            )
        )
    stats.sort(key=lambda stat: (-stat.walks, -stat.walk_minutes, stat.name))
    return stats


def longest_walk(session: Session, pet_id: int, start: Bound, end: Bound) -> RecordOut:
    """The record walk for a window.

    Auto-closed walks carry `counts_for_records = False` and are excluded here,
    so an estimated duration can never set a record.
    """
    statement = (
        select(Walk)
        .where(Walk.pet_id == pet_id)
        .where(Walk.ended_at.is_not(None))
        .where(Walk.counts_for_records.is_(True))
        .where(Walk.duration_seconds.is_not(None))
        .order_by(Walk.duration_seconds.desc(), Walk.started_at.desc())
        .limit(1)
    )
    walk = session.scalars(_apply_window(statement, Walk.started_at, start, end)).first()
    if walk is None:
        return RecordOut()
    return RecordOut(
        walk_id=walk.id,
        duration_mins=int((walk.duration_seconds or 0) // 60),
        holders=[participant.person.name for participant in walk.participants],
        achieved_on=walk.started_at,
    )


def walk_local_dates(session: Session, pet_id: int, tz: ZoneInfo) -> set[date]:
    """Every local date with at least one walk."""
    starts = session.scalars(
        select(Walk.started_at).where(Walk.pet_id == pet_id).order_by(Walk.started_at.desc())
    ).all()
    return {local_date_of(start, tz) for start in starts}


def current_streak(session: Session, pet_id: int, tz: ZoneInfo, now: datetime | None = None) -> int:
    """Consecutive days ending today with at least one walk.

    Today counts only once it has a walk, but an empty today does not break the
    streak — at 9am you have not failed yet, so the run from yesterday still
    stands. It breaks once a whole day has passed with nothing logged.
    """
    walked = walk_local_dates(session, pet_id, tz)
    if not walked:
        return 0

    today = local_date_of(now or utcnow(), tz)
    cursor = today if today in walked else today - timedelta(days=1)

    streak = 0
    while cursor in walked:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def all_time_walk_minutes(session: Session, pet_id: int) -> int:
    return walk_minutes(session, pet_id, None, None)


def period_stats(session: Session, pet_id: int, period: str, tz: ZoneInfo) -> dict:
    """Everything the stats screen needs for one period."""
    start, end = period_bounds(period, tz)
    week_start, week_end = period_bounds("week", tz)
    return {
        "period": period,
        "starts_at": start,
        "ends_at": end,
        "totals": totals(session, pet_id, start, end),
        "per_person": per_person(session, pet_id, start, end),
        "longest_walk_week": longest_walk(session, pet_id, week_start, week_end),
        "longest_walk_all_time": longest_walk(session, pet_id, None, None),
        "streak_days": current_streak(session, pet_id, tz),
        "all_time": totals(session, pet_id, None, None),
    }
