"""Medications: the schedule and the dose log."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db
from ..models import Medication, MedicationDose
from ..schemas import (
    MedicationDoseIn,
    MedicationDoseOut,
    MedicationDoseUpdate,
    MedicationIn,
    MedicationOut,
    MedicationUpdate,
)
from ..services import medications as medication_service
from ..services.announce import announce
from .pets import resolve_pet_id

router = APIRouter(prefix="/api/medications", tags=["medications"])


def _get_medication(session: Session, medication_id: int) -> Medication:
    medication = session.get(Medication, medication_id)
    if medication is None:
        raise HTTPException(404, "No such medication")
    return medication


@router.get("", response_model=list[MedicationOut])
def list_medications(
    pet_id: int | None = None,
    include_inactive: bool = Query(False),
    session: Session = Depends(get_db),
) -> list[MedicationOut]:
    resolved = resolve_pet_id(session, pet_id)
    return [
        medication_service.serialize(medication)
        for medication in medication_service.list_medications(
            session, resolved, include_inactive=include_inactive
        )
    ]


@router.post("", response_model=MedicationOut, status_code=201)
def create_medication(payload: MedicationIn, session: Session = Depends(get_db)) -> MedicationOut:
    pet_id = resolve_pet_id(session, payload.pet_id)
    fields = payload.model_dump(exclude={"pet_id"})
    medication = medication_service.create_medication(session, pet_id, **fields)
    events.publish("medication.changed", {"medication_id": medication.id})
    return medication_service.serialize(medication)


@router.patch("/{medication_id}", response_model=MedicationOut)
def update_medication(
    medication_id: int, payload: MedicationUpdate, session: Session = Depends(get_db)
) -> MedicationOut:
    medication = _get_medication(session, medication_id)
    updated = medication_service.update_medication(
        session, medication, payload.model_dump(exclude_unset=True)
    )
    events.publish("medication.changed", {"medication_id": medication_id})
    return medication_service.serialize(updated)


@router.delete("/{medication_id}", status_code=204)
def delete_medication(medication_id: int, session: Session = Depends(get_db)) -> None:
    medication = _get_medication(session, medication_id)
    medication_service.delete_medication(session, medication)
    events.publish("medication.changed", {"medication_id": medication_id})


@router.get("/{medication_id}/doses", response_model=list[MedicationDoseOut])
def list_doses(
    medication_id: int,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_db),
) -> list[MedicationDoseOut]:
    _get_medication(session, medication_id)
    doses = medication_service.list_doses(session, medication_id, limit=limit, offset=offset)
    return [medication_service.serialize_dose(dose) for dose in doses]


@router.post("/{medication_id}/doses", response_model=MedicationDoseOut, status_code=201)
def create_dose(
    medication_id: int,
    payload: MedicationDoseIn,
    background: BackgroundTasks,
    session: Session = Depends(get_db),
) -> MedicationDoseOut:
    medication = _get_medication(session, medication_id)
    dose = medication_service.log_dose(
        session,
        medication,
        person_id=payload.person_id,
        occurred_at=payload.occurred_at,
        status=payload.status,
        note=payload.note,
        source=payload.source,
    )
    result = medication_service.serialize_dose(dose)
    events.publish("medication.dose_logged", {"dose_id": dose.id})
    background.add_task(
        announce,
        [],
        "medication.dose_logged",
        {
            "pet": medication.pet.name,
            "medication": medication.name,
            "status": dose.status,
            "at": dose.occurred_at.isoformat(),
        },
    )
    return result


@router.patch("/doses/{dose_id}", response_model=MedicationDoseOut)
def update_dose(
    dose_id: int, payload: MedicationDoseUpdate, session: Session = Depends(get_db)
) -> MedicationDoseOut:
    dose = session.get(MedicationDose, dose_id)
    if dose is None:
        raise HTTPException(404, "No such dose")
    updated = medication_service.update_dose(session, dose, payload.model_dump(exclude_unset=True))
    events.publish("medication.dose_logged", {"dose_id": dose_id})
    return medication_service.serialize_dose(updated)


@router.delete("/doses/{dose_id}", status_code=204)
def delete_dose(dose_id: int, session: Session = Depends(get_db)) -> None:
    dose = session.get(MedicationDose, dose_id)
    if dose is None:
        raise HTTPException(404, "No such dose")
    medication_service.delete_dose(session, dose)
    events.publish("medication.dose_logged", {"dose_id": dose_id})
