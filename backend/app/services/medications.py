"""Medications, their schedule, and the dose log.

Split into two halves for the reason a recipe is separate from a meal log:
`Medication` is the recurring rule ("Buddy takes 5mg of X twice a day"),
`MedicationDose` is what actually happened ("gave the 8am dose"). `end_date`
follows `HealthNote.resolved_at`'s trick — NULL means still ongoing, and "how
long" is a subtraction at read time rather than a stored number.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select

from ..models import Medication, MedicationDose, Person
from ..periods import ensure_aware, local_date_of, utcnow
from ..schemas import MedicationDoseOut, MedicationOut


def serialize(medication: Medication) -> MedicationOut:
    return MedicationOut(
        id=medication.id,
        pet_id=medication.pet_id,
        pet_name=medication.pet.name,
        name=medication.name,
        dosage=medication.dosage,
        instructions=medication.instructions,
        schedule_times=list(medication.schedule_times or []),
        start_date=medication.start_date,
        end_date=medication.end_date,
        prescribing_vet=medication.prescribing_vet,
        is_active=medication.is_active,
        edited_at=medication.edited_at,
    )


def serialize_dose(dose: MedicationDose) -> MedicationDoseOut:
    return MedicationDoseOut(
        id=dose.id,
        medication_id=dose.medication_id,
        medication_name=dose.medication.name,
        pet_id=dose.pet_id,
        person_id=dose.person_id,
        person_name=dose.person.name if dose.person else None,
        occurred_at=dose.occurred_at,
        status=dose.status,
        note=dose.note,
        source=dose.source,
        edited_at=dose.edited_at,
    )


def list_medications(session, pet_id: int, include_inactive: bool = False) -> list[Medication]:
    statement = select(Medication).where(Medication.pet_id == pet_id)
    if not include_inactive:
        statement = statement.where(Medication.is_active.is_(True))
    return list(session.scalars(statement.order_by(Medication.name)))


def create_medication(session, pet_id: int, **fields) -> Medication:
    if not fields.get("start_date"):
        fields["start_date"] = local_date_of(utcnow(), _household_tz(session))
    medication = Medication(pet_id=pet_id, **fields)
    session.add(medication)
    session.commit()
    session.refresh(medication)
    return medication


_DIRECT_FIELDS = (
    "name",
    "dosage",
    "instructions",
    "schedule_times",
    "prescribing_vet",
    "is_active",
)


def update_medication(session, medication: Medication, changes: dict) -> Medication:
    for field in _DIRECT_FIELDS:
        if changes.get(field) is not None:
            setattr(medication, field, changes[field])
    if "start_date" in changes and changes["start_date"] is not None:
        medication.start_date = changes["start_date"]
    # Reopening has to be an explicit flag: a PATCH cannot distinguish
    # "end_date: null" from "I didn't mention end_date".
    if changes.get("reopen"):
        medication.end_date = None
    elif changes.get("end_date") is not None:
        medication.end_date = changes["end_date"]

    medication.edited_at = utcnow()
    session.commit()
    session.refresh(medication)
    return medication


def delete_medication(session, medication: Medication) -> None:
    from . import photos as photo_service

    dose_ids = list(
        session.scalars(
            select(MedicationDose.id).where(MedicationDose.medication_id == medication.id)
        )
    )
    for dose_id in dose_ids:
        photo_service.delete_all_for(session, "medication_dose", dose_id)
    photo_service.delete_all_for(session, "medication", medication.id)
    session.delete(medication)
    session.commit()


def list_doses(
    session, medication_id: int, limit: int = 100, offset: int = 0
) -> list[MedicationDose]:
    statement = (
        select(MedicationDose)
        .where(MedicationDose.medication_id == medication_id)
        .order_by(MedicationDose.occurred_at.desc(), MedicationDose.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(statement))


def log_dose(
    session,
    medication: Medication,
    person_id: int | None = None,
    occurred_at: datetime | None = None,
    status: str = "given",
    note: str = "",
    source: str = "api",
) -> MedicationDose:
    if person_id is not None and session.get(Person, person_id) is None:
        raise HTTPException(404, f"No such person: {person_id}")

    dose = MedicationDose(
        medication_id=medication.id,
        pet_id=medication.pet_id,
        person_id=person_id,
        occurred_at=ensure_aware(occurred_at) if occurred_at else utcnow(),
        status=status,
        note=note,
        source=source,
    )
    session.add(dose)
    session.commit()
    session.refresh(dose)
    return dose


def update_dose(session, dose: MedicationDose, changes: dict) -> MedicationDose:
    if "person_id" in changes:
        person_id = changes["person_id"]
        if person_id is not None and session.get(Person, person_id) is None:
            raise HTTPException(404, "No such person")
        dose.person_id = person_id
    if changes.get("occurred_at") is not None:
        dose.occurred_at = ensure_aware(changes["occurred_at"])
    if changes.get("status") is not None:
        dose.status = changes["status"]
    if changes.get("note") is not None:
        dose.note = changes["note"]

    dose.edited_at = utcnow()
    session.commit()
    session.refresh(dose)
    return dose


def delete_dose(session, dose: MedicationDose) -> None:
    from . import photos as photo_service

    photo_service.delete_all_for(session, "medication_dose", dose.id)
    session.delete(dose)
    session.commit()


def _household_tz(session):
    from ..db import get_settings
    from ..periods import get_tz

    return get_tz(get_settings(session).timezone)
