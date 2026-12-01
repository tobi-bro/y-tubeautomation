"""Shorts management routes."""

from __future__ import annotations

import os
import zipfile
import tempfile
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.session import get_db
from app.database import models


class ShortBase(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    hashtags: Optional[str] = None


class ShortResponse(BaseModel):
    id: int
    source_video_id: int
    part_number: int
    start_time: Optional[int] = None
    end_time: Optional[int] = None
    duration_seconds: Optional[int] = None
    file_path: Optional[str] = None
    thumbnail_path: Optional[str] = None
    file_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    hashtags: Optional[str] = None
    status: str
    youtube_video_id: Optional[str] = None
    youtube_url: Optional[str] = None
    uploaded_at: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str

    model_config = ConfigDict(from_attributes=True)


def _to_short_response(s: models.Short) -> ShortResponse:
    return ShortResponse(
        id=s.id,
        source_video_id=s.source_video_id,
        part_number=s.part_number,
        start_time=s.start_time,
        end_time=s.end_time,
        duration_seconds=s.duration_seconds,
        file_path=s.file_path,
        thumbnail_path=s.thumbnail_path,
        file_url=f"/api/shorts/{s.id}/file",
        thumbnail_url=f"/api/shorts/{s.id}/thumbnail",
        title=s.title,
        description=s.description,
        hashtags=s.hashtags,
        status=s.status.value if hasattr(s.status, "value") else str(s.status),
        youtube_video_id=s.youtube_video_id,
        youtube_url=s.youtube_url,
        uploaded_at=str(s.uploaded_at) if s.uploaded_at else None,
        error_message=s.error_message,
        created_at=str(s.created_at),
    )


class ShortUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    hashtags: Optional[str] = None


router = APIRouter(prefix="/api/shorts", tags=["shorts"])


@router.get("/", response_model=List[ShortResponse])
def list_shorts(
    source_video_id: Optional[int] = None,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(models.Short)
        .filter(models.Short.user_id == current_user.id)
    )
    if source_video_id is not None:
        query = query.filter(models.Short.source_video_id == source_video_id)
    shorts = query.order_by(models.Short.source_video_id.desc(), models.Short.part_number.asc()).all()
    return [_to_short_response(s) for s in shorts]


@router.get("/download-all")
def download_all_shorts(
    source_video_id: int,
    background_tasks: BackgroundTasks,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Authenticated bulk ZIP download of completed Shorts for a source video.

    Verifies ownership of the source video, includes only completed Shorts
    whose MP4 still exists on disk, streams the ZIP from a temporary file
    (without loading all videos into RAM), and removes the temporary ZIP
    after the response finishes.
    """
    # Verify ownership of the source video.
    video = (
        db.query(models.SourceVideo)
        .filter(
            models.SourceVideo.id == source_video_id,
            models.SourceVideo.user_id == current_user.id,
        )
        .first()
    )
    if not video:
        raise HTTPException(status_code=404, detail="Source video not found")

    # Completed Shorts owned by this user for this source video.
    shorts = (
        db.query(models.Short)
        .filter(
            models.Short.source_video_id == source_video_id,
            models.Short.user_id == current_user.id,
            models.Short.status.in_(
                [models.ShortStatus.generated, models.ShortStatus.uploaded]
            ),
        )
        .order_by(models.Short.part_number.asc())
        .all()
    )

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    tmp_path = tmp.name
    included: List[int] = []
    try:
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for short in shorts:
                # Never trust user-supplied paths; file_path comes from the DB.
                if not short.file_path or not os.path.exists(short.file_path):
                    continue
                arcname = f"tobi-short-{short.part_number:03d}.mp4"
                zf.write(short.file_path, arcname=arcname)
                included.append(short.id)
    finally:
        tmp.close()

    if not included:
        _remove_temp_file(tmp_path)
        raise HTTPException(
            status_code=404,
            detail="No completed Shorts available for download",
        )

    background_tasks.add_task(_remove_temp_file, tmp_path)
    return FileResponse(
        tmp_path,
        media_type="application/zip",
        filename="tobi-shorts-export.zip",
        background=background_tasks,
    )


@router.get("/{short_id}", response_model=ShortResponse)
def get_short(
    short_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    short = db.query(models.Short).filter(
        models.Short.id == short_id,
        models.Short.user_id == current_user.id,
    ).first()
    if not short:
        raise HTTPException(status_code=404, detail="Short not found")
    return _to_short_response(short)


@router.put("/{short_id}", response_model=ShortResponse)
def update_short(
    short_id: int,
    payload: ShortUpdate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    short = db.query(models.Short).filter(
        models.Short.id == short_id,
        models.Short.user_id == current_user.id,
    ).first()
    if not short:
        raise HTTPException(status_code=404, detail="Short not found")
    if payload.title is not None:
        short.title = payload.title
    if payload.description is not None:
        short.description = payload.description
    if payload.hashtags is not None:
        short.hashtags = payload.hashtags
    db.commit()
    db.refresh(short)
    return _to_short_response(short)


@router.get("/{short_id}/file")
def download_short(
    short_id: int,
    db: Session = Depends(get_db),
):
    short = db.query(models.Short).filter(models.Short.id == short_id).first()
    if not short or not short.file_path:
        raise HTTPException(status_code=404, detail="Short file not found")
    if not os.path.exists(short.file_path):
        raise HTTPException(status_code=404, detail="Short file missing on disk")
    return FileResponse(short.file_path, media_type="video/mp4", filename=f"short_part_{short.part_number:02d}.mp4")


def _remove_temp_file(path: str) -> None:
    """Best-effort cleanup of a temporary file after the response is sent."""
    try:
        os.remove(path)
    except OSError:
        pass


@router.get("/{short_id}/download")
def download_short_file(
    short_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Authenticated individual MP4 download.

    Verifies ownership and file existence before serving the original
    generated MP4 with a meaningful filename. Never exposes filesystem
    paths and never serves another user's files.
    """
    short = (
        db.query(models.Short)
        .filter(models.Short.id == short_id, models.Short.user_id == current_user.id)
        .first()
    )
    if not short:
        raise HTTPException(status_code=404, detail="Short not found")
    if not short.file_path:
        raise HTTPException(status_code=404, detail="Short file not found")
    if not os.path.exists(short.file_path):
        raise HTTPException(status_code=404, detail="Short file missing on disk")
    filename = f"tobi-short-{short.part_number:03d}.mp4"
    return FileResponse(
        short.file_path,
        media_type="video/mp4",
        filename=filename,
    )


@router.get("/{short_id}/thumbnail")
def get_thumbnail(
    short_id: int,
    db: Session = Depends(get_db),
):
    short = db.query(models.Short).filter(models.Short.id == short_id).first()
    if not short or not short.thumbnail_path:
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    if not os.path.exists(short.thumbnail_path):
        raise HTTPException(status_code=404, detail="Thumbnail missing on disk")
    return FileResponse(short.thumbnail_path, media_type="image/jpeg")


@router.delete("/{short_id}", status_code=204)
def delete_short(
    short_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    short = db.query(models.Short).filter(
        models.Short.id == short_id,
        models.Short.user_id == current_user.id,
    ).first()
    if not short:
        raise HTTPException(status_code=404, detail="Short not found")
    # Remove files from disk if present
    for path in (short.file_path, short.thumbnail_path):
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
    db.delete(short)
    db.commit()
    return None


# Resolve forward references (needed with `from __future__ import annotations`)
ShortResponse.model_rebuild()
