"""Walk check-in confirmation.

Kept in its own ungated router because this link is tapped straight from a push
notification, quite possibly on a phone that has never logged in and is stood
in a field. Requiring a password here would mean the walk gets auto-closed
while someone squints at a login form.

The token is a 24-byte random string tied to one check-in, so the link grants
nothing beyond confirming that one walk is still going.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db, get_settings
from ..schemas import WalkOut
from ..services import walks as walk_service

router = APIRouter(prefix="/api/walks", tags=["walks"])


class ConfirmIn(BaseModel):
    person_id: int | None = None


@router.post("/confirm/{token}", response_model=WalkOut)
def confirm_walk(
    token: str, payload: ConfirmIn | None = None, session: Session = Depends(get_db)
) -> WalkOut:
    """Record "yes, still walking" and push the auto-close deadline out."""
    settings = get_settings(session)
    walk = walk_service.confirm_checkin(
        session, settings, token, payload.person_id if payload else None
    )
    events.publish("walk.confirmed", {"walk_id": walk.id})
    return walk_service.serialize(walk)
