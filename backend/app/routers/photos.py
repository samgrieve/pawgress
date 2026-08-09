"""Photo attachments for medications and doses."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Photo
from ..schemas import PhotoAttachableType, PhotoOut
from ..services import photos as photo_service
from .pets import resolve_pet_id

router = APIRouter(prefix="/api/photos", tags=["photos"])


@router.get("", response_model=list[PhotoOut])
def list_photos(
    attachable_type: PhotoAttachableType,
    attachable_id: int,
    session: Session = Depends(get_db),
) -> list[PhotoOut]:
    return [
        photo_service.serialize(photo)
        for photo in photo_service.list_for(session, attachable_type, attachable_id)
    ]


@router.post("", response_model=PhotoOut, status_code=201)
def upload_photo(
    background: BackgroundTasks,
    attachable_type: PhotoAttachableType = Form(...),
    attachable_id: int = Form(...),
    pet_id: int | None = Form(None),
    person_id: int | None = Form(None),
    source: str = Form("api"),
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
) -> PhotoOut:
    resolved_pet_id = resolve_pet_id(session, pet_id)
    photo = photo_service.save_upload(
        session,
        pet_id=resolved_pet_id,
        attachable_type=attachable_type,
        attachable_id=attachable_id,
        upload_file=file,
        person_id=person_id,
        source=source,
    )

    from ..services import immich

    background.add_task(immich.sync_photo, photo.id)
    return photo_service.serialize(photo)


@router.get("/{photo_id}/file")
def get_photo_file(photo_id: int, session: Session = Depends(get_db)) -> FileResponse:
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(404, "No such photo")
    path = photo_service.photo_path(photo)
    if not path.is_file():
        raise HTTPException(404, "Photo file is missing")
    return FileResponse(path, media_type=photo.content_type)


@router.delete("/{photo_id}", status_code=204)
def delete_photo(photo_id: int, session: Session = Depends(get_db)) -> None:
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(404, "No such photo")
    photo_service.delete_photo(session, photo)
