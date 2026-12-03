"""Project endpoint tests (import + process)."""

from __future__ import annotations

import os
import tempfile

from app.api.endpoints import projects as projects_module
from app.models.project import Project, ProjectStatus, SourceType
from app.models.source_video import SourceVideo, VideoStatus
from app.services.downloader import DownloadResult


def _make_fake_mp4(path: str) -> None:
    with open(path, "wb") as f:
        f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 1024)


def _auth_headers(client, email: str, password: str) -> dict:
    client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "name": "Tester"},
    )
    res = client.post(
        "/api/auth/login",
        data={"username": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _fake_download_result(url: str, output_dir: str) -> DownloadResult:
    os.makedirs(output_dir, exist_ok=True)
    fd, path = tempfile.mkstemp(suffix=".mp4", dir=output_dir)
    with os.fdopen(fd, "wb") as f:
        f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 4096)
    return DownloadResult(file_path=path, title="Fake YouTube Video", duration_seconds=120)


def test_create_project_youtube(client, monkeypatch):
    headers = _auth_headers(client, "ytuser@tobi.studio", "pw123456")
    monkeypatch.setattr(projects_module, "is_youtube_url", lambda url: True)
    monkeypatch.setattr(projects_module, "download_youtube_video", _fake_download_result)

    res = client.post(
        "/api/projects",
        data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "auto_generate": "false"},
        headers=headers,
    )
    assert res.status_code == 202, res.text
    data = res.json()
    assert data["name"] == "Fake YouTube Video"
    assert data["source_type"] == "youtube"
    assert data["status"] == "imported"
    assert data["id"] == 1


def test_create_project_youtube_invalid_url(client):
    headers = _auth_headers(client, "ytbad@tobi.studio", "pw123456")
    res = client.post(
        "/api/projects",
        data={"url": "https://example.com/not-youtube", "auto_generate": "false"},
        headers=headers,
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "validation_error"


def test_create_project_neither_url_nor_file(client):
    headers = _auth_headers(client, "ytnone@tobi.studio", "pw123456")
    res = client.post("/api/projects", data={"auto_generate": "false"}, headers=headers)
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "validation_error"


def test_create_project_upload(client):
    headers = _auth_headers(client, "ytup@tobi.studio", "pw123456")
    fd, path = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    _make_fake_mp4(path)
    try:
        with open(path, "rb") as f:
            res = client.post(
                "/api/projects",
                data={"auto_generate": "false"},
                files={"file": ("test.mp4", f, "video/mp4")},
                headers=headers,
            )
        assert res.status_code == 202, res.text
        data = res.json()
        assert data["name"] == "test"
        assert data["source_type"] == "upload"
        assert data["status"] == "imported"
    finally:
        if os.path.exists(path):
            os.remove(path)


def test_create_project_upload_unsupported_type(client):
    headers = _auth_headers(client, "ytbadtype@tobi.studio", "pw123456")
    res = client.post(
        "/api/projects",
        data={"auto_generate": "false"},
        files={"file": ("document.txt", b"hello", "text/plain")},
        headers=headers,
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "validation_error"


def test_list_projects(client, db_session):

    # Insert directly via the test session (overridden get_db)
    db_session.add(
        Project(
            user_id=1,
            name="Proj One",
            source_type=SourceType.upload,
            status=ProjectStatus.imported,
        )
    )
    db_session.add(
        Project(
            user_id=1,
            name="Proj Two",
            source_type=SourceType.youtube,
            source_url="https://youtu.be/abc",
            status=ProjectStatus.completed,
        )
    )
    db_session.commit()

    # Need auth headers
    client.post(
        "/api/auth/register",
        json={"email": "listuser@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "listuser@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Note: inserted projects have user_id=1 but registered user may not be id 1.
    # Re-insert with the actual user id.
    res = client.post(
        "/api/auth/register",
        json={"email": "listuser2@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "listuser2@tobi.studio", "password": "pw123456"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Insert owned projects
    db_session.add(
        Project(
            user_id=2,
            name="Owned Proj",
            source_type=SourceType.upload,
            status=ProjectStatus.imported,
        )
    )
    db_session.commit()

    res = client.get("/api/projects", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert any(p["name"] == "Owned Proj" for p in data)


def test_get_project(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "getuser@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "getuser@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    proj = Project(
        user_id=1,
        name="Get Me",
        source_type=SourceType.upload,
        status=ProjectStatus.imported,
    )
    db_session.add(proj)
    db_session.commit()
    db_session.refresh(proj)

    res = client.get(f"/api/projects/{proj.id}", headers=headers)
    assert res.status_code == 200
    assert res.json()["name"] == "Get Me"

    # Not found
    res2 = client.get("/api/projects/999999", headers=headers)
    assert res2.status_code == 404


def test_process_project_queues_job(client, db_session, monkeypatch):
    # Monkeypatch the video processor to avoid real FFmpeg
    import app.workers.job_worker as worker_module

    async def fake_process_video(self, input_path, output_dir, clip_duration=None):
        from app.services.video_processor import ClipResult

        os.makedirs(output_dir, exist_ok=True)
        fd, cpath = tempfile.mkstemp(suffix=".mp4", dir=output_dir)
        os.close(fd)
        with open(cpath, "wb") as f:
            f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 256)
        fd2, tpath = tempfile.mkstemp(suffix=".jpg", dir=output_dir)
        os.close(fd2)
        with open(tpath, "wb") as f:
            f.write(b"\xff\xd8\xff\xe0fakejpeg")
        return [
            ClipResult(part_number=1, start_time=0, end_time=30, duration=30.0, file_path=cpath, thumbnail_path=tpath),
            ClipResult(part_number=2, start_time=30, end_time=60, duration=30.0, file_path=cpath, thumbnail_path=tpath),
        ]

    monkeypatch.setattr(
        worker_module.VideoProcessor, "process_video", fake_process_video
    )

    client.post(
        "/api/auth/register",
        json={"email": "procuser@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "procuser@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Create project + source video directly
    proj = Project(
        user_id=1,
        name="To Process",
        source_type=SourceType.upload,
        status=ProjectStatus.imported,
    )
    db_session.add(proj)
    db_session.commit()
    db_session.refresh(proj)

    fd, fpath = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    _make_fake_mp4(fpath)
    sv = SourceVideo(
        project_id=proj.id,
        file_path=fpath,
        duration_seconds=60,
        file_size_bytes=1024,
        status=VideoStatus.imported,
    )
    db_session.add(sv)
    db_session.commit()

    try:
        res = client.post(f"/api/projects/{proj.id}/process", headers=headers)
        assert res.status_code == 202, res.text
        data = res.json()
        assert data["job_id"] is not None
        assert data["project_id"] == proj.id
    finally:
        if os.path.exists(fpath):
            os.remove(fpath)
