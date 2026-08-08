"""Milestone management.

Editable so a household somewhere other than the Isle of Wight can replace the
shipped landmarks with their own.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Milestone, Person
from ..schemas import MilestoneIn, MilestoneOut, MilestoneUpdate
from ..services import milestones as milestone_service
from .pets import resolve_pet_id

router = APIRouter(prefix="/api/milestones", tags=["milestones"])


@router.get("", response_model=list[MilestoneOut])
def list_milestones(
    pet_id: int | None = None, session: Session = Depends(get_db)
) -> list[MilestoneOut]:
    resolved_pet_id = resolve_pet_id(session, pet_id)
    achievements = milestone_service.achievements_by_milestone(session, resolved_pet_id)
    milestones = session.scalars(
        select(Milestone).order_by(Milestone.distance_km, Milestone.sort_order)
    )

    payload: list[MilestoneOut] = []
    for milestone in milestones:
        achievement = achievements.get(milestone.id)
        person_name = None
        if achievement and achievement.triggered_by_person_id:
            person = session.get(Person, achievement.triggered_by_person_id)
            person_name = person.name if person else None
        payload.append(milestone_service.to_milestone_out(milestone, achievement, person_name))
    return payload


@router.post("", response_model=MilestoneOut, status_code=201)
def create_milestone(payload: MilestoneIn, session: Session = Depends(get_db)) -> MilestoneOut:
    if session.scalars(select(Milestone).where(Milestone.key == payload.key)).first():
        raise HTTPException(409, "A milestone with that key already exists")
    milestone = Milestone(**payload.model_dump())
    session.add(milestone)
    session.commit()
    session.refresh(milestone)
    return milestone_service.to_milestone_out(milestone, None)


@router.patch("/{milestone_id}", response_model=MilestoneOut)
def update_milestone(
    milestone_id: int, payload: MilestoneUpdate, session: Session = Depends(get_db)
) -> MilestoneOut:
    milestone = session.get(Milestone, milestone_id)
    if milestone is None:
        raise HTTPException(404, "No such milestone")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(milestone, field, value)
    session.commit()
    session.refresh(milestone)
    return milestone_service.to_milestone_out(milestone, None)


@router.delete("/{milestone_id}", status_code=204)
def delete_milestone(milestone_id: int, session: Session = Depends(get_db)) -> None:
    milestone = session.get(Milestone, milestone_id)
    if milestone is None:
        raise HTTPException(404, "No such milestone")
    session.delete(milestone)
    session.commit()


@router.post("/seed", response_model=list[MilestoneOut])
def seed_milestones(session: Session = Depends(get_db)) -> list[MilestoneOut]:
    """Load the shipped milestone set. No-op if any already exist."""
    milestone_service.seed_default_milestones(session)
    return list_milestones(session=session)
