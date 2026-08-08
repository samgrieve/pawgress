"""Handles walks nobody ended.

This was the worst recurring bug in the Home Assistant version: someone taps to
start a walk, comes home, forgets to tap again, and the walk sits open. Logging
the true elapsed time then produces a nine-hour "walk" that ruins every average
and sets an unbeatable fake record.

The state machine, evaluated once a minute against each open walk:

1. Quiet until `walk_checkin_after_mins` (90) has passed.
2. Then ask the family "is the dog still out?" and start a grace period of
   `walk_autoclose_grace_mins` (30).
3. Someone confirms → the walk is genuinely still going. Ask again in
   `walk_checkin_repeat_mins` (60). Repeatable without limit, and when they
   finally tap to end it the *real* duration is recorded and stays
   record-eligible.
4. Nobody confirms before the grace period expires → close it at the
   household's estimate, flagged as an estimate and barred from records.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import events
from ..db import get_settings, session_scope
from ..models import HouseholdSettings, Walk
from ..periods import utcnow
from ..services import walks as walk_service
from ..services.announce import announce

logger = logging.getLogger(__name__)


def run_walk_watchdog() -> None:
    with session_scope() as session:
        settings = get_settings(session)
        open_walks = session.scalars(select(Walk).where(Walk.ended_at.is_(None))).all()
        for walk in open_walks:
            try:
                _evaluate(session, settings, walk)
            except Exception:  # noqa: BLE001 - one bad walk must not stop the rest
                logger.exception("watchdog failed for walk %s", walk.id)


def _evaluate(session: Session, settings: HouseholdSettings, walk: Walk) -> None:
    now = utcnow()
    elapsed_minutes = (now - walk.started_at).total_seconds() / 60
    latest = _latest_checkin(session, walk.id)

    if latest is None:
        if elapsed_minutes >= settings.walk_checkin_after_mins:
            _prompt(session, settings, walk)
        return

    if now < latest.next_check_at:
        return

    if latest.confirmed_at is None:
        _auto_close(session, settings, walk)
    else:
        # Confirmed earlier and still going — check in again.
        _prompt(session, settings, walk)


def _latest_checkin(session: Session, walk_id: int):
    from ..models import WalkCheckin

    return session.scalars(
        select(WalkCheckin)
        .where(WalkCheckin.walk_id == walk_id)
        .order_by(WalkCheckin.prompted_at.desc())
        .limit(1)
    ).first()


def _prompt(session: Session, settings: HouseholdSettings, walk: Walk) -> None:
    _, notification = walk_service.create_checkin(session, settings, walk)
    logger.info("asking whether walk %s is still going", walk.id)
    events.publish("walk.checkin", {"walk_id": walk.id})
    announce([notification])


def _auto_close(session: Session, settings: HouseholdSettings, walk: Walk) -> None:
    result = walk_service.auto_close_walk(session, settings, walk)
    logger.info(
        "auto-closed walk %s at an estimated %s minutes",
        walk.id,
        settings.walk_estimated_duration_mins,
    )
    events.publish("walk.ended", {"walk_id": walk.id, "auto_closed": True})
    announce(
        result.notifications,
        "walk.ended",
        {
            "walk_id": walk.id,
            "pet": walk.pet.name,
            "walkers": walk_service.walker_names(walk),
            "duration_mins": (walk.duration_seconds or 0) // 60,
            "is_estimated": True,
            "auto_closed": True,
        },
    )
