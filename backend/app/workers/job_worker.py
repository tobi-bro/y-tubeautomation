"""Background job processor — Phase 2 video pipeline.

Picks pending ``Job`` records and runs the full Shorts pipeline:

1. Transcribe the source video with Whisper (word-level timestamps).
2. Generate clip windows (fixed or smart mode).
3. Encode each clip to 9:16 with burned-in captions via FFmpeg.
4. Create ``Clip`` records and report progress to the ``Job`` table (0-100).

FFmpeg / Whisper run in subprocesses so the asyncio event loop never blocks.
Designed to be swapable for Celery + Redis without changing the job contract.
"""

from __future__ import annotations

import asyncio
import os
import threading
from datetime import datetime, timezone
from typing import Dict, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.clip import Clip, ClipStatus
from app.models.job import Job, JobStatus
from app.models.project import Project, ProjectStatus
from app.models.setting import UserSetting
from app.models.source_video import SourceVideo, VideoStatus
from app.models.transcript import WordTimestamp
from app.services.metadata_generator import MetadataGenerator
from app.services.transcriber import Transcriber, TranscriptionResult
from app.services.video_processor import (
    FFmpegNotFoundError,
    VideoProcessor,
)

_job_lock = asyncio.Lock()
_processing: Dict[int, bool] = {}

_processor: Optional[VideoProcessor] = None
_processor_lock = threading.Lock()
_transcriber: Optional[Transcriber] = None
_transcriber_lock = threading.Lock()


def _get_processor() -> VideoProcessor:
    global _processor
    if _processor is None:
        with _processor_lock:
            if _processor is None:
                _processor = VideoProcessor()
    return _processor


def _get_transcriber() -> Transcriber:
    global _transcriber
    if _transcriber is None:
        with _transcriber_lock:
            if _transcriber is None:
                _transcriber = Transcriber()
    return _transcriber


def enqueue_process_job(
    db: Session,
    user_id: int,
    project_id: int,
    source_video_id: int,
    clip_duration_seconds: Optional[int] = None,
    mode: Optional[str] = None,
) -> Job:
    """Create and persist a pending Job; the processor loop picks it up."""
    job = Job(
        project_id=project_id,
        user_id=user_id,
        source_video_id=source_video_id,
        status=JobStatus.pending,
        progress=0,
        total_clips=0,
        completed_clips=0,
    )
    db.add(job)
    video = db.query(SourceVideo).filter(SourceVideo.id == source_video_id).first()
    if video:
        video.status = VideoStatus.processing
    project = db.query(Project).filter(Project.id == project_id).first()
    if project:
        project.status = ProjectStatus.processing
        if mode:
            project.clip_mode = mode
    db.commit()
    db.refresh(job)
    return job


async def _run_job(job_id: int, db: Optional[Session] = None, close_db: bool = True) -> None:
    async with _job_lock:
        _processing[job_id] = True

    db = db or SessionLocal()
    processor = _get_processor()
    transcriber = _get_transcriber()

    try:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return
        job.status = JobStatus.running
        job.progress = 5
        db.commit()

        source = (
            db.query(SourceVideo)
            .filter(SourceVideo.id == job.source_video_id)
            .first()
        )
        if not source:
            job.status = JobStatus.failed
            job.error_message = "Source video not found"
            db.commit()
            return

        # ---- Resolve settings ------------------------------------------ #
        duration_row = (
            db.query(UserSetting)
            .filter(UserSetting.user_id == job.user_id)
            .filter(UserSetting.key == "default_clip_duration_seconds")
            .first()
        )
        clip_duration = (
            int(duration_row.value)
            if duration_row and duration_row.value
            else settings.default_clip_duration_seconds
        )
        tags_row = (
            db.query(UserSetting)
            .filter(UserSetting.user_id == job.user_id)
            .filter(UserSetting.key == "default_hashtags")
            .first()
        )
        hashtags_val = tags_row.value if tags_row and tags_row.value else settings.default_hashtags
        if job.project_id:
            project = db.query(Project).filter(Project.id == job.project_id).first()
            if project and project.clip_mode:
                mode = project.clip_mode
            else:
                mode = settings.clip_mode
        else:
            mode = settings.clip_mode

        source_duration = float(source.duration_seconds) if source.duration_seconds else 0.0

        # ---- 2. Transcribe --------------------------------------------- #
        job.progress = 10
        job.status = JobStatus.running
        db.commit()

        transcript: Optional[TranscriptionResult] = None
        try:
            transcript = transcriber.transcribe(source.file_path)
            source.transcript_text = transcript.text
            source.transcript_language = transcript.language
            source.transcribed_at = datetime.now(timezone.utc)
            # Persist word-level timestamps.
            db.query(WordTimestamp).filter(
                WordTimestamp.source_video_id == source.id
            ).delete()
            for order, w in enumerate(transcript.words):
                db.add(
                    WordTimestamp(
                        source_video_id=source.id,
                        word=w.word,
                        start_time=w.start,
                        end_time=w.end,
                        confidence=w.confidence,
                        order_index=order,
                    )
                )
            db.commit()
        except Exception:  # noqa: BLE001
            # Transcription is non-fatal: fall back to fixed mode without captions.
            transcript = None
            mode = "fixed"

        job.progress = 35
        db.commit()

        # ---- 3. Generate + encode clips -------------------------------- #
        clip_dir = os.path.join(settings.clips_dir, f"project_{job.project_id}")
        os.makedirs(clip_dir, exist_ok=True)

        try:
            clip_results = await processor.process_video(
                input_path=source.file_path,
                output_dir=clip_dir,
                clip_duration=clip_duration,
                mode=mode,
                transcript=transcript,
                source_duration=source_duration,
            )
        except FFmpegNotFoundError as exc:
            job.status = JobStatus.failed
            job.error_message = str(exc)
            source.status = VideoStatus.failed
            db.commit()
            return
        except Exception as exc:  # noqa: BLE001
            job.status = JobStatus.failed
            job.error_message = str(exc)
            source.status = VideoStatus.failed
            db.commit()
            return

        if not clip_results:
            job.status = JobStatus.failed
            job.error_message = "No clips were generated"
            source.status = VideoStatus.failed
            db.commit()
            return

        total = len(clip_results)
        job.total_clips = total

        # Clean previous clips for this source to prevent duplicates.
        db.query(Clip).filter(Clip.source_video_id == source.id).delete()
        db.commit()

        # Build a word list indexed by time for metadata context
        all_words = transcript.words if transcript else []

        # Encoding weight: from 40% to 90% of progress.
        encode_start = 40
        encode_end = 90
        encode_span = encode_end - encode_start

        generator = MetadataGenerator(default_hashtags=hashtags_val)

        for index, clip in enumerate(clip_results, start=1):
            # Words falling within this clip (shifted to clip-relative time).
            clip_words = [
                w for w in all_words
                if w.start >= clip.start_time - 0.05 and w.start <= clip.end_time + 0.05
            ]
            clip_text = " ".join(w.word for w in clip_words)

            metadata = generator.generate_metadata(
                source_title=source.file_path or "Video",
                clip_text=clip_text,
                part_number=clip.part_number,
                total_parts=total,
                start_time=int(clip.start_time),
                end_time=int(clip.end_time),
                duration_seconds=int(round(clip.duration)),
            )

            import json as _json

            c = Clip(
                project_id=job.project_id,
                source_video_id=source.id,
                user_id=job.user_id,
                part_number=clip.part_number,
                start_time=int(clip.start_time),
                end_time=int(clip.end_time),
                duration_seconds=int(round(clip.duration)),
                file_path=clip.file_path,
                thumbnail_path=clip.thumbnail_path,
                title=(metadata.get("titles") or [""])[0],
                description=metadata.get("description", ""),
                tags=" ".join(
                    (metadata.get("hashtags", "") or "").split()
                    + metadata.get("tags", [])
                )[:2000],
                title_options=_json.dumps(metadata.get("titles", [])),
                thumbnail_frame_seconds=metadata.get("thumbnail_frame_seconds"),
                score=clip.score,
                reason=clip.reason,
                status=ClipStatus.generated,
            )
            db.add(c)
            db.commit()
            db.refresh(c)

            job.completed_clips = index
            job.progress = int(
                encode_start + (encode_span * index / total)
            ) if total else 90
            db.commit()

        source.status = VideoStatus.completed
        job.status = JobStatus.completed
        job.progress = 100
        db.commit()

    except Exception as exc:  # noqa: BLE001
        job = db.query(Job).filter(Job.id == job_id).first()
        if job:
            job.status = JobStatus.failed
            job.error_message = str(exc)
            db.commit()
    finally:
        if close_db:
            db.close()
        async with _job_lock:
            _processing.pop(job_id, None)


async def _job_processor() -> None:
    """Long-running loop that dispatches pending jobs to workers."""
    while True:
        await asyncio.sleep(2)
        db = SessionLocal()
        try:
            pending = (
                db.query(Job)
                .filter(Job.status == JobStatus.pending)
                .order_by(Job.created_at.asc())
                .all()
            )
            for job in pending:
                if _processing.get(job.id):
                    continue
                asyncio.create_task(_run_job(job.id))
        finally:
            db.close()
