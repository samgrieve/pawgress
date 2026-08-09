"""Photo uploads, local storage, and best-effort Immich sync."""

from __future__ import annotations

import io
from unittest.mock import Mock, patch

from app.db import get_settings


def _create_medication(client) -> int:
    return client.post("/api/medications", json={"name": "Apoquel"}).json()["id"]


def _upload(client, attachable_id: int, attachable_type: str = "medication", filename="pill.jpg"):
    return client.post(
        "/api/photos",
        data={"attachable_type": attachable_type, "attachable_id": str(attachable_id)},
        files={"file": (filename, io.BytesIO(b"fake-jpeg-bytes"), "image/jpeg")},
    )


def test_uploading_a_photo_and_serving_it_back(client, household):
    medication_id = _create_medication(client)

    response = _upload(client, medication_id)
    assert response.status_code == 201
    photo = response.json()
    assert photo["attachable_type"] == "medication"
    assert photo["attachable_id"] == medication_id
    assert photo["content_type"] == "image/jpeg"
    assert photo["immich_synced"] is False

    file_response = client.get(photo["url"])
    assert file_response.status_code == 200
    assert file_response.content == b"fake-jpeg-bytes"


def test_listing_photos_for_an_attachable(client, household):
    medication_id = _create_medication(client)
    _upload(client, medication_id)
    _upload(client, medication_id, filename="second.jpg")

    photos = client.get(
        f"/api/photos?attachable_type=medication&attachable_id={medication_id}"
    ).json()
    assert len(photos) == 2


def test_rejects_an_unsupported_content_type(client, household):
    medication_id = _create_medication(client)
    response = client.post(
        "/api/photos",
        data={"attachable_type": "medication", "attachable_id": str(medication_id)},
        files={"file": ("doc.pdf", io.BytesIO(b"not an image"), "application/pdf")},
    )
    assert response.status_code == 422


def test_deleting_a_photo_removes_the_file(client, household):
    medication_id = _create_medication(client)
    photo = _upload(client, medication_id).json()

    assert client.delete(f"/api/photos/{photo['id']}").status_code == 204
    assert client.get(photo["url"]).status_code == 404


def test_deleting_a_medication_deletes_its_photos(client, household):
    medication_id = _create_medication(client)
    photo = _upload(client, medication_id).json()

    assert client.delete(f"/api/medications/{medication_id}").status_code == 204
    assert client.get(photo["url"]).status_code == 404


def test_upload_never_calls_immich_when_unconfigured(client, household):
    medication_id = _create_medication(client)
    with patch("httpx.post") as mock_post:
        response = _upload(client, medication_id)
    assert response.status_code == 201
    mock_post.assert_not_called()


def test_sync_marks_the_photo_synced_on_success(client, session, household):
    client.patch(
        "/api/settings",
        json={"immich_base_url": "http://immich.local", "immich_api_key": "secret-token"},
    )
    medication_id = _create_medication(client)

    upload_response = Mock(status_code=200)
    upload_response.json.return_value = {"id": "asset-123"}
    upload_response.raise_for_status = Mock()
    albums_response = Mock(status_code=200)
    albums_response.json.return_value = []
    albums_response.raise_for_status = Mock()
    create_album_response = Mock(status_code=200)
    create_album_response.json.return_value = {"id": "album-456"}
    create_album_response.raise_for_status = Mock()
    add_response = Mock(status_code=200)
    add_response.raise_for_status = Mock()

    with (
        patch("httpx.post", side_effect=[upload_response, create_album_response]),
        patch("httpx.get", return_value=albums_response),
        patch("httpx.put", return_value=add_response),
    ):
        photo = _upload(client, medication_id).json()

    session.expire_all()
    synced = client.get(
        f"/api/photos?attachable_type=medication&attachable_id={medication_id}"
    ).json()[0]
    assert synced["id"] == photo["id"]
    assert synced["immich_synced"] is True

    settings = get_settings(session)
    assert settings.immich_album_id == "album-456"


def test_sync_failure_is_recorded_but_never_breaks_the_upload(client, session, household):
    client.patch(
        "/api/settings",
        json={"immich_base_url": "http://immich.local", "immich_api_key": "secret-token"},
    )
    medication_id = _create_medication(client)

    with patch("httpx.post", side_effect=ConnectionError("unreachable")):
        response = _upload(client, medication_id)

    assert response.status_code == 201
    photo = response.json()
    assert photo["immich_synced"] is False
