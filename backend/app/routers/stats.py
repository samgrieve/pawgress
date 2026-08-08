"""Leaderboards, records, streaks and milestone progress."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_db, get_settings
from ..periods import get_tz
from ..schemas import Period, StatsOut
from ..services import milestones as milestone_service
from ..services import stats as stats_service
from .pets import resolve_pet_id

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("", response_model=StatsOut)
def read_stats(
    period: Period = Query("week"),
    pet_id: int | None = None,
    session: Session = Depends(get_db),
) -> StatsOut:
    settings = get_settings(session)
    tz = get_tz(settings.timezone)
    resolved_pet_id = resolve_pet_id(session, pet_id)

    payload = stats_service.period_stats(session, resolved_pet_id, period, tz)
    payload["milestones"] = milestone_service.progress(
        session,
        resolved_pet_id,
        settings,
        payload["all_time"].walk_minutes,
    )
    return StatsOut(**payload)
