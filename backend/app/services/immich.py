"""Best-effort mirror of uploaded photos into a shared Immich album.

Structured like `ha_bridge.py`: never raises, never blocks the request that
triggered it. Local disk is already the photo's source of truth (see
`services/photos.py`), so a slow or unreachable Immich instance only ever
costs a log line — the photo stays fully usable in Pawgress either way.
"""

from __future__ import annotations

import logging

import httpx

from ..db import get_settings, session_scope
from ..models import HouseholdSettings, Photo
from ..periods import utcnow
from . import photos as photo_service

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 30.0


def sync_photo(photo_id: int) -> None:
    """Upload one photo to Immich and add it to the configured album.

    Runs as a `BackgroundTasks` job after the upload response has already
    gone out. Any failure is logged and recorded on the `Photo` row; it is
    never raised.
    """
    with session_scope() as session:
        photo = session.get(Photo, photo_id)
        if photo is None:
            return

        settings = get_settings(session)
        base_url = (settings.immich_base_url or "").strip().rstrip("/")
        api_key = (settings.immich_api_key or "").strip()
        if not base_url or not api_key:
            return

        try:
            asset_id = _upload_asset(base_url, api_key, photo)
            album_id = _resolve_album(session, settings, base_url, api_key)
            _add_to_album(base_url, api_key, album_id, asset_id)
        except Exception as exc:  # noqa: BLE001 - a sync failure must not break the upload
            logger.warning("immich sync failed for photo %s: %s", photo_id, exc)
            photo.immich_sync_error = str(exc)[:2000]
            session.commit()
            return

        photo.immich_asset_id = asset_id
        photo.immich_synced_at = utcnow()
        photo.immich_sync_error = ""
        session.commit()


def _headers(api_key: str) -> dict[str, str]:
    return {"x-api-key": api_key, "Accept": "application/json"}


def _upload_asset(base_url: str, api_key: str, photo: Photo) -> str:
    path = photo_service.photo_path(photo)
    with path.open("rb") as handle:
        response = httpx.post(
            f"{base_url}/api/assets",
            headers=_headers(api_key),
            data={
                "deviceAssetId": f"pawgress-{photo.id}",
                "deviceId": "pawgress",
                "fileCreatedAt": photo.created_at.isoformat(),
                "fileModifiedAt": photo.created_at.isoformat(),
            },
            files={"assetData": (photo.filename, handle, photo.content_type)},
            timeout=TIMEOUT_SECONDS,
        )
    response.raise_for_status()
    body = response.json()
    return body["id"]


def _resolve_album(
    session, settings: HouseholdSettings, base_url: str, api_key: str
) -> str:
    """Find or create the configured album, caching the ID once resolved."""
    if settings.immich_album_id:
        return settings.immich_album_id

    album_name = settings.immich_album_name or "Pawgress"
    response = httpx.get(
        f"{base_url}/api/albums", headers=_headers(api_key), timeout=TIMEOUT_SECONDS
    )
    response.raise_for_status()
    for album in response.json():
        if album.get("albumName") == album_name:
            settings.immich_album_id = album["id"]
            session.commit()
            return album["id"]

    response = httpx.post(
        f"{base_url}/api/albums",
        headers=_headers(api_key),
        json={"albumName": album_name},
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    album_id = response.json()["id"]
    settings.immich_album_id = album_id
    session.commit()
    return album_id


def _add_to_album(base_url: str, api_key: str, album_id: str, asset_id: str) -> None:
    response = httpx.put(
        f"{base_url}/api/albums/{album_id}/assets",
        headers=_headers(api_key),
        json={"ids": [asset_id]},
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
