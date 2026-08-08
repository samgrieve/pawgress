"""Potty logging and history."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db, get_settings
from ..models import PottyEvent
from ..periods import get_tz
from ..schemas import PottyIn, PottyOut, PottySummaryOut, PottyUpdate
from ..services import potty as potty_service
from ..services.announce import announce
from .pets import resolve_pet_id

router = APIRouter(prefix="/api/potty", tags=["potty"])


@router.get("", response_model=list[PottyOut])
def list_potty(
    pet_id: int | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_db),
) -> list[PottyOut]:
    statement = (
        select(PottyEvent).order_by(PottyEvent.occurred_at.desc()).limit(limit).offset(offset)
    )
    if pet_id is not None:
        statement = statement.where(PottyEvent.pet_id == pet_id)
    return [potty_service.serialize(event) for event in session.scalars(statement)]


@router.get("/summary", response_model=PottySummaryOut)
def potty_summary(
    pet_id: int | None = None,
    days: int = Query(14, ge=1, le=90),
    session: Session = Depends(get_db),
) -> PottySummaryOut:
    settings = get_settings(session)
    return potty_service.summary(
        session, resolve_pet_id(session, pet_id), get_tz(settings.timezone), days
    )


@router.post("", response_model=PottyOut, status_code=201)
def create_potty(
    payload: PottyIn,
    background: BackgroundTasks,
    session: Session = Depends(get_db),
) -> PottyOut:
    settings = get_settings(session)
    pet_id = resolve_pet_id(session, payload.pet_id)
    event = potty_service.log_potty(
        session,
        settings,
        pet_id=pet_id,
        kind=payload.kind,
        person_id=payload.person_id,
        occurred_at=payload.occurred_at,
        consistency=payload.consistency,
        was_accident=payload.was_accident,
        note=payload.note,
        source=payload.source,
        confirm=payload.confirm,
    )
    result = potty_service.serialize(event)
    events.publish("potty.logged", {"potty_id": event.id})
    # Quiet, like feeds: an automation hook, not a push to four phones.
    background.add_task(
        announce,
        [],
        "potty.logged",
        {
            "pet": event.pet.name,
            "kind": event.kind,
            "was_accident": event.was_accident,
            "at": event.occurred_at.isoformat(),
        },
    )
    return result


@router.patch("/{potty_id}", response_model=PottyOut)
def update_potty(
    potty_id: int, payload: PottyUpdate, session: Session = Depends(get_db)
) -> PottyOut:
    event = session.get(PottyEvent, potty_id)
    if event is None:
        raise HTTPException(404, "No such potty event")
    updated = potty_service.update_potty(session, event, payload.model_dump(exclude_unset=True))
    events.publish("potty.changed", {"potty_id": potty_id})
    return potty_service.serialize(updated)


@router.delete("/{potty_id}", status_code=204)
def delete_potty(potty_id: int, session: Session = Depends(get_db)) -> None:
    event = session.get(PottyEvent, potty_id)
    if event is None:
        raise HTTPException(404, "No such potty event")
    session.delete(event)
    session.commit()
    events.publish("potty.changed", {"potty_id": potty_id})
