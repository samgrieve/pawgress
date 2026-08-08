"""Feed logging and history."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import events
from ..db import get_db, get_settings
from ..models import Feed
from ..schemas import FeedIn, FeedOut, FeedUpdate
from ..services import feeds as feed_service
from ..services.announce import announce
from .pets import resolve_pet_id

router = APIRouter(prefix="/api/feeds", tags=["feeds"])


@router.get("", response_model=list[FeedOut])
def list_feeds(
    pet_id: int | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_db),
) -> list[FeedOut]:
    statement = select(Feed).order_by(Feed.occurred_at.desc()).limit(limit).offset(offset)
    if pet_id is not None:
        statement = statement.where(Feed.pet_id == pet_id)
    return [feed_service.serialize(feed) for feed in session.scalars(statement)]


@router.post("", response_model=FeedOut, status_code=201)
def create_feed(
    payload: FeedIn,
    background: BackgroundTasks,
    session: Session = Depends(get_db),
) -> FeedOut:
    settings = get_settings(session)
    pet_id = resolve_pet_id(session, payload.pet_id)
    feed = feed_service.log_feed(
        session,
        settings,
        pet_id=pet_id,
        person_id=payload.person_id,
        occurred_at=payload.occurred_at,
        note=payload.note,
        source=payload.source,
        confirm=payload.confirm,
    )
    result = feed_service.serialize(feed)
    events.publish("feed.logged", {"feed_id": feed.id})
    # Feeds are quiet by design — no family-wide push, just an automation hook.
    background.add_task(
        announce,
        [],
        "feed.logged",
        {
            "pet": feed.pet.name,
            "person": feed.person.name,
            "meal": feed.meal,
            "at": feed.occurred_at.isoformat(),
        },
    )
    return result


@router.patch("/{feed_id}", response_model=FeedOut)
def update_feed(feed_id: int, payload: FeedUpdate, session: Session = Depends(get_db)) -> FeedOut:
    feed = session.get(Feed, feed_id)
    if feed is None:
        raise HTTPException(404, "No such feed")
    settings = get_settings(session)
    updated = feed_service.update_feed(
        session, settings, feed, payload.model_dump(exclude_unset=True)
    )
    events.publish("feed.changed", {"feed_id": feed_id})
    return feed_service.serialize(updated)


@router.delete("/{feed_id}", status_code=204)
def delete_feed(feed_id: int, session: Session = Depends(get_db)) -> None:
    feed = session.get(Feed, feed_id)
    if feed is None:
        raise HTTPException(404, "No such feed")
    session.delete(feed)
    session.commit()
    events.publish("feed.changed", {"feed_id": feed_id})
