"""Health notes, incidents and their tags."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db
from ..models import HealthNote, HealthTag
from ..schemas import (
    HealthNoteIn,
    HealthNoteKind,
    HealthNoteOut,
    HealthNoteUpdate,
    HealthTagOut,
    HealthTagUpdate,
)
from ..services import health as health_service
from ..services.announce import announce
from .pets import resolve_pet_id

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("/notes", response_model=list[HealthNoteOut])
def list_notes(
    pet_id: int | None = None,
    kind: HealthNoteKind | None = None,
    tag: str | None = None,
    open_only: bool = Query(False, alias="open"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_db),
) -> list[HealthNoteOut]:
    notes = health_service.list_notes(
        session,
        resolve_pet_id(session, pet_id),
        kind=kind,
        tag=tag,
        open_only=open_only,
        limit=limit,
        offset=offset,
    )
    return [health_service.serialize(note) for note in notes]


@router.post("/notes", response_model=HealthNoteOut, status_code=201)
def create_note(
    payload: HealthNoteIn,
    background: BackgroundTasks,
    session: Session = Depends(get_db),
) -> HealthNoteOut:
    pet_id = resolve_pet_id(session, payload.pet_id)
    note = health_service.log_note(
        session,
        pet_id=pet_id,
        kind=payload.kind,
        body=payload.body,
        person_id=payload.person_id,
        occurred_at=payload.occurred_at,
        tags=payload.tags,
        resolved_at=payload.resolved_at,
        source=payload.source,
    )
    result = health_service.serialize(note)
    events.publish("health_note.logged", {"note_id": note.id})
    background.add_task(
        announce,
        [],
        "health_note.logged",
        {
            "pet": note.pet.name,
            "kind": note.kind,
            "body": note.body,
            "tags": result.tags,
            "at": note.occurred_at.isoformat(),
        },
    )
    return result


@router.patch("/notes/{note_id}", response_model=HealthNoteOut)
def update_note(
    note_id: int, payload: HealthNoteUpdate, session: Session = Depends(get_db)
) -> HealthNoteOut:
    note = session.get(HealthNote, note_id)
    if note is None:
        raise HTTPException(404, "No such note")
    updated = health_service.update_note(session, note, payload.model_dump(exclude_unset=True))
    events.publish("health_note.changed", {"note_id": note_id})
    return health_service.serialize(updated)


@router.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: int, session: Session = Depends(get_db)) -> None:
    note = session.get(HealthNote, note_id)
    if note is None:
        raise HTTPException(404, "No such note")
    health_service.delete_note(session, note)
    events.publish("health_note.changed", {"note_id": note_id})


@router.get("/tags", response_model=list[HealthTagOut])
def list_tags(session: Session = Depends(get_db)) -> list[HealthTagOut]:
    return health_service.list_tags(session)


@router.patch("/tags/{tag_id}", response_model=HealthTagOut)
def rename_tag(
    tag_id: int, payload: HealthTagUpdate, session: Session = Depends(get_db)
) -> HealthTagOut:
    tag = session.get(HealthTag, tag_id)
    if tag is None:
        raise HTTPException(404, "No such tag")
    survivor = health_service.rename_tag(session, tag, payload.label)
    events.publish("health_note.changed", {"tag_id": survivor.id})
    # Re-read through the counting query so the caller gets a real note_count
    # rather than a zero this handler would have had to invent.
    return next(item for item in health_service.list_tags(session) if item.id == survivor.id)


@router.delete("/tags/{tag_id}", status_code=204)
def delete_tag(tag_id: int, session: Session = Depends(get_db)) -> None:
    tag = session.get(HealthTag, tag_id)
    if tag is None:
        raise HTTPException(404, "No such tag")
    session.delete(tag)
    session.commit()
    events.publish("health_note.changed", {"tag_id": tag_id})
