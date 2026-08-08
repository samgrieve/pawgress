"""Health notes, incidents, and the tags that link them.

The feature exists to answer one question — *how long has it been like this?*
— which shapes two decisions here:

* A note is open until it is resolved. `resolved_at` is the only stored part;
  "nine days" is a subtraction done at read time.
* Tags are grown from use rather than configured up front. Typing a word
  creates it, the last note dropping it removes it, and the count of notes
  carrying it is a `GROUP BY`. Only the spelling is stored, because that is
  the one thing no query could recover.

Slugging is what stops the vocabulary rotting: "Left Ear", "left ear" and
"left-ear" are one tag, so the autocomplete on the note form keeps working
instead of accumulating three ways to say the same thing.
"""

from __future__ import annotations

import re
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..models import HealthNote, HealthNoteTag, HealthTag, Person
from ..periods import ensure_aware, utcnow
from ..schemas import HealthNoteOut, HealthTagOut

#: Offered as one-tap chips on the note form. Seeded by the migration that
#: introduced the table, and by `db.create_all`, so every way of building the
#: schema starts with the same vocabulary.
SUGGESTED_TAGS = (
    "itchy",
    "limping",
    "vomiting",
    "diarrhoea",
    "off-food",
    "scratching",
    "anxious",
    "reactive",
    "coughing",
    "lethargic",
)

_SLUG_STRIP = re.compile(r"[^a-z0-9-]")
_SLUG_DASHES = re.compile(r"-{2,}")


def ensure_suggested_tags(session: Session) -> None:
    """Insert any missing starter tag. Idempotent.

    The migration seeds these for real installs. This exists because tests
    build the schema with `create_all()` rather than by migrating, and a test
    database that quietly lacks the starter vocabulary would let a bug through
    that production never sees.
    """
    existing = set(session.scalars(select(HealthTag.slug)))
    missing = [slug for slug in SUGGESTED_TAGS if slug not in existing]
    if not missing:
        return
    session.add_all(HealthTag(slug=slug, label=slug, is_suggested=True) for slug in missing)
    session.commit()


def slugify(raw: str) -> str:
    """Canonical form of a tag: lowercase, hyphenated, nothing exotic."""
    slug = _SLUG_STRIP.sub("", "-".join(raw.strip().lower().split()))
    return _SLUG_DASHES.sub("-", slug).strip("-")[:48]


def serialize(note: HealthNote) -> HealthNoteOut:
    return HealthNoteOut(
        id=note.id,
        pet_id=note.pet_id,
        pet_name=note.pet.name,
        person_id=note.person_id,
        person_name=note.person.name if note.person else None,
        occurred_at=note.occurred_at,
        kind=note.kind,
        body=note.body,
        tags=sorted(tag.label for tag in note.tags),
        resolved_at=note.resolved_at,
        source=note.source,
        edited_at=note.edited_at,
    )


# --------------------------------------------------------------------------
# Tags
# --------------------------------------------------------------------------


def resolve_tags(session: Session, labels: list[str]) -> list[HealthTag]:
    """Get-or-create tags for `labels`, deduplicated by slug.

    The first spelling seen wins for display; later ones resolve to the same
    row rather than creating a near-duplicate.
    """
    resolved: dict[str, HealthTag] = {}
    for raw in labels:
        slug = slugify(raw)
        if not slug or slug in resolved:
            continue
        tag = session.scalars(select(HealthTag).where(HealthTag.slug == slug)).first()
        if tag is None:
            tag = HealthTag(slug=slug, label=raw.strip()[:48] or slug)
            session.add(tag)
            session.flush()
        resolved[slug] = tag
    return list(resolved.values())


def prune_orphan_tags(session: Session) -> None:
    """Drop tags no note uses any more.

    Suggested tags survive at zero: they are the starter chips on the form, and
    a form that empties itself the first time you delete a note would be a
    strange thing to ship.
    """
    used = select(HealthNoteTag.tag_id).distinct().scalar_subquery()
    session.execute(
        delete(HealthTag).where(HealthTag.is_suggested.is_(False)).where(HealthTag.id.not_in(used))
    )
    session.commit()


def list_tags(session: Session) -> list[HealthTagOut]:
    """Every tag with its note count, counted at read time."""
    rows = session.execute(
        select(HealthTag, func.count(HealthNoteTag.note_id))
        .outerjoin(HealthNoteTag, HealthNoteTag.tag_id == HealthTag.id)
        .group_by(HealthTag.id)
        .order_by(func.count(HealthNoteTag.note_id).desc(), HealthTag.slug)
    ).all()
    return [
        HealthTagOut(
            id=tag.id,
            slug=tag.slug,
            label=tag.label,
            is_suggested=tag.is_suggested,
            note_count=count,
        )
        for tag, count in rows
    ]


def rename_tag(session: Session, tag: HealthTag, new_label: str) -> HealthTag:
    """Rename a tag, merging into the target if that slug already exists.

    Merging is the point: "limp" and "limping" both get typed eventually, and
    without a way to fold one into the other the tag list slowly stops being
    useful.
    """
    slug = slugify(new_label)
    if not slug:
        raise HTTPException(422, "A tag needs at least one letter or number")

    existing = session.scalars(
        select(HealthTag).where(HealthTag.slug == slug).where(HealthTag.id != tag.id)
    ).first()

    if existing is None:
        tag.slug = slug
        tag.label = new_label.strip()[:48]
        session.commit()
        session.refresh(tag)
        return tag

    already = set(
        session.scalars(select(HealthNoteTag.note_id).where(HealthNoteTag.tag_id == existing.id))
    )
    for note_id in session.scalars(
        select(HealthNoteTag.note_id).where(HealthNoteTag.tag_id == tag.id)
    ).all():
        if note_id not in already:
            session.add(HealthNoteTag(note_id=note_id, tag_id=existing.id))
    session.execute(delete(HealthNoteTag).where(HealthNoteTag.tag_id == tag.id))
    # A merged-away suggested tag would come back as a chip with no notes, so
    # the survivor inherits the flag and the loser goes.
    existing.is_suggested = existing.is_suggested or tag.is_suggested
    session.delete(tag)
    session.commit()
    session.refresh(existing)
    return existing


# --------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------


def list_notes(
    session: Session,
    pet_id: int,
    kind: str | None = None,
    tag: str | None = None,
    open_only: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> list[HealthNote]:
    statement = (
        select(HealthNote)
        .where(HealthNote.pet_id == pet_id)
        .order_by(HealthNote.occurred_at.desc(), HealthNote.id.desc())
        .limit(limit)
        .offset(offset)
    )
    if kind is not None:
        statement = statement.where(HealthNote.kind == kind)
    if open_only:
        statement = statement.where(HealthNote.resolved_at.is_(None))
    if tag is not None:
        statement = (
            statement.join(HealthNoteTag, HealthNoteTag.note_id == HealthNote.id)
            .join(HealthTag, HealthTag.id == HealthNoteTag.tag_id)
            .where(HealthTag.slug == slugify(tag))
        )
    return list(session.scalars(statement).unique())


def count_open(session: Session, pet_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(HealthNote)
            .where(HealthNote.pet_id == pet_id)
            .where(HealthNote.resolved_at.is_(None))
        )
        or 0
    )


def log_note(
    session: Session,
    pet_id: int,
    kind: str,
    body: str,
    person_id: int | None = None,
    occurred_at: datetime | None = None,
    tags: list[str] | None = None,
    resolved_at: datetime | None = None,
    source: str = "api",
) -> HealthNote:
    if person_id is not None and session.get(Person, person_id) is None:
        raise HTTPException(404, f"No such person: {person_id}")

    note = HealthNote(
        pet_id=pet_id,
        person_id=person_id,
        occurred_at=ensure_aware(occurred_at) if occurred_at else utcnow(),
        kind=kind,
        body=body,
        resolved_at=ensure_aware(resolved_at) if resolved_at else None,
        source=source,
    )
    note.tags = resolve_tags(session, tags or [])
    session.add(note)
    session.commit()
    session.refresh(note)
    return note


def update_note(session: Session, note: HealthNote, changes: dict) -> HealthNote:
    if "person_id" in changes:
        person_id = changes["person_id"]
        if person_id is not None and session.get(Person, person_id) is None:
            raise HTTPException(404, "No such person")
        note.person_id = person_id
    if changes.get("occurred_at") is not None:
        note.occurred_at = ensure_aware(changes["occurred_at"])
    if changes.get("kind") is not None:
        note.kind = changes["kind"]
    if changes.get("body") is not None:
        note.body = changes["body"]
    if changes.get("tags") is not None:
        note.tags = resolve_tags(session, changes["tags"])
    # Reopening has to be an explicit flag: a PATCH cannot distinguish
    # "resolved_at: null" from "I didn't mention resolved_at".
    if changes.get("reopen"):
        note.resolved_at = None
    elif changes.get("resolved_at") is not None:
        note.resolved_at = ensure_aware(changes["resolved_at"])

    note.edited_at = utcnow()
    session.commit()
    if changes.get("tags") is not None:
        prune_orphan_tags(session)
    session.refresh(note)
    return note


def delete_note(session: Session, note: HealthNote) -> None:
    session.delete(note)
    session.commit()
    prune_orphan_tags(session)
