"""Photo attachments: local storage, plus best-effort Immich sync.

Local disk is the source of truth — same reliability story as the SQLite
volume. Immich (see `services/immich.py`) is a mirror, pushed to in the
background after the local write succeeds, so an unreachable Immich instance
never blocks an upload.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy import select

from ..config import get_config
from ..models import Photo
from ..schemas import PhotoOut

ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
MAX_SIZE_BYTES = 20 * 1024 * 1024

_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}


def photo_path(photo: Photo) -> Path:
    return get_config().uploads_dir / str(photo.pet_id) / photo.filename


def serialize(photo: Photo) -> PhotoOut:
    return PhotoOut(
        id=photo.id,
        pet_id=photo.pet_id,
        attachable_type=photo.attachable_type,
        attachable_id=photo.attachable_id,
        url=f"/api/photos/{photo.id}/file",
        content_type=photo.content_type,
        size_bytes=photo.size_bytes,
        person_id=photo.person_id,
        person_name=photo.person.name if photo.person else None,
        immich_synced=photo.immich_synced_at is not None,
        source=photo.source,
        created_at=photo.created_at,
    )


def list_for(session, attachable_type: str, attachable_id: int) -> list[Photo]:
    statement = (
        select(Photo)
        .where(Photo.attachable_type == attachable_type)
        .where(Photo.attachable_id == attachable_id)
        .order_by(Photo.created_at)
    )
    return list(session.scalars(statement))


def save_upload(
    session,
    *,
    pet_id: int,
    attachable_type: str,
    attachable_id: int,
    upload_file: UploadFile,
    person_id: int | None = None,
    source: str = "api",
) -> Photo:
    content_type = upload_file.content_type or ""
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(422, f"Unsupported image type: {content_type or 'unknown'}")

    data = upload_file.file.read()
    if not data:
        raise HTTPException(422, "Empty upload")
    if len(data) > MAX_SIZE_BYTES:
        raise HTTPException(422, "Image is too large (20MB max)")

    filename = f"{uuid.uuid4().hex}{_EXTENSIONS[content_type]}"
    directory = get_config().uploads_dir / str(pet_id)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / filename).write_bytes(data)

    photo = Photo(
        pet_id=pet_id,
        attachable_type=attachable_type,
        attachable_id=attachable_id,
        filename=filename,
        content_type=content_type,
        size_bytes=len(data),
        person_id=person_id,
        source=source,
    )
    session.add(photo)
    session.commit()
    session.refresh(photo)
    return photo


def delete_photo(session, photo: Photo) -> None:
    photo_path(photo).unlink(missing_ok=True)
    session.delete(photo)
    session.commit()


def delete_all_for(session, attachable_type: str, attachable_id: int) -> None:
    """Delete every photo (local file + row) attached to a thing being removed.

    Called by `services.medications` when a `Medication`/`MedicationDose` is
    deleted, since `Photo` has no foreign key to cascade on. Never touches the
    Immich asset — Immich is the household's own photo library, not storage
    owned by Pawgress, so a deleted dose does not delete a family photo.
    """
    for photo in list_for(session, attachable_type, attachable_id):
        photo_path(photo).unlink(missing_ok=True)
        session.delete(photo)
    session.commit()
