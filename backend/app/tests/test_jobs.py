"""Job endpoint tests (get progress/status)."""

from __future__ import annotations

from app.models.job import Job, JobStatus
from app.models.project import Project, ProjectStatus, SourceType
from app.models.source_video import SourceVideo, VideoStatus


def test_get_job(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "jobuser@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "jobuser@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    proj = Project(
        user_id=1,
        name="Job Proj",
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

    job = Job(
        project_id=proj.id,
        user_id=1,
        source_video_id=sv.id,
        status=JobStatus.running,
        progress=42,
        total_clips=3,
        completed_clips=1,
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    res = client.get(f"/api/jobs/{job.id}", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["id"] == job.id
    assert data["status"] == "running"
    assert data["progress"] == 42
    assert data["total_clips"] == 3
    assert data["completed_clips"] == 1


def test_get_job_not_found(client):
    client.post(
        "/api/auth/register",
        json={"email": "jobnf@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "jobnf@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    res = client.get("/api/jobs/999999", headers=headers)
    assert res.status_code == 404
