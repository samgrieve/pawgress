"""Household settings and the first-run setup wizard."""

from __future__ import annotations

import contextlib

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db, get_settings
from ..models import HouseholdSettings, Person, Pet
from ..schemas import (
    SECRET_MASK,
    SettingsOut,
    SettingsUpdate,
    SetupIn,
    mask_secrets,
    unmask_secrets,
)

router = APIRouter(prefix="/api", tags=["settings"])

#: Changing any of these means the scheduler's cron triggers are stale.
_SCHEDULE_FIELDS = {
    "timezone",
    "evening_reminder_enabled",
    "evening_reminder_time",
    "weekly_summary_enabled",
    "weekly_summary_weekday",
    "weekly_summary_time",
}


def refresh_schedule() -> None:
    """Rebuild scheduled jobs after a settings change.

    Imported lazily so the settings API has no hard dependency on the
    scheduler being running (it isn't, under pytest).
    """
    with contextlib.suppress(ImportError, RuntimeError):
        from ..jobs.scheduler import reschedule

        reschedule()


def to_settings_out(settings: HouseholdSettings) -> SettingsOut:
    payload = SettingsOut.model_validate(settings)
    payload.notify_config = mask_secrets(settings.notify_config or {})
    if payload.immich_api_key:
        payload.immich_api_key = SECRET_MASK
    payload.password_set = bool(settings.app_password_hash)
    return payload


@router.get("/settings", response_model=SettingsOut)
def read_settings(session: Session = Depends(get_db)) -> SettingsOut:
    return to_settings_out(get_settings(session))


@router.patch("/settings", response_model=SettingsOut)
def update_settings(payload: SettingsUpdate, session: Session = Depends(get_db)) -> SettingsOut:
    settings = get_settings(session)
    changes = payload.model_dump(exclude_unset=True)

    if "notify_config" in changes and changes["notify_config"] is not None:
        changes["notify_config"] = unmask_secrets(
            changes["notify_config"], settings.notify_config or {}
        )
    if changes.get("immich_api_key") == SECRET_MASK:
        changes.pop("immich_api_key")
    # Changing the album name means the cached ID no longer matches it, so the
    # next sync must resolve (and possibly create) a different album.
    new_album_name = changes.get("immich_album_name")
    if new_album_name is not None and new_album_name != settings.immich_album_name:
        settings.immich_album_id = ""

    for field, value in changes.items():
        setattr(settings, field, value)
    session.commit()
    session.refresh(settings)

    if _SCHEDULE_FIELDS & set(changes):
        refresh_schedule()
    events.publish("settings.changed")
    return to_settings_out(settings)


@router.post("/setup", response_model=SettingsOut)
def run_setup(payload: SetupIn, session: Session = Depends(get_db)) -> SettingsOut:
    """First-run wizard.

    Refuses to run twice: a stray POST must not be able to duplicate the
    family or wipe the household name.
    """
    settings = get_settings(session)
    if settings.setup_complete:
        raise HTTPException(409, "Setup has already been completed")

    settings.household_name = payload.household_name
    settings.timezone = payload.timezone

    existing_pets = session.scalar(select(func.count()).select_from(Pet)) or 0
    existing_people = session.scalar(select(func.count()).select_from(Person)) or 0
    if existing_pets or existing_people:
        raise HTTPException(409, "This instance already has pets or people configured")

    for index, pet in enumerate(payload.pets):
        session.add(Pet(**{**pet.model_dump(), "display_order": index}))
    for index, person in enumerate(payload.people):
        session.add(Person(**{**person.model_dump(), "display_order": index}))

    settings.setup_complete = True
    session.commit()

    if payload.seed_milestones:
        from ..services.milestones import seed_default_milestones

        seed_default_milestones(session)

    session.refresh(settings)
    refresh_schedule()
    events.publish("settings.changed")
    return to_settings_out(settings)
