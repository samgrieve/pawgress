"""Weigh-ins and the trend series behind the chart."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db, get_settings
from ..models import Weight
from ..schemas import WeightIn, WeightOut, WeightSeriesOut, WeightUpdate
from ..services import weights as weight_service
from ..services.announce import announce
from .pets import resolve_pet_id

router = APIRouter(prefix="/api/weights", tags=["weights"])


@router.get("", response_model=list[WeightOut])
def list_weights(
    pet_id: int | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_db),
) -> list[WeightOut]:
    statement = select(Weight).order_by(Weight.occurred_at.desc()).limit(limit).offset(offset)
    if pet_id is not None:
        statement = statement.where(Weight.pet_id == pet_id)
    return [weight_service.serialize(weight) for weight in session.scalars(statement)]


@router.get("/series", response_model=WeightSeriesOut)
def weight_series(
    pet_id: int | None = None,
    days: int = Query(365, ge=7, le=3650),
    session: Session = Depends(get_db),
) -> WeightSeriesOut:
    settings = get_settings(session)
    return weight_service.series(
        session, resolve_pet_id(session, pet_id), unit=settings.weight_unit, days=days
    )


@router.post("", response_model=WeightOut, status_code=201)
def create_weight(
    payload: WeightIn,
    background: BackgroundTasks,
    session: Session = Depends(get_db),
) -> WeightOut:
    pet_id = resolve_pet_id(session, payload.pet_id)
    weight = weight_service.log_weight(
        session,
        pet_id=pet_id,
        value_kg=payload.value_kg,
        person_id=payload.person_id,
        occurred_at=payload.occurred_at,
        note=payload.note,
        source=payload.source,
    )
    result = weight_service.serialize(weight)
    events.publish("weight.logged", {"weight_id": weight.id})
    background.add_task(
        announce,
        [],
        "weight.logged",
        {
            "pet": weight.pet.name,
            "value_kg": weight.value_kg,
            "at": weight.occurred_at.isoformat(),
        },
    )
    return result


@router.patch("/{weight_id}", response_model=WeightOut)
def update_weight(
    weight_id: int, payload: WeightUpdate, session: Session = Depends(get_db)
) -> WeightOut:
    weight = session.get(Weight, weight_id)
    if weight is None:
        raise HTTPException(404, "No such weight")
    updated = weight_service.update_weight(session, weight, payload.model_dump(exclude_unset=True))
    events.publish("weight.changed", {"weight_id": weight_id})
    return weight_service.serialize(updated)


@router.delete("/{weight_id}", status_code=204)
def delete_weight(weight_id: int, session: Session = Depends(get_db)) -> None:
    weight = session.get(Weight, weight_id)
    if weight is None:
        raise HTTPException(404, "No such weight")
    session.delete(weight)
    session.commit()
    events.publish("weight.changed", {"weight_id": weight_id})
