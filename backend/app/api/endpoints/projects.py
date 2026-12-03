"""Project endpoints: import, list, get, process."""

from __future__ import annotations

import os
import uuid
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, File, Form, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DBSession, require_api_rate_limit
from app.api.endpoints.clips import _to_clip_response
from app.core.config import get_allowed_extensions, settings
from app.core.exceptions import AppError, conflict, not_found, validation_error
from app.models.clip import Clip
from app.models.job import Job, JobStatus
from app.models.project import Project, ProjectStatus, SourceType
from app.models.source_video import SourceVideo, VideoStatus
from app.schemas.clip import ClipResponse
from app.services.downloader import DownloadError, download_youtube_video, is_youtube_url
from app.schemas.project import (
    ProjectListItem,
    ProjectProcessRequest,
    ProjectResponse,
)
from app.workers.job_worker import enqueue_process_job

router = APIRouter(tags=["projects"])


def _validate_file(file: UploadFile) -> None:
    ext = os.path.splitext(file.filename or "")[1].lower().lstrip(".")
    allowed = get_allowed_extensions()
    if ext not in allowed:
        raise validation_error(
            f"Unsupported file type '.{ext}'. Allowed: {', '.join(allowed)}"
        )


def _to_project_response(
    db: Session,
    project: Project,
    source_video: Optional[SourceVideo] = None,
) -> ProjectResponse:
    if source_video is None:
        source_video = (
            db.query(SourceVideo)
            .filter(SourceVideo.project_id == project.id)
            .first()
        )
    clip_count = (
        db.query(Clip).filter(Clip.project_id == project.id).count()
    )
    latest_job = (
        db.query(Job)
        .filter(Job.project_id == project.id)
        .order_by(Job.created_at.desc())
        .first()
    )
    return ProjectResponse(
        id=project.id,
        name=project.name,
        source_type=project.source_type.value,
        source_url=project.source_url,
        user_id=project.user_id,
        status=project.status.value,
        clip_mode=project.clip_mode,
        duration_seconds=source_video.duration_seconds if source_video else None,
        file_size_bytes=source_video.file_size_bytes if source_video else None,
        clip_count=clip_count,
        latest_job_id=latest_job.id if latest_job else None,
        latest_job_status=latest_job.status.value if latest_job else None,
        created_at=str(project.created_at),
        updated_at=str(project.updated_at),
    )


@router.post(
    "/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_project(
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
    background_tasks: BackgroundTasks,
    url: Optional[str] = Form(None),
    auto_generate: bool = Form(True),
    clip_duration_seconds: Optional[int] = Form(None),
    mode: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
):
    require_api_rate_limit(request, current_user)

    if url is None and file is None:
        raise validation_error("Provide either a YouTube URL (url) or a video file (file).")
    if url is not None and file is not None:
        raise validation_error("Provide either a YouTube URL or a file, not both.")

    if mode and mode not in ("fixed", "smart"):
        raise validation_error("mode must be 'fixed' or 'smart'")

    if url is not None:
        url = url.strip()
        if not is_youtube_url(url):
            raise validation_error("Invalid YouTube video URL.")
        return _import_youtube(
            db=db,
            current_user=current_user,
            url=url,
            auto_generate=auto_generate,
            clip_duration_seconds=clip_duration_seconds,
            mode=mode,
        )

    assert file is not None
    _validate_file(file)
    return _import_upload(
        db=db,
        current_user=current_user,
        file=file,
        auto_generate=auto_generate,
        clip_duration_seconds=clip_duration_seconds,
        mode=mode,
        background_tasks=background_tasks,
    )


def _import_youtube(
    db: Session,
    current_user: CurrentUser,
    url: str,
    auto_generate: bool,
    clip_duration_seconds: Optional[int],
    mode: Optional[str],
) -> ProjectResponse:
    effective_mode = mode or settings.clip_mode
    existing_project = (
        db.query(Project)
        .filter(Project.user_id == current_user.id)
        .filter(Project.source_url == url)
        .first()
    )
    if existing_project:
        source_video = (
            db.query(SourceVideo)
            .filter(SourceVideo.project_id == existing_project.id)
            .first()
        )
        if source_video and source_video.file_path and os.path.exists(source_video.file_path):
            if auto_generate:
                enqueue_process_job(
                    db,
                    current_user.id,
                    existing_project.id,
                    source_video.id,
                    clip_duration_seconds,
                    effective_mode,
                )
            return _to_project_response(db, existing_project, source_video)

    try:
        download_result = download_youtube_video(url, settings.uploads_dir)
    except DownloadError as exc:
        raise AppError(status_code=422, message=str(exc), code="download_failed")

    file_size = os.path.getsize(download_result.file_path)

    project = Project(
        user_id=current_user.id,
        name=download_result.title or "YouTube Video",
        source_type=SourceType.youtube,
        source_url=url,
        status=ProjectStatus.imported,
        clip_mode=effective_mode,
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    source_video = SourceVideo(
        project_id=project.id,
        file_path=download_result.file_path,
        duration_seconds=download_result.duration_seconds,
        file_size_bytes=file_size,
        status=VideoStatus.imported,
    )
    db.add(source_video)
    db.commit()
    db.refresh(source_video)

    project.source_video = source_video
    if auto_generate:
        enqueue_process_job(
            db,
            current_user.id,
            project.id,
            source_video.id,
            clip_duration_seconds,
            effective_mode,
        )

    return _to_project_response(db, project, source_video)


def _import_upload(
    db: Session,
    current_user: CurrentUser,
    file: UploadFile,
    auto_generate: bool,
    clip_duration_seconds: Optional[int],
    mode: Optional[str],
    background_tasks: BackgroundTasks,
) -> ProjectResponse:
    effective_mode = mode or settings.clip_mode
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
                raise AppError(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    message=f"File exceeds {settings.max_upload_size_mb}MB limit.",
                    code="file_too_large",
                )
            buffer.write(chunk)

    duration_seconds = None
    try:
        import json
        import subprocess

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

    project = Project(
        user_id=current_user.id,
        name=clean_title,
        source_type=SourceType.upload,
        source_url=None,
        status=ProjectStatus.imported,
        clip_mode=effective_mode,
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    source_video = SourceVideo(
        project_id=project.id,
        file_path=stored_path,
        duration_seconds=duration_seconds,
        file_size_bytes=total,
        status=VideoStatus.imported,
    )
    db.add(source_video)
    db.commit()
    db.refresh(source_video)

    if auto_generate:
        enqueue_process_job(
            db,
            current_user.id,
            project.id,
            source_video.id,
            clip_duration_seconds,
            effective_mode,
        )

    return _to_project_response(db, project, source_video)


@router.get("/projects", response_model=List[ProjectListItem])
def list_projects(
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    projects = (
        db.query(Project)
        .filter(Project.user_id == current_user.id)
        .order_by(Project.created_at.desc())
        .all()
    )
    return [_to_project_response(db, p) for p in projects]


@router.get("/projects/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: int,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.user_id == current_user.id)
        .first()
    )
    if not project:
        raise not_found("Project not found")
    return _to_project_response(db, project)


@router.post("/projects/{project_id}/process", status_code=status.HTTP_202_ACCEPTED)
def process_project(
    project_id: int,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
    payload: Optional[ProjectProcessRequest] = None,
):
    require_api_rate_limit(request, current_user)
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.user_id == current_user.id)
        .first()
    )
    if not project:
        raise not_found("Project not found")

    source_video = (
        db.query(SourceVideo)
        .filter(SourceVideo.project_id == project_id)
        .first()
    )
    if not source_video:
        raise validation_error("Project has no source video.")
    if not source_video.file_path or not os.path.exists(source_video.file_path):
        raise validation_error("Source video file does not exist on disk")

    running = (
        db.query(Job)
        .filter(Job.project_id == project_id)
        .filter(Job.status.in_([JobStatus.pending, JobStatus.running]))
        .first()
    )
    if running:
        raise conflict("A processing job is already running for this project.")

    mode = payload.mode if payload else None
    job = enqueue_process_job(
        db,
        current_user.id,
        project_id,
        source_video.id,
        payload.clip_duration_seconds if payload else None,
        mode,
    )
    return {"message": "Processing job queued", "job_id": job.id, "project_id": project_id}


@router.get("/projects/{project_id}/clips", response_model=List[ClipResponse])
def list_project_clips(
    project_id: int,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.user_id == current_user.id)
        .first()
    )
    if not project:
        raise not_found("Project not found")
    clips = (
        db.query(Clip)
        .filter(Clip.project_id == project_id, Clip.user_id == current_user.id)
        .order_by(Clip.part_number.asc())
        .all()
    )
    return [_to_clip_response(c) for c in clips]


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.user_id == current_user.id)
        .first()
    )
    if not project:
        raise not_found("Project not found")

    clips = db.query(Clip).filter(Clip.project_id == project_id).all()
    for clip in clips:
        for path in (clip.file_path, clip.thumbnail_path):
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    sv = db.query(SourceVideo).filter(SourceVideo.project_id == project_id).first()
    if sv and sv.file_path and os.path.exists(sv.file_path):
        try:
            os.remove(sv.file_path)
        except OSError:
            pass

    db.delete(project)
    db.commit()
    return None
