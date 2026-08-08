"""Current state.

Consumed by three things: the kiosk (on load and after every SSE event), the
NFC pages (to decide whether a tap starts or ends a walk), and Home Assistant
REST sensors. The last of those means the shape is a published contract —
add fields freely, but don't rename or remove them without a good reason.

Left outside the password gate so HA can poll it without embedding a
credential in its configuration.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db, get_settings
from ..periods import get_tz, local_now, period_bounds
from ..schemas import LastFedOut, LastPottyOut, PersonOut, PetOut, StatusOut
from ..services import feeds as feed_service
from ..services import health as health_service
from ..services import potty as potty_service
from ..services import stats
from ..services import walks as walk_service
from ..services import weights as weight_service
from .people import list_people
from .pets import list_pets

router = APIRouter(prefix="/api", tags=["status"])


@router.get("/status", response_model=StatusOut)
def read_status(pet_id: int | None = None, session: Session = Depends(get_db)) -> StatusOut:
    settings = get_settings(session)
    tz = get_tz(settings.timezone)
    pets = list_pets(session)
    people = list_people(session)

    if pet_id is None:
        pet_id = pets[0].id if pets else None

    walk = walk_service.active_walk(session, pet_id) if pet_id else None
    day_start, day_end = period_bounds("today", tz)

    if pet_id is None:
        # Fresh install: no pet yet, so there is nothing to count.
        return StatusOut(
            household_name=settings.household_name,
            timezone=settings.timezone,
            local_time=local_now(tz),
            pets=[],
            people=[PersonOut.model_validate(person) for person in people],
            walk_in_progress=False,
            current_walk=None,
            walkers_out=[],
            walks_today=0,
            walk_minutes_today=0,
            feeds_today=0,
            fed_morning=LastFedOut(),
            fed_evening=LastFedOut(),
            streak_days=0,
            daily_walk_target=settings.daily_walk_target,
            setup_complete=settings.setup_complete,
            last_potty=LastPottyOut(),
            weight_unit=settings.weight_unit,
        )

    potty_today, accidents_today = potty_service.count_today(session, pet_id, tz)

    return StatusOut(
        household_name=settings.household_name,
        timezone=settings.timezone,
        local_time=local_now(tz),
        pets=[PetOut.model_validate(pet) for pet in pets],
        people=[PersonOut.model_validate(person) for person in people],
        walk_in_progress=walk is not None,
        current_walk=walk_service.serialize(walk) if walk else None,
        walkers_out=walk_service.walker_names(walk) if walk else [],
        walks_today=stats.count_walks(session, pet_id, day_start, day_end),
        walk_minutes_today=stats.walk_minutes(session, pet_id, day_start, day_end),
        feeds_today=stats.count_feeds(session, pet_id, day_start, day_end),
        fed_morning=feed_service.last_feed_today(session, settings, pet_id, "morning"),
        fed_evening=feed_service.last_feed_today(session, settings, pet_id, "evening"),
        streak_days=stats.current_streak(session, pet_id, tz),
        daily_walk_target=settings.daily_walk_target,
        setup_complete=settings.setup_complete,
        last_potty=potty_service.last_potty(session, pet_id),
        potty_today=potty_today,
        accidents_today=accidents_today,
        latest_weight=weight_service.latest(session, pet_id),
        weight_unit=settings.weight_unit,
        open_health_notes=health_service.count_open(session, pet_id),
    )
