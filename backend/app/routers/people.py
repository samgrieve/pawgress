"""Family member management."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db
from ..models import Feed, Person, WalkParticipant
from ..schemas import PersonIn, PersonOut, PersonUpdate

router = APIRouter(prefix="/api/people", tags=["people"])


def list_people(session: Session, include_inactive: bool = False) -> list[Person]:
    statement = select(Person)
    if not include_inactive:
        statement = statement.where(Person.is_active.is_(True))
    return list(session.scalars(statement.order_by(Person.display_order, Person.name)))


@router.get("", response_model=list[PersonOut])
def get_people(
    include_inactive: bool = Query(False),
    session: Session = Depends(get_db),
) -> list[Person]:
    return list_people(session, include_inactive)


@router.post("", response_model=PersonOut, status_code=201)
def create_person(payload: PersonIn, session: Session = Depends(get_db)) -> Person:
    person = Person(**payload.model_dump())
    if not payload.display_order:
        highest = session.scalar(select(func.max(Person.display_order))) or 0
        person.display_order = highest + 1
    session.add(person)
    session.commit()
    session.refresh(person)
    events.publish("people.changed")
    return person


@router.patch("/{person_id}", response_model=PersonOut)
def update_person(
    person_id: int, payload: PersonUpdate, session: Session = Depends(get_db)
) -> Person:
    person = session.get(Person, person_id)
    if person is None:
        raise HTTPException(404, "No such person")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(person, field, value)
    session.commit()
    session.refresh(person)
    events.publish("people.changed")
    return person


@router.delete("/{person_id}", response_model=PersonOut)
def remove_person(person_id: int, session: Session = Depends(get_db)) -> Person:
    """Deactivate, or hard-delete only if they have no history.

    Someone who has fed the dog is never truly deleted — their name has to keep
    resolving on every past feed and walk.
    """
    person = session.get(Person, person_id)
    if person is None:
        raise HTTPException(404, "No such person")

    feed_count = session.scalar(
        select(func.count()).select_from(Feed).where(Feed.person_id == person_id)
    )
    walk_count = session.scalar(
        select(func.count())
        .select_from(WalkParticipant)
        .where(WalkParticipant.person_id == person_id)
    )
    if feed_count or walk_count:
        person.is_active = False
        session.commit()
        session.refresh(person)
        events.publish("people.changed")
        return person

    session.delete(person)
    session.commit()
    events.publish("people.changed")
    return person
