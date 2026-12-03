"""Source video import routes: YouTube URL and MP4 upload."""

from __future__ import annotations

import os
import shutil
import uuid
from typing import Optional, List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.config import get_allowed_extensions, settings
from app.core.security import get_current_user
from app.database.session import get_db
from app.database import models
from app.services.downloader import DownloadError, download_youtube_video, is_youtube_url

router = APIRouter(prefix="/api/videos", tags=["videos"])


class YouTubeImportRequest(BaseModel):
    url: str
    auto_generate: bool = True
    clip_duration_seconds: Optional[int] = 90


class GenerateShortsRequest(BaseModel):
    clip_duration_seconds: Optional[int] = 90
    auto_upload: Optional[bool] = None


class VideoResponse(BaseModel):
    id: int
    title: str
    source_type: str
    source_url: Optional[str] = None
    duration_seconds: Optional[int] = None
    file_size_bytes: Optional[int] = None
    status: str
    created_at: str
    shorts_count: int = 0
    latest_job_id: Optional[int] = None
    latest_job_status: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


def _validate_file(file: UploadFile) -> None:
    ext = os.path.splitext(file.filename or "")[1].lower().lstrip(".")
    if ext not in get_allowed_extensions():
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '.{ext}'. Allowed: {', '.join(get_allowed_extensions())}",
        )


def _to_video_response(video: models.SourceVideo, db: Session) -> VideoResponse:
    shorts_count = db.query(models.Short).filter(models.Short.source_video_id == video.id).count()
    latest_job = (
        db.query(models.ProcessingJob)
        .filter(models.ProcessingJob.source_video_id == video.id)
        .order_by(models.ProcessingJob.created_at.desc())
        .first()
    )
    return VideoResponse(
        id=video.id,
        title=video.title,
        source_type=video.source_type.value if hasattr(video.source_type, "value") else str(video.source_type),
        source_url=video.source_url,
        duration_seconds=video.duration_seconds,
        file_size_bytes=video.file_size_bytes,
        status=video.status.value if hasattr(video.status, "value") else str(video.status),
        created_at=str(video.created_at),
        shorts_count=shorts_count,
        latest_job_id=latest_job.id if latest_job else None,
        latest_job_status=latest_job.status.value if latest_job and hasattr(latest_job.status, "value") else (str(latest_job.status) if latest_job else None),
    )


def _queue_job(db: Session, user_id: int, video_id: int) -> models.ProcessingJob:
    job = models.ProcessingJob(
        user_id=user_id,
        source_video_id=video_id,
        status=models.JobStatus.pending,
        progress=0,
        total_clips=0,
        completed_clips=0,
    )
    db.add(job)
    video = db.query(models.SourceVideo).filter(models.SourceVideo.id == video_id).first()
    if video:
        video.status = models.VideoStatus.processing
    db.commit()
    db.refresh(job)
    return job


@router.post("/import/youtube", response_model=VideoResponse, status_code=status.HTTP_202_ACCEPTED)
def import_youtube(
    payload: YouTubeImportRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    url = payload.url.strip()
    if not is_youtube_url(url):
        raise HTTPException(status_code=400, detail="Invalid YouTube video URL.")

    # Prevent duplicate active processing of the same URL by this user
    existing = (
        db.query(models.SourceVideo)
        .filter(models.SourceVideo.user_id == current_user.id)
        .filter(models.SourceVideo.source_url == url)
        .first()
    )
    if existing and os.path.exists(existing.file_path or ""):
        if payload.auto_generate:
            _queue_job(db, current_user.id, existing.id)
        return _to_video_response(existing, db)

    try:
        download_result = download_youtube_video(url, settings.uploads_dir)
    except DownloadError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    file_size = os.path.getsize(download_result.file_path)

    video = models.SourceVideo(
        user_id=current_user.id,
        title=download_result.title,
        source_type=models.SourceType.youtube,
        source_url=url,
        file_path=download_result.file_path,
        duration_seconds=download_result.duration_seconds,
        file_size_bytes=file_size,
        status=models.VideoStatus.imported,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    if payload.auto_generate:
        _queue_job(db, current_user.id, video.id)

    return _to_video_response(video, db)


@router.post("/import/upload", response_model=VideoResponse, status_code=status.HTTP_202_ACCEPTED)
def import_upload(
    file: UploadFile = File(...),
    auto_generate: bool = Form(True),
    clip_duration_seconds: Optional[int] = Form(90),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _validate_file(file)

    os.makedirs(settings.uploads_dir, exist_ok=True)
    ext = os.path.splitext(file.filename or "")[1].lower()
    stored_name = f"{uuid.uuid4().hex}{ext}"
    stored_path = os.path.join(settings.uploads_dir, stored_name)

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    total = 0
    with open(stored_path, "wb") as buffer:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                buffer.close()
                if os.path.exists(stored_path):
                    os.remove(stored_path)
                raise HTTPException(
                    status_code=413,
                    detail=f"File exceeds {settings.max_upload_size_mb}MB limit.",
                )
            buffer.write(chunk)

    # Probe duration via ffprobe
    duration_seconds = None
    try:
        import subprocess
        import json

        result = subprocess.run(
            [
                settings.ffprobe_path,
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "format=duration",
                "-of", "json",
                stored_path,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(result.stdout)
        duration_seconds = int(float(data["format"]["duration"]))
    except Exception:
        duration_seconds = None

    clean_title = os.path.splitext(file.filename or "Untitled")[0]

    video = models.SourceVideo(
        user_id=current_user.id,
        title=clean_title,
        source_type=models.SourceType.upload,
        file_path=stored_path,
        duration_seconds=duration_seconds,
        file_size_bytes=total,
        status=models.VideoStatus.imported,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    if auto_generate:
        _queue_job(db, current_user.id, video.id)

    return _to_video_response(video, db)


@router.post("/{video_id}/generate", status_code=status.HTTP_202_ACCEPTED)
def generate_shorts(
    video_id: int,
    payload: Optional[GenerateShortsRequest] = None,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    video = db.query(models.SourceVideo).filter(
        models.SourceVideo.id == video_id,
        models.SourceVideo.user_id == current_user.id,
    ).first()
    if not video:
        raise HTTPException(status_code=404, detail="Source video not found")

    if not video.file_path or not os.path.exists(video.file_path):
        raise HTTPException(status_code=400, detail="Video file does not exist on disk")

    job = _queue_job(db, current_user.id, video.id)
    return {"message": "Processing job queued", "job_id": job.id, "video_id": video.id}


@router.get("/", response_model=List[VideoResponse])
def list_videos(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    videos = (
        db.query(models.SourceVideo)
        .filter(models.SourceVideo.user_id == current_user.id)
        .order_by(models.SourceVideo.created_at.desc())
        .all()
    )
    return [_to_video_response(v, db) for v in videos]


@router.get("/{video_id}", response_model=VideoResponse)
def get_video(
    video_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    video = db.query(models.SourceVideo).filter(
        models.SourceVideo.id == video_id,
        models.SourceVideo.user_id == current_user.id,
    ).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return _to_video_response(video, db)


@router.delete("/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_video(
    video_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    video = db.query(models.SourceVideo).filter(
        models.SourceVideo.id == video_id,
        models.SourceVideo.user_id == current_user.id,
    ).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    # Clean up source file
    if video.file_path and os.path.exists(video.file_path):
        try:
            os.remove(video.file_path)
        except OSError:
            pass

    # Clean up clips directory
    clip_dir = os.path.join(settings.clips_dir, f"video_{video.id}")
    if os.path.exists(clip_dir):
        try:
            shutil.rmtree(clip_dir)
        except OSError:
            pass

    db.delete(video)
    db.commit()
    return None
