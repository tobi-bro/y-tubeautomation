"""Phase 3: Clip metadata regenerate + edit API tests."""

from __future__ import annotations

import os
import tempfile

from app.models.clip import Clip, ClipStatus
from app.models.project import Project, ProjectStatus, SourceType
from app.models.source_video import SourceVideo, VideoStatus


def _make_file(path: str) -> None:
    with open(path, "wb") as f:
        f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 256)


def _setup_clip_with_metadata(db_session, user_id: int = 1):
    proj = Project(
        user_id=user_id,
        name="Meta Proj",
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

    import json

    clip = Clip(
        project_id=proj.id,
        source_video_id=sv.id,
        user_id=user_id,
        part_number=1,
        start_time=0,
        end_time=30,
        duration_seconds=30,
        file_path=cpath,
        title="Original Title",
        description="Original desc",
        tags="#shorts",
        title_options=json.dumps(["Opt A", "Opt B", "Opt C"]),
        thumbnail_frame_seconds=5,
        status=ClipStatus.generated,
    )
    db_session.add(clip)
    db_session.commit()
    db_session.refresh(clip)
    return clip, cpath, proj.id, sv.id


def test_get_clip_includes_metadata_fields(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "meta1@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "meta1@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, cpath, _proj_id, _sv_id = _setup_clip_with_metadata(db_session)
    try:
        res = client.get(f"/api/clips/{clip.id}", headers=headers)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["title_options"] == ["Opt A", "Opt B", "Opt C"]
        assert data["thumbnail_frame_seconds"] == 5
        assert data["title"] == "Original Title"
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)


def test_patch_clip_updates_thumbnail_frame(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "meta2@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "meta2@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, cpath, _proj_id, _sv_id = _setup_clip_with_metadata(db_session)
    try:
        res = client.patch(
            f"/api/clips/{clip.id}",
            headers=headers,
            json={"thumbnail_frame_seconds": 12, "title": "Edited Title"},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["thumbnail_frame_seconds"] == 12
        assert data["title"] == "Edited Title"
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)


def test_regenerate_clip_metadata(client, db_session, monkeypatch):
    client.post(
        "/api/auth/register",
        json={"email": "meta3@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "meta3@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, cpath, _proj_id, sv_id = _setup_clip_with_metadata(db_session)

    # Monkeypatch the generator used by the endpoint to avoid real LLM calls
    import app.api.endpoints.clips as clips_module

    class FakeGenerator:
        def generate_metadata(self, source_title, clip_text, part_number, total_parts, start_time, end_time, duration_seconds):
            return {
                "titles": ["New Title 1", "New Title 2", "New Title 3"],
                "description": "New generated description #shorts",
                "hashtags": "#shorts #new",
                "tags": ["tag1", "tag2"],
                "thumbnail_frame_seconds": 7,
            }

    monkeypatch.setattr(clips_module, "MetadataGenerator", lambda *a, **k: FakeGenerator())

    try:
        res = client.post(
            f"/api/clips/{clip.id}/regenerate",
            headers=headers,
            json={"fields": ["titles", "description", "tags", "thumbnail_frame"]},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["title_options"] == ["New Title 1", "New Title 2", "New Title 3"]
        assert data["title"] == "New Title 1"
        assert "#shorts" in data["tags"]
        assert data["thumbnail_frame_seconds"] == 7
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)


def test_regenerate_invalid_field(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "meta4@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "meta4@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, cpath, _proj_id, _sv_id = _setup_clip_with_metadata(db_session)
    try:
        res = client.post(
            f"/api/clips/{clip.id}/regenerate",
            headers=headers,
            json={"fields": ["nonexistent_field"]},
        )
        assert res.status_code == 400, res.text
        assert res.json()["error"]["code"] == "validation_error"
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)
