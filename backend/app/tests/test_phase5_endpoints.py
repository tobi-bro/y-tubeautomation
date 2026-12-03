"""Phase 5: Backend helper endpoint tests (clips list, ZIP export, jobs list, caption settings)."""

from __future__ import annotations

import io
import os
import tempfile
import zipfile

from app.models.clip import Clip, ClipStatus
from app.models.job import Job, JobStatus
from app.models.project import Project, ProjectStatus, SourceType
from app.models.source_video import SourceVideo, VideoStatus


def _auth_headers(client, email: str, password: str) -> dict:
    client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "name": "Phase5"},
    )
    res = client.post(
        "/api/auth/login",
        data={"username": email, "password": password},
    )
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_list_clips_zip_and_project_clips(client, db_session):
    headers = _auth_headers(client, "p5clips@tobi.studio", "pw123456")

    proj = Project(
        user_id=1,
        name="P5 Project",
        source_type=SourceType.upload,
        status=ProjectStatus.completed,
    )
    db_session.add(proj)
    db_session.commit()
    db_session.refresh(proj)

    sv = SourceVideo(
        project_id=proj.id,
        file_path="storage/p5.mp4",
        duration_seconds=60,
        status=VideoStatus.completed,
    )
    db_session.add(sv)
    db_session.commit()
    db_session.refresh(sv)

    fd, cpath = tempfile.mkstemp(suffix=".mp4")
    os.write(fd, b"\x00\x00\x00\x20ftypmp42" + b"\x01" * 128)
    os.close(fd)

    clip = Clip(
        project_id=proj.id,
        source_video_id=sv.id,
        user_id=1,
        part_number=1,
        start_time=0,
        end_time=30,
        duration_seconds=30,
        file_path=cpath,
        title="Clip One",
        status=ClipStatus.generated,
    )
    db_session.add(clip)
    job = Job(
        project_id=proj.id,
        user_id=1,
        source_video_id=sv.id,
        status=JobStatus.completed,
        progress=100,
        total_clips=1,
        completed_clips=1,
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(clip)

    try:
        # List all clips + project clips
        res = client.get("/api/clips", headers=headers)
        assert res.status_code == 200
        assert len(res.json()) == 1

        res_proj = client.get(f"/api/projects/{proj.id}/clips", headers=headers)
        assert res_proj.status_code == 200
        assert res_proj.json()[0]["title"] == "Clip One"

        # List jobs
        res_jobs = client.get("/api/jobs", headers=headers)
        assert res_jobs.status_code == 200
        assert len(res_jobs.json()) == 1
        assert res_jobs.json()[0]["progress"] == 100

        # Trim update updates duration_seconds
        res_trim = client.patch(
            f"/api/clips/{clip.id}",
            headers=headers,
            json={"start_time": 5, "end_time": 25},
        )
        assert res_trim.status_code == 200
        assert res_trim.json()["duration_seconds"] == 20

        # Download ZIP
        res_zip = client.post(
            "/api/clips/download-zip",
            headers=headers,
            json={"clip_ids": [clip.id]},
        )
        assert res_zip.status_code == 200
        assert res_zip.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(res_zip.content), "r") as zf:
            assert len(zf.namelist()) == 1

        # Caption style settings
        res_set = client.put(
            "/api/settings",
            headers=headers,
            json={
                "caption_font": "Impact",
                "caption_font_size": 56,
                "caption_color": "yellow",
                "caption_position": "bottom",
                "clip_mode": "smart",
            },
        )
        assert res_set.status_code == 200
        sdata = res_set.json()
        assert sdata["caption_font"] == "Impact"
        assert sdata["caption_font_size"] == 56
        assert sdata["caption_color"] == "yellow"
        assert sdata["caption_position"] == "bottom"
        assert sdata["clip_mode"] == "smart"

        # Delete project cleans up clip file
        res_del = client.delete(f"/api/projects/{proj.id}", headers=headers)
        assert res_del.status_code == 204
        assert not os.path.exists(cpath)
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)
