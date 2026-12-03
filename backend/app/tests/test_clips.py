"""Clip endpoint tests (get, patch, delete)."""

from __future__ import annotations

import os
import tempfile

from app.models.clip import Clip, ClipStatus
from app.models.project import Project, ProjectStatus, SourceType
from app.models.source_video import SourceVideo, VideoStatus


def _make_file(path: str) -> None:
    with open(path, "wb") as f:
        f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 256)


def _setup_owned_clip(db_session, user_id: int = 1):
    proj = Project(
        user_id=user_id,
        name="Clip Proj",
        source_type=SourceType.upload,
        status=ProjectStatus.imported,
    )
    db_session.add(proj)
    db_session.commit()
    db_session.refresh(proj)

    sv = SourceVideo(
        project_id=proj.id,
        file_path="storage/source.mp4",
        duration_seconds=60,
        status=VideoStatus.imported,
    )
    db_session.add(sv)
    db_session.commit()
    db_session.refresh(sv)

    fd, cpath = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    _make_file(cpath)
    fd2, tpath = tempfile.mkstemp(suffix=".jpg")
    os.close(fd2)
    with open(tpath, "wb") as f:
        f.write(b"\xff\xd8\xff")

    clip = Clip(
        project_id=proj.id,
        source_video_id=sv.id,
        user_id=user_id,
        part_number=1,
        start_time=0,
        end_time=30,
        duration_seconds=30,
        file_path=cpath,
        thumbnail_path=tpath,
        title="Old Title",
        description="Old desc",
        tags="#shorts",
        status=ClipStatus.generated,
    )
    db_session.add(clip)
    db_session.commit()
    db_session.refresh(clip)
    return clip, cpath, tpath


def test_get_clip(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "clipget@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "clipget@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, cpath, _ = _setup_owned_clip(db_session)
    try:
        res = client.get(f"/api/clips/{clip.id}", headers=headers)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["id"] == clip.id
        assert data["title"] == "Old Title"
        assert data["part_number"] == 1
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)


def test_get_clip_not_found(client):
    client.post(
        "/api/auth/register",
        json={"email": "clipnf@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "clipnf@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    res = client.get("/api/clips/999999", headers=headers)
    assert res.status_code == 404


def test_patch_clip(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "clipedit@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "clipedit@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, cpath, tpath = _setup_owned_clip(db_session)
    try:
        res = client.patch(
            f"/api/clips/{clip.id}",
            headers=headers,
            json={"title": "New Title", "description": "New desc", "tags": "#viral #shorts"},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["title"] == "New Title"
        assert data["description"] == "New desc"
        assert data["tags"] == "#viral #shorts"
    finally:
        for p in (cpath, tpath):
            if p and os.path.exists(p):
                os.remove(p)


def test_delete_clip(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "clipdel@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "clipdel@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, cpath, tpath = _setup_owned_clip(db_session)
    try:
        res = client.delete(f"/api/clips/{clip.id}", headers=headers)
        assert res.status_code == 204, res.text

        # Gone
        res2 = client.get(f"/api/clips/{clip.id}", headers=headers)
        assert res2.status_code == 404

        # Files removed from disk
        assert not os.path.exists(cpath)
        assert not os.path.exists(tpath)
    finally:
        for p in (cpath, tpath):
            if p and os.path.exists(p):
                os.remove(p)


def test_delete_clip_not_found(client):
    client.post(
        "/api/auth/register",
        json={"email": "clipdel2@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "clipdel2@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    res = client.delete("/api/clips/999999", headers=headers)
    assert res.status_code == 404
