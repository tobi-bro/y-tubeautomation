"""TOBI SHORTS STUDIO — FastAPI application entry point."""

from __future__ import annotations

import asyncio
import os
import shutil
from contextlib import asynccontextmanager
from typing import Dict, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from datetime import datetime, timezone

from app.core.config import settings
from app.core.security import decrypt_token
from app.database.session import SessionLocal, init_db
from app.database import models
from app.services.video_processor import VideoProcessor, FFmpegNotFoundError
from app.services.metadata_generator import MetadataGenerator
from app.services.youtube_uploader import YouTubeUploader, YouTubeError, NotAuthenticatedError
from app import routes  # noqa: F401  (ensures route modules are importable)

from app.routes import auth, videos, shorts, upload, jobs  # noqa: E402
from app.routes import settings as settings_routes  # noqa: E402

_job_lock = asyncio.Lock()
_processing: Dict[int, bool] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_db()
    for directory in (settings.storage_dir, settings.uploads_dir, settings.clips_dir, settings.thumbnails_dir):
        os.makedirs(directory, exist_ok=True)

    # Create a default demo user so the app is usable out-of-the-box
    db = SessionLocal()
    try:
        if not db.query(models.User).filter(models.User.email == "demo@tobishorts.studio").first():
            demo = models.User(
                email="demo@tobishorts.studio",
                name="Demo User",
                hashed_password="$2b$12$Zq1zqnmjnQpUj6u.F3PRL.QE4YbDpVWgmjCmL82oV/bSh08Vlo1/G",  # bcrypt of "demo1234"
            )
            db.add(demo)
            db.commit()
    finally:
        db.close()

    # Start background job processor
    task = asyncio.create_task(_job_processor())

    yield

    # Shutdown
    task.cancel()


app = FastAPI(title="TOBI SHORTS STUDIO", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve stored files (clips/thumbnails/uploads) for preview/download
os.makedirs(settings.storage_dir, exist_ok=True)
app.mount("/storage", StaticFiles(directory=settings.storage_dir), name="storage")

app.include_router(auth.router)
app.include_router(videos.router)
app.include_router(shorts.router)
app.include_router(upload.router)
app.include_router(upload.auth_callback_router)
app.include_router(settings_routes.router)
app.include_router(jobs.router)


@app.get("/")
def root():
    return {"app": settings.app_name, "status": "ok"}


@app.get("/health")
def health():
    ffmpeg_ok = shutil.which(settings.ffmpeg_path) is not None
    ffprobe_ok = shutil.which(settings.ffprobe_path) is not None
    return {
        "status": "ok",
        "ffmpeg": ffmpeg_ok,
        "ffprobe": ffprobe_ok,
        "storage_dir": settings.storage_dir,
    }


# --------------------------------------------------------------------------- #
# Background job processor (splits imported videos into Shorts clips)
# --------------------------------------------------------------------------- #
async def _job_processor():
    while True:
        await asyncio.sleep(2)
        db = SessionLocal()
        try:
            pending = (
                db.query(models.ProcessingJob)
                .filter(models.ProcessingJob.status == models.JobStatus.pending)
                .order_by(models.ProcessingJob.created_at.asc())
                .all()
            )
            for job in pending:
                if _processing.get(job.id):
                    continue
                asyncio.create_task(_run_job(job.id))
        finally:
            db.close()


async def _run_job(job_id: int):
    async with _job_lock:
        _processing[job_id] = True

    db = SessionLocal()
    processor = VideoProcessor()

    try:
        job = (
            db.query(models.ProcessingJob)
            .filter(models.ProcessingJob.id == job_id)
            .first()
        )
        if not job:
            return
        job.status = models.JobStatus.running
        job.progress = 5
        db.commit()

        source = (
            db.query(models.SourceVideo)
            .filter(models.SourceVideo.id == job.source_video_id)
            .first()
        )
        if not source:
            job.status = models.JobStatus.failed
            job.error_message = "Source video not found"
            db.commit()
            return

        # Fetch user preferences
        duration_row = db.query(models.AppSetting).filter(
            models.AppSetting.user_id == source.user_id,
            models.AppSetting.key == "default_clip_duration_seconds",
        ).first()
        clip_duration = int(duration_row.value) if duration_row and duration_row.value else settings.default_clip_duration_seconds

        tags_row = db.query(models.AppSetting).filter(
            models.AppSetting.user_id == source.user_id,
            models.AppSetting.key == "default_hashtags",
        ).first()
        hashtags_val = tags_row.value if tags_row and tags_row.value else settings.default_hashtags
        metadata = MetadataGenerator(default_hashtags=hashtags_val)

        # Output directory for this video's clips
        clip_dir = os.path.join(settings.clips_dir, f"video_{source.id}")
        os.makedirs(clip_dir, exist_ok=True)

        try:
            clips = await processor.process_video(
                input_path=source.file_path,
                output_dir=clip_dir,
                clip_duration=clip_duration,
            )
        except FFmpegNotFoundError as exc:
            job.status = models.JobStatus.failed
            job.error_message = str(exc)
            source.status = models.VideoStatus.failed
            db.commit()
            return
        except Exception as exc:  # noqa: BLE001
            job.status = models.JobStatus.failed
            job.error_message = str(exc)
            source.status = models.VideoStatus.failed
            db.commit()
            return

        total = len(clips)
        job.total_clips = total

        # Clean previous generated shorts for this source video to prevent duplicates
        db.query(models.Short).filter(models.Short.source_video_id == source.id).delete()
        db.commit()

        created_shorts = []
        for index, clip in enumerate(clips):
            title = metadata.generate_title(source.title, clip.part_number, total)
            description = metadata.generate_description(
                source.title, clip.part_number, total, clip.start_time, clip.end_time
            )
            hashtags = metadata.generate_hashtags(clip.part_number)

            short = models.Short(
                user_id=source.user_id,
                source_video_id=source.id,
                part_number=clip.part_number,
                start_time=int(clip.start_time),
                end_time=int(clip.end_time),
                duration_seconds=int(round(clip.duration)),
                file_path=clip.file_path,
                thumbnail_path=clip.thumbnail_path,
                title=title,
                description=description,
                hashtags=hashtags,
                status=models.ShortStatus.generated,
            )
            db.add(short)
            db.commit()
            db.refresh(short)
            created_shorts.append(short)

            job.completed_clips = index + 1
            job.progress = int(((index + 1) / total) * 100) if total else 100
            db.commit()

        source.status = models.VideoStatus.completed
        job.status = models.JobStatus.completed
        job.progress = 100
        db.commit()

        # Check if auto-upload is enabled for this user
        auto_upload_row = db.query(models.AppSetting).filter(
            models.AppSetting.user_id == source.user_id,
            models.AppSetting.key == "auto_upload",
        ).first()
        auto_upload = (auto_upload_row.value.lower() == "true") if auto_upload_row and auto_upload_row.value else False

        if auto_upload:
            account = (
                db.query(models.YouTubeAccount)
                .filter(models.YouTubeAccount.user_id == source.user_id, models.YouTubeAccount.is_active == True)
                .order_by(models.YouTubeAccount.connected_at.desc())
                .first()
            )
            if account and account.access_token:
                privacy_row = db.query(models.AppSetting).filter(
                    models.AppSetting.user_id == source.user_id,
                    models.AppSetting.key == "default_privacy_status",
                ).first()
                privacy = privacy_row.value if privacy_row and privacy_row.value else settings.default_privacy_status

                cid_row = db.query(models.AppSetting).filter(
                    models.AppSetting.user_id == source.user_id,
                    models.AppSetting.key == "google_client_id",
                ).first()
                sec_row = db.query(models.AppSetting).filter(
                    models.AppSetting.user_id == source.user_id,
                    models.AppSetting.key == "google_client_secret",
                ).first()
                cid = (cid_row.value if cid_row and cid_row.value else settings.google_client_id) or ""
                csec = (sec_row.value if sec_row and sec_row.value else settings.google_client_secret) or ""

                interval_row = db.query(models.AppSetting).filter(
                    models.AppSetting.user_id == source.user_id,
                    models.AppSetting.key == "upload_interval_seconds",
                ).first()
                interval_sec = int(interval_row.value) if interval_row and interval_row.value else settings.upload_interval_seconds

                try:
                    uploader = YouTubeUploader(client_id=cid, client_secret=csec)
                    creds = YouTubeUploader.credentials_from_stored(
                        access_token=decrypt_token(account.access_token),
                        refresh_token=decrypt_token(account.refresh_token) if account.refresh_token else None,
                        expires_at=account.token_expires_at,
                        scopes=[s for s in (account.scopes or "").split(",") if s],
                        client_id=cid,
                        client_secret=csec,
                    )

                    for s in created_shorts:
                        try:
                            s.status = models.ShortStatus.uploading
                            db.commit()

                            # run_video is blocking (resumable chunked upload via googleapiclient);
                            # offload to a thread so the asyncio event loop stays responsive.
                            upload_res = await asyncio.to_thread(
                                uploader.upload_video,
                                creds=creds,
                                file_path=s.file_path,
                                title=s.title or f"Short Part {s.part_number}",
                                description=s.description or "",
                                hashtags=s.hashtags or "",
                                privacy_status=privacy,
                            )
                            s.youtube_video_id = upload_res["youtube_video_id"]
                            s.youtube_url = upload_res["youtube_url"]
                            s.status = models.ShortStatus.uploaded
                            s.uploaded_at = datetime.now(timezone.utc)
                            s.error_message = None

                            history = models.UploadHistory(
                                short_id=s.id,
                                user_id=source.user_id,
                                youtube_account_id=account.id,
                                status="success",
                                youtube_video_id=upload_res["youtube_video_id"],
                            )
                            db.add(history)
                            db.commit()

                            if interval_sec > 0:
                                await asyncio.sleep(min(interval_sec, 60))
                        except Exception as upload_exc:
                            s.status = models.ShortStatus.failed
                            s.error_message = str(upload_exc)
                            history = models.UploadHistory(
                                short_id=s.id,
                                user_id=source.user_id,
                                youtube_account_id=account.id,
                                status="failed",
                                error_message=str(upload_exc),
                            )
                            db.add(history)
                            db.commit()
                except Exception:
                    pass

    except Exception as exc:  # noqa: BLE001
        job = db.query(models.ProcessingJob).filter(models.ProcessingJob.id == job_id).first()
        if job:
            job.status = models.JobStatus.failed
            job.error_message = str(exc)
            db.commit()
    finally:
        db.close()
        async with _job_lock:
            _processing.pop(job_id, None)
