"""Weigh-ins and the trend over them.

Weights are stored in kilograms and only kilograms. Pounds is a display
setting, converted at the edge, for the same reason `Feed.meal` is frozen on
the row: a settings change must never be able to rewrite history.

The series is returned as raw points rather than bucketed into days or weeks.
A dog gets weighed monthly, or weekly at a push — the readings *are* the
series, and averaging four of them into a bucket would only lose detail.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Person, Weight
from ..periods import ensure_aware, utcnow
from ..schemas import WeightOut, WeightPointOut, WeightSeriesOut

#: The comparison that catches a slow drift rather than scale noise.
DRIFT_WINDOW = timedelta(days=30)


def serialize(weight: Weight) -> WeightOut:
    return WeightOut(
        id=weight.id,
        pet_id=weight.pet_id,
        pet_name=weight.pet.name,
        person_id=weight.person_id,
        person_name=weight.person.name if weight.person else None,
        occurred_at=weight.occurred_at,
        value_kg=weight.value_kg,
        note=weight.note,
        source=weight.source,
        edited_at=weight.edited_at,
    )


def log_weight(
    session: Session,
    pet_id: int,
    value_kg: float,
    person_id: int | None = None,
    occurred_at: datetime | None = None,
    note: str = "",
    source: str = "api",
) -> Weight:
    if person_id is not None and session.get(Person, person_id) is None:
        raise HTTPException(404, f"No such person: {person_id}")

    weight = Weight(
        pet_id=pet_id,
        person_id=person_id,
        occurred_at=ensure_aware(occurred_at) if occurred_at else utcnow(),
        value_kg=value_kg,
        note=note,
        source=source,
    )
    session.add(weight)
    session.commit()
    session.refresh(weight)
    return weight


def update_weight(session: Session, weight: Weight, changes: dict) -> Weight:
    if "person_id" in changes:
        person_id = changes["person_id"]
        if person_id is not None and session.get(Person, person_id) is None:
            raise HTTPException(404, "No such person")
        weight.person_id = person_id
    if changes.get("occurred_at") is not None:
        weight.occurred_at = ensure_aware(changes["occurred_at"])
    if changes.get("value_kg") is not None:
        weight.value_kg = changes["value_kg"]
    if changes.get("note") is not None:
        weight.note = changes["note"]

    weight.edited_at = utcnow()
    session.commit()
    session.refresh(weight)
    return weight


def latest(session: Session, pet_id: int) -> WeightPointOut | None:
    """Most recent reading; ties break on `id` so the last one written wins."""
    weight = session.scalars(
        select(Weight)
        .where(Weight.pet_id == pet_id)
        .order_by(Weight.occurred_at.desc(), Weight.id.desc())
        .limit(1)
    ).first()
    if weight is None:
        return None
    return WeightPointOut(occurred_at=weight.occurred_at, value_kg=weight.value_kg)


def series(
    session: Session, pet_id: int, unit: str = "kg", days: int | None = 365
) -> WeightSeriesOut:
    """Every reading in the window, oldest first, plus the two comparisons.

    `days=None` returns everything. The comparisons are computed over the
    returned window, so a chart and its caption can never disagree.
    """
    statement = (
        select(Weight).where(Weight.pet_id == pet_id).order_by(Weight.occurred_at, Weight.id)
    )
    if days is not None:
        statement = statement.where(Weight.occurred_at >= utcnow() - timedelta(days=days))

    points = [
        WeightPointOut(occurred_at=weight.occurred_at, value_kg=weight.value_kg)
        for weight in session.scalars(statement)
    ]
    if not points:
        return WeightSeriesOut(points=[], unit=unit)

    newest = points[-1]
    change_kg = None
    if len(points) > 1:
        change_kg = round(newest.value_kg - points[-2].value_kg, 2)

    # The newest reading at least 30 days older than the latest one. Walking
    # backwards stops at the first match, which is the closest such reading.
    change_kg_30d = None
    cutoff = newest.occurred_at - DRIFT_WINDOW
    for point in reversed(points[:-1]):
        if point.occurred_at <= cutoff:
            change_kg_30d = round(newest.value_kg - point.value_kg, 2)
            break

    return WeightSeriesOut(
        points=points,
        latest=newest,
        change_kg=change_kg,
        change_kg_30d=change_kg_30d,
        unit=unit,
    )
