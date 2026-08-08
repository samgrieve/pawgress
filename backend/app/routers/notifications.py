"""Notification testing and delivery history.

A "send test" button is the difference between a notification channel that is
configured and one that is *known* to work, and the log turns "did the reminder
fire?" from a guess into a lookup.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db, get_settings
from ..services.notify.base import Notification, dispatch, recent_notifications

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


class NotificationLogOut(BaseModel):
    id: int
    kind: str
    title: str
    body: str
    channel: str
    success: bool
    error: str
    sent_at: object

    model_config = {"from_attributes": True}


class TestResult(BaseModel):
    success: bool
    channel: str
    error: str = ""


@router.get("", response_model=list[NotificationLogOut])
def list_notifications(limit: int = 50, session: Session = Depends(get_db)):
    return recent_notifications(session, limit)


@router.post("/test", response_model=TestResult)
def send_test(session: Session = Depends(get_db)) -> TestResult:
    settings = get_settings(session)
    base = (settings.public_base_url or "").rstrip("/")
    success = dispatch(
        Notification(
            kind="test",
            title="🐾 Pawgress test",
            body=(f"If you can read this, {settings.household_name}'s notifications are working."),
            url=base or None,
        )
    )

    error = ""
    if not success:
        latest = recent_notifications(session, limit=1)
        error = latest[0].error if latest else "Unknown error"
    return TestResult(success=success, channel=settings.notify_channel, error=error)
