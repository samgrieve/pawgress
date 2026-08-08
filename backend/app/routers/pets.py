"""Pet management.

Most households have one pet. When exactly one active pet exists the frontend
hides every pet picker and the API defaults to it, so the kiosk stays one tap.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db
from ..models import Feed, Pet, Walk
from ..schemas import PetIn, PetOut, PetUpdate

router = APIRouter(prefix="/api/pets", tags=["pets"])


def list_pets(session: Session, include_inactive: bool = False) -> list[Pet]:
    statement = select(Pet)
    if not include_inactive:
        statement = statement.where(Pet.is_active.is_(True))
    return list(session.scalars(statement.order_by(Pet.display_order, Pet.name)))


def default_pet_id(session: Session) -> int:
    """The pet an un-scoped request applies to."""
    pets = list_pets(session)
    if not pets:
        raise HTTPException(400, "No pet has been set up yet")
    return pets[0].id


def resolve_pet_id(session: Session, pet_id: int | None) -> int:
    if pet_id is None:
        return default_pet_id(session)
    pet = session.get(Pet, pet_id)
    if pet is None:
        raise HTTPException(404, "No such pet")
    return pet.id


@router.get("", response_model=list[PetOut])
def get_pets(
    include_inactive: bool = Query(False), session: Session = Depends(get_db)
) -> list[Pet]:
    return list_pets(session, include_inactive)


@router.post("", response_model=PetOut, status_code=201)
def create_pet(payload: PetIn, session: Session = Depends(get_db)) -> Pet:
    pet = Pet(**payload.model_dump())
    if not payload.display_order:
        highest = session.scalar(select(func.max(Pet.display_order))) or 0
        pet.display_order = highest + 1
    session.add(pet)
    session.commit()
    session.refresh(pet)
    events.publish("pets.changed")
    return pet


@router.patch("/{pet_id}", response_model=PetOut)
def update_pet(pet_id: int, payload: PetUpdate, session: Session = Depends(get_db)) -> Pet:
    pet = session.get(Pet, pet_id)
    if pet is None:
        raise HTTPException(404, "No such pet")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(pet, field, value)
    session.commit()
    session.refresh(pet)
    events.publish("pets.changed")
    return pet


@router.delete("/{pet_id}", response_model=PetOut)
def remove_pet(pet_id: int, session: Session = Depends(get_db)) -> Pet:
    pet = session.get(Pet, pet_id)
    if pet is None:
        raise HTTPException(404, "No such pet")

    has_history = session.scalar(
        select(func.count()).select_from(Feed).where(Feed.pet_id == pet_id)
    ) or session.scalar(select(func.count()).select_from(Walk).where(Walk.pet_id == pet_id))
    if has_history:
        pet.is_active = False
        session.commit()
        session.refresh(pet)
        events.publish("pets.changed")
        return pet

    session.delete(pet)
    session.commit()
    events.publish("pets.changed")
    return pet
