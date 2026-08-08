"""Walk start, end, correction and check-in confirmation."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db, get_settings
from ..models import Walk
from ..schemas import WalkEndIn, WalkManualIn, WalkOut, WalkStartIn, WalkUpdate
from ..services import walks as walk_service
from ..services.announce import announce
from .pets import resolve_pet_id

router = APIRouter(prefix="/api/walks", tags=["walks"])


def _event_payload(walk: Walk) -> dict:
    return {
        "walk_id": walk.id,
        "pet": walk.pet.name,
        "walkers": walk_service.walker_names(walk),
        "started_at": walk.started_at.isoformat(),
        "ended_at": walk.ended_at.isoformat() if walk.ended_at else None,
        "duration_mins": None if walk.duration_seconds is None else walk.duration_seconds // 60,
        "is_estimated": walk.is_estimated,
    }


# Specific paths first — otherwise "/active" would match "/{walk_id}".


@router.get("/active", response_model=WalkOut | None)
def get_active_walk(
    pet_id: int | None = None, session: Session = Depends(get_db)
) -> WalkOut | None:
    walk = walk_service.active_walk(session, pet_id)
    return walk_service.serialize(walk) if walk else None


@router.post("/start", response_model=WalkOut, status_code=201)
def start_walk(
    payload: WalkStartIn,
    background: BackgroundTasks,
    session: Session = Depends(get_db),
) -> WalkOut:
    settings = get_settings(session)
    pet_id = resolve_pet_id(session, payload.pet_id)
    result = walk_service.start_walk(
        session,
        settings,
        pet_id=pet_id,
        person_id=payload.person_id,
        also_person_ids=payload.also_person_ids,
        started_at=payload.started_at,
        source=payload.source,
        note=payload.note,
    )
    events.publish("walk.started", {"walk_id": result.walk.id})
    background.add_task(announce, result.notifications, "walk.started", _event_payload(result.walk))
    return walk_service.serialize(result.walk)


@router.post("/end", response_model=WalkOut)
def end_active_walk(
    background: BackgroundTasks,
    payload: WalkEndIn | None = None,
    pet_id: int | None = None,
    session: Session = Depends(get_db),
) -> WalkOut:
    """End whichever walk is in progress.

    This is what the NFC tag and the kiosk's "End Walk" button call: no walk id
    and no questions, it just closes out whoever was recorded at the start.
    """
    walk = walk_service.active_walk(session, pet_id)
    if walk is None:
        raise HTTPException(404, "No walk is currently in progress")
    return _end(session, walk, payload, background)


@router.post("/manual", response_model=WalkOut, status_code=201)
def create_manual_walk(payload: WalkManualIn, session: Session = Depends(get_db)) -> WalkOut:
    pet_id = resolve_pet_id(session, payload.pet_id)
    walk = walk_service.create_manual_walk(
        session,
        pet_id=pet_id,
        person_id=payload.person_id,
        also_person_ids=payload.also_person_ids,
        started_at=payload.started_at,
        ended_at=payload.ended_at,
        note=payload.note,
        is_estimated=payload.is_estimated,
    )
    events.publish("walk.changed", {"walk_id": walk.id})
    return walk_service.serialize(walk)


@router.get("", response_model=list[WalkOut])
def list_walks(
    pet_id: int | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_db),
) -> list[WalkOut]:
    statement = select(Walk).order_by(Walk.started_at.desc()).limit(limit).offset(offset)
    if pet_id is not None:
        statement = statement.where(Walk.pet_id == pet_id)
    return [walk_service.serialize(walk) for walk in session.scalars(statement)]


@router.get("/{walk_id}", response_model=WalkOut)
def get_walk(walk_id: int, session: Session = Depends(get_db)) -> WalkOut:
    walk = session.get(Walk, walk_id)
    if walk is None:
        raise HTTPException(404, "No such walk")
    return walk_service.serialize(walk)


@router.post("/{walk_id}/end", response_model=WalkOut)
def end_walk(
    walk_id: int,
    background: BackgroundTasks,
    payload: WalkEndIn | None = None,
    session: Session = Depends(get_db),
) -> WalkOut:
    walk = session.get(Walk, walk_id)
    if walk is None:
        raise HTTPException(404, "No such walk")
    return _end(session, walk, payload, background)


def _end(
    session: Session, walk: Walk, payload: WalkEndIn | None, background: BackgroundTasks
) -> WalkOut:
    settings = get_settings(session)
    result = walk_service.end_walk(session, settings, walk, payload.ended_at if payload else None)
    events.publish("walk.ended", {"walk_id": result.walk.id})
    background.add_task(announce, result.notifications, "walk.ended", _event_payload(result.walk))
    return walk_service.serialize(result.walk)


@router.patch("/{walk_id}", response_model=WalkOut)
def update_walk(walk_id: int, payload: WalkUpdate, session: Session = Depends(get_db)) -> WalkOut:
    walk = session.get(Walk, walk_id)
    if walk is None:
        raise HTTPException(404, "No such walk")
    updated = walk_service.update_walk(session, walk, payload.model_dump(exclude_unset=True))
    events.publish("walk.changed", {"walk_id": walk_id})
    return walk_service.serialize(updated)


@router.delete("/{walk_id}", status_code=204)
def delete_walk(walk_id: int, session: Session = Depends(get_db)) -> None:
    walk = session.get(Walk, walk_id)
    if walk is None:
        raise HTTPException(404, "No such walk")
    session.delete(walk)
    session.commit()
    events.publish("walk.changed", {"walk_id": walk_id})
