"""Phase 2: Job worker orchestration tests (mocked transcriber/processor)."""

from __future__ import annotations

import os
import tempfile

import pytest
from app.models.clip import Clip, ClipStatus
from app.models.job import Job, JobStatus
from app.models.project import Project, ProjectStatus, SourceType
from app.models.source_video import SourceVideo, VideoStatus
from app.models.transcript import WordTimestamp
from app.services.transcriber import TranscriptionResult, WordTiming
from app.services.video_processor import ClipResult
from app.workers import job_worker


class FakeTranscriber:
    def transcribe(self, video_path):
        return TranscriptionResult(
            text="Hello world test",
            language="en",
            words=[
                WordTiming(word="Hello", start=0.0, end=0.4),
                WordTiming(word="world", start=0.4, end=0.8),
                WordTiming(word="test", start=0.8, end=1.2),
            ],
        )


class FakeProcessor:
    async def process_video(self, input_path, output_dir, clip_duration, mode, transcript, source_duration):
        os.makedirs(output_dir, exist_ok=True)
        clips = []
        for i in range(2):
            start = i * 2.0
            end = min(start + 2.0, 4.0)
            fd, cpath = tempfile.mkstemp(suffix=".mp4", dir=output_dir)
            os.close(fd)
            with open(cpath, "wb") as f:
                f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 64)
            fd2, tpath = tempfile.mkstemp(suffix=".jpg", dir=output_dir)
            os.close(fd2)
            with open(tpath, "wb") as f:
                f.write(b"\xff\xd8\xff")
            clips.append(
                ClipResult(
                    part_number=i + 1,
                    start_time=start,
                    end_time=end,
                    duration=end - start,
                    file_path=cpath,
                    thumbnail_path=tpath,
                    score=80,
                    reason="smart",
                    word_timestamps=[
                        WordTiming(word="w", start=max(0.0, 0.0 - start), end=0.2)
                    ],
                )
            )
        return clips


@pytest.mark.asyncio
async def test_run_job_pipeline(client, db_session, monkeypatch):
    # Auth
    client.post(
        "/api/auth/register",
        json={"email": "worker@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "worker@tobi.studio", "password": "pw123456"},
    )
    assert login.status_code == 200

    # Project + source video owned by user id 1
    proj = Project(
        user_id=1,
        name="Worker Proj",
        source_type=SourceType.upload,
        status=ProjectStatus.imported,
        clip_mode="smart",
    )
    db_session.add(proj)
    db_session.commit()
    db_session.refresh(proj)

    fd, fpath = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    with open(fpath, "wb") as f:
        f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 64)

    sv = SourceVideo(
        project_id=proj.id,
        file_path=fpath,
        duration_seconds=4,
        status=VideoStatus.imported,
    )
    db_session.add(sv)
    db_session.commit()
    db_session.refresh(sv)

    job = job_worker.enqueue_process_job(
        db_session, user_id=1, project_id=proj.id, source_video_id=sv.id,
        clip_duration_seconds=2, mode="smart",
    )

    # Mock transcriber + processor
    monkeypatch.setattr(job_worker, "_get_transcriber", lambda: FakeTranscriber())
    monkeypatch.setattr(job_worker, "_get_processor", lambda: FakeProcessor())

    await job_worker._run_job(job.id, db=db_session, close_db=False)

    # Refresh from DB
    db_session.expire_all()
    job = db_session.query(Job).filter(Job.id == job.id).first()
    assert job.status == JobStatus.completed
    assert job.progress == 100
    assert job.total_clips == 2
    assert job.completed_clips == 2

    # Clips created
    clips = db_session.query(Clip).filter(Clip.source_video_id == sv.id).all()
    assert len(clips) == 2
    assert clips[0].status == ClipStatus.generated
    assert clips[0].score == 80
    assert clips[0].reason == "smart"

    # Source video marked completed + transcript stored
    db_session.expire_all()
    sv = db_session.query(SourceVideo).filter(SourceVideo.id == sv.id).first()
    assert sv.status == VideoStatus.completed
    assert sv.transcript_text == "Hello world test"
    assert sv.transcript_language == "en"

    # Word timestamps stored
    words = db_session.query(WordTimestamp).filter(
        WordTimestamp.source_video_id == sv.id
    ).all()
    assert len(words) == 3
    assert words[0].word == "Hello"

    # Cleanup temp files
    for p in (fpath,):
        if os.path.exists(p):
            os.remove(p)
