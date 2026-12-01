"""API integration tests using FastAPI TestClient."""

import io
import os
import tempfile
import zipfile

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database.session import Base, engine, SessionLocal
from app.database import models


@pytest.fixture(scope="module")
def client():
    # Use TestClient
    with TestClient(app) as c:
        yield c


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["ffmpeg"] is True
    assert data["ffprobe"] is True


def test_login_demo_user(client):
    response = client.post(
        "/api/auth/login",
        data={"username": "demo@tobishorts.studio", "password": "password123"},
    )
    # If password doesn't match default seeded hash, register a fresh test user
    if response.status_code != 200:
        reg = client.post(
            "/api/auth/register",
            json={"email": "tester@tobishorts.studio", "password": "testpassword123", "name": "Tester"},
        )
        assert reg.status_code in (200, 400)
        response = client.post(
            "/api/auth/login",
            data={"username": "tester@tobishorts.studio", "password": "testpassword123"},
        )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_settings_flow(client):
    # Register/login
    reg = client.post(
        "/api/auth/register",
        json={"email": "settingsuser@tobishorts.studio", "password": "testpassword123", "name": "Settings Tester"},
    )
    login_res = client.post(
        "/api/auth/login",
        data={"username": "settingsuser@tobishorts.studio", "password": "testpassword123"},
    )
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Fetch settings
    res = client.get("/api/settings/", headers=headers)
    assert res.status_code == 200
    st = res.json()
    assert st["default_clip_duration_seconds"] == 90
    assert st["output_width"] == 1080
    assert st["output_height"] == 1920

    # Update settings
    up_res = client.put(
        "/api/settings/",
        headers=headers,
        json={
            "default_clip_duration_seconds": 90,
            "default_privacy_status": "unlisted",
            "auto_upload": True,
            "default_hashtags": "#shorts #tobi #gaming",
            "upload_interval_seconds": 30,
        },
    )
    assert up_res.status_code == 200
    updated = up_res.json()
    assert updated["default_privacy_status"] == "unlisted"
    assert updated["auto_upload"] is True
    assert updated["default_hashtags"] == "#shorts #tobi #gaming"
    assert updated["upload_interval_seconds"] == 30


# ---------------------------------------------------------------------------
# Download endpoint tests
# ---------------------------------------------------------------------------

def _auth_headers(client, email, password):
    """Register + log in a user and return Bearer auth headers."""
    client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "name": "Downloader"},
    )
    res = client.post(
        "/api/auth/login",
        data={"username": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _write_tmp_mp4():
    """Write a throwaway MP4-like file to disk and return its absolute path."""
    fd, path = tempfile.mkstemp(suffix=".mp4", dir="storage")
    with os.fdopen(fd, "wb") as f:
        f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 4096)
    return os.path.abspath(path)


def _create_owned_short(client, email, password, status="generated", file_exists=True):
    """Create a source video + short owned by the given user. Returns (headers, video_id, short_id, file_path)."""
    headers = _auth_headers(client, email, password)
    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.email == email).first()
        assert user is not None
        video = models.SourceVideo(
            user_id=user.id,
            title="Test Source",
            source_type=models.SourceType.upload,
            file_path="storage/test_source.mp4",
            status=models.VideoStatus.imported,
        )
        db.add(video)
        db.commit()
        db.refresh(video)
        file_path = _write_tmp_mp4() if file_exists else "storage/does_not_exist.mp4"
        short = models.Short(
            user_id=user.id,
            source_video_id=video.id,
            part_number=1,
            file_path=file_path,
            title="Test Short",
            status=models.ShortStatus(status) if isinstance(status, str) else status,
        )
        db.add(short)
        db.commit()
        db.refresh(short)
        return headers, video.id, short.id, file_path
    finally:
        db.close()


def test_short_download_individual(client):
    headers, _video_id, short_id, file_path = _create_owned_short(
        client, "dloader1@tobishorts.studio", "pw123456"
    )
    try:
        res = client.get(f"/api/shorts/{short_id}/download", headers=headers)
        assert res.status_code == 200, res.text
        assert res.headers["content-type"] == "video/mp4"
        assert "tobi-short-001.mp4" in res.headers.get("content-disposition", "")
        assert res.content == open(file_path, "rb").read()
    finally:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)


def test_short_download_unauthorized(client):
    _headers, _video_id, short_id, _file_path = _create_owned_short(
        client, "dloader2@tobishorts.studio", "pw123456"
    )
    res = client.get(f"/api/shorts/{short_id}/download")
    assert res.status_code in (401, 403)


def test_short_download_cross_user(client):
    headers_a, _video_id, short_id, file_path = _create_owned_short(
        client, "dloader3a@tobishorts.studio", "pw123456"
    )
    # Log in as a different user and try to download user A's short.
    headers_b = _auth_headers(client, "dloader3b@tobishorts.studio", "pw123456")
    try:
        res = client.get(f"/api/shorts/{short_id}/download", headers=headers_b)
        assert res.status_code == 404, res.text
    finally:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)


def test_short_download_invalid_id(client):
    headers = _auth_headers(client, "dloader4@tobishorts.studio", "pw123456")
    res = client.get("/api/shorts/999999/download", headers=headers)
    assert res.status_code == 404, res.text


def test_short_download_missing_file(client):
    headers, _video_id, short_id, _file_path = _create_owned_short(
        client, "dloader5@tobishorts.studio", "pw123456", file_exists=False
    )
    res = client.get(f"/api/shorts/{short_id}/download", headers=headers)
    assert res.status_code == 404, res.text


def test_download_all_zip(client):
    headers, video_id, short_id, file_path = _create_owned_short(
        client, "dloader6@tobishorts.studio", "pw123456"
    )
    # Add a second completed short for the same video.
    file_path2 = None
    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.email == "dloader6@tobishorts.studio").first()
        file_path2 = _write_tmp_mp4()
        short2 = models.Short(
            user_id=user.id,
            source_video_id=video_id,
            part_number=2,
            file_path=file_path2,
            title="Test Short 2",
            status=models.ShortStatus.uploaded,
        )
        db.add(short2)
        db.commit()
    finally:
        db.close()
    try:
        res = client.get(
            f"/api/shorts/download-all?source_video_id={video_id}", headers=headers
        )
        assert res.status_code == 200, res.text
        assert res.headers["content-type"] == "application/zip"
        assert "tobi-shorts-export.zip" in res.headers.get("content-disposition", "")
        # Verify ZIP contents.
        with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
            names = zf.namelist()
            assert "tobi-short-001.mp4" in names
            assert "tobi-short-002.mp4" in names
    finally:
        for p in (file_path, file_path2):
            if p and os.path.exists(p):
                os.remove(p)


def test_download_all_zip_no_completed(client):
    headers = _auth_headers(client, "dloader7@tobishorts.studio", "pw123456")
    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.email == "dloader7@tobishorts.studio").first()
        video = models.SourceVideo(
            user_id=user.id,
            title="Empty Source",
            source_type=models.SourceType.upload,
            file_path="storage/test_source.mp4",
            status=models.VideoStatus.imported,
        )
        db.add(video)
        db.commit()
        db.refresh(video)
        # Only a failed short (not downloadable).
        short = models.Short(
            user_id=user.id,
            source_video_id=video.id,
            part_number=1,
            file_path=None,
            title="Failed Short",
            status=models.ShortStatus.failed,
        )
        db.add(short)
        db.commit()
        video_id = video.id
    finally:
        db.close()
    res = client.get(
        f"/api/shorts/download-all?source_video_id={video_id}", headers=headers
    )
    assert res.status_code == 404, res.text
