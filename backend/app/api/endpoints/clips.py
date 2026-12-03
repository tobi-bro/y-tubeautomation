"""Clip endpoints: get, update, delete, regenerate metadata (Phase 3)."""

from __future__ import annotations

import io
import os
import zipfile
from typing import List, Optional

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, DBSession, require_api_rate_limit
from app.core.config import settings
from app.core.exceptions import not_found, validation_error
from app.models.clip import Clip
from app.models.project import Project
from app.models.source_video import SourceVideo
from app.models.transcript import WordTimestamp
from app.schemas.clip import ClipResponse, ClipUpdate
from app.services.metadata_generator import MetadataGenerator


class ClipRegenerateRequest(BaseModel):
    fields: List[str] = Field(
        default=["titles", "description", "tags", "thumbnail_frame"],
        description="Which metadata fields to regenerate: titles, description, tags, thumbnail_frame",
    )


class ClipZipRequest(BaseModel):
    clip_ids: List[int] = Field(min_length=1)


router = APIRouter(tags=["clips"])


def _to_clip_response(clip: Clip) -> ClipResponse:
    title_options: Optional[List[str]] = None
    if clip.title_options:
        try:
            import json

            title_options = json.loads(clip.title_options)
        except (ValueError, TypeError):
            title_options = None
    return ClipResponse(
        id=clip.id,
        project_id=clip.project_id,
        part_number=clip.part_number,
        start_time=clip.start_time,
        end_time=clip.end_time,
        duration_seconds=clip.duration_seconds,
        score=clip.score,
        reason=clip.reason,
        file_path=clip.file_path,
        thumbnail_path=clip.thumbnail_path,
        title=clip.title,
        description=clip.description,
        tags=clip.tags,
        title_options=title_options,
        thumbnail_frame_seconds=clip.thumbnail_frame_seconds,
        status=clip.status.value,
        youtube_video_id=clip.youtube_video_id,
        youtube_url=clip.youtube_url,
        uploaded_at=str(clip.uploaded_at) if clip.uploaded_at else None,
        error_message=clip.error_message,
        created_at=str(clip.created_at),
        updated_at=str(clip.updated_at),
    )


@router.get("/clips", response_model=List[ClipResponse])
def list_clips(
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
    project_id: Optional[int] = Query(None),
):
    require_api_rate_limit(request, current_user)
    query = db.query(Clip).filter(Clip.user_id == current_user.id)
    if project_id is not None:
        query = query.filter(Clip.project_id == project_id)
    clips = query.order_by(Clip.project_id.desc(), Clip.part_number.asc()).all()
    return [_to_clip_response(c) for c in clips]


@router.post("/clips/download-zip")
def download_clips_zip(
    payload: ClipZipRequest,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    clips = (
        db.query(Clip)
        .filter(Clip.user_id == current_user.id, Clip.id.in_(payload.clip_ids))
        .order_by(Clip.part_number.asc())
        .all()
    )
    valid = [c for c in clips if c.file_path and os.path.exists(c.file_path)]
    if not valid:
        raise not_found("No downloadable clip files found for the selected IDs.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for clip in valid:
            arcname = f"project_{clip.project_id}_part_{clip.part_number:02d}.mp4"
            zf.write(clip.file_path, arcname=arcname)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="tobi-shorts-export.zip"'},
    )


@router.get("/clips/{clip_id}", response_model=ClipResponse)
def get_clip(
    clip_id: int,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    clip = (
        db.query(Clip)
        .filter(Clip.id == clip_id, Clip.user_id == current_user.id)
        .first()
    )
    if not clip:
        raise not_found("Clip not found")
    return _to_clip_response(clip)


@router.patch("/clips/{clip_id}", response_model=ClipResponse)
def update_clip(
    clip_id: int,
    payload: ClipUpdate,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    clip = (
        db.query(Clip)
        .filter(Clip.id == clip_id, Clip.user_id == current_user.id)
        .first()
    )
    if not clip:
        raise not_found("Clip not found")

    data = payload.model_dump(exclude_unset=True)
    if "title" in data and data["title"] is not None:
        clip.title = data["title"]
    if "description" in data:
        clip.description = data["description"]
    if "tags" in data:
        clip.tags = data["tags"]
    if "start_time" in data:
        clip.start_time = data["start_time"]
    if "end_time" in data:
        clip.end_time = data["end_time"]
    if (
        clip.start_time is not None
        and clip.end_time is not None
    ):
        if clip.end_time <= clip.start_time:
            raise validation_error("end_time must be greater than start_time")
        if "start_time" in data or "end_time" in data:
            clip.duration_seconds = clip.end_time - clip.start_time
    if "thumbnail_frame_seconds" in data:
        clip.thumbnail_frame_seconds = data["thumbnail_frame_seconds"]

    db.commit()
    db.refresh(clip)
    return _to_clip_response(clip)


@router.post("/clips/{clip_id}/regenerate", response_model=ClipResponse)
def regenerate_clip_metadata(
    clip_id: int,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
    payload: Optional[ClipRegenerateRequest] = None,
):
    """Regenerate AI metadata for a clip (titles, description, tags, thumbnail frame).

    Only regenerates the fields listed in ``fields``; omitted fields keep their
    current values. User-edited fields are overwritten unless excluded.
    """
    require_api_rate_limit(request, current_user)
    clip = (
        db.query(Clip)
        .filter(Clip.id == clip_id, Clip.user_id == current_user.id)
        .first()
    )
    if not clip:
        raise not_found("Clip not found")

    fields = payload.fields if payload else ["titles", "description", "tags", "thumbnail_frame"]
    valid_fields = {"titles", "description", "tags", "thumbnail_frame"}
    invalid = set(fields) - valid_fields
    if invalid:
        raise validation_error(
            f"Invalid field(s): {', '.join(sorted(invalid))}. "
            f"Valid: {', '.join(sorted(valid_fields))}"
        )

    # Gather context for generation
    source_video = (
        db.query(SourceVideo).filter(SourceVideo.id == clip.source_video_id).first()
    )
    source_title = clip.title or (source_video.file_path or "Video") if source_video else "Video"
    project = db.query(Project).filter(Project.id == clip.project_id).first()
    total_parts = (
        db.query(Clip).filter(Clip.project_id == clip.project_id).count()
        if project else 1
    )
    part_number = clip.part_number or 1
    start_time = int(clip.start_time or 0)
    end_time = int(clip.end_time or 0)

    # Word transcript for context
    words = (
        db.query(WordTimestamp)
        .filter(WordTimestamp.source_video_id == clip.source_video_id)
        .order_by(WordTimestamp.order_index.asc())
        .all()
    )
    clip_text = " ".join(w.word for w in words) if words else ""

    generator = MetadataGenerator(default_hashtags=settings.default_hashtags)
    metadata = generator.generate_metadata(
        source_title=source_title,
        clip_text=clip_text,
        part_number=part_number,
        total_parts=total_parts,
        start_time=start_time,
        end_time=end_time,
        duration_seconds=clip.duration_seconds,
    )

    import json as _json

    if "titles" in fields:
        clip.title_options = _json.dumps(metadata.get("titles", []))
        # Keep the primary title in sync with the first option
        titles = metadata.get("titles", [])
        if titles:
            clip.title = titles[0]
    if "description" in fields:
        clip.description = metadata.get("description", "")
    if "tags" in fields:
        hashtags = metadata.get("hashtags", "")
        tags = metadata.get("tags", [])
        # Merge hashtags + tags into the tags field
        combined = []
        if hashtags:
            combined.extend(hashtags.split())
        if tags:
            combined.extend(tags)
        clip.tags = " ".join(combined)[:2000]
    if "thumbnail_frame" in fields:
        clip.thumbnail_frame_seconds = metadata.get("thumbnail_frame_seconds")

    db.commit()
    db.refresh(clip)
    return _to_clip_response(clip)


@router.get("/clips/{clip_id}/file")
def get_clip_file(
    clip_id: int,
    db: DBSession,
):
    clip = db.query(Clip).filter(Clip.id == clip_id).first()
    if not clip or not clip.file_path or not os.path.exists(clip.file_path):
        raise not_found("Clip video file not found")
    return FileResponse(
        clip.file_path,
        media_type="video/mp4",
        filename=f"clip_part_{clip.part_number:02d}.mp4",
    )


@router.get("/clips/{clip_id}/thumbnail")
def get_clip_thumbnail(
    clip_id: int,
    db: DBSession,
):
    clip = db.query(Clip).filter(Clip.id == clip_id).first()
    if not clip or not clip.thumbnail_path or not os.path.exists(clip.thumbnail_path):
        raise not_found("Clip thumbnail not found")
    return FileResponse(clip.thumbnail_path, media_type="image/jpeg")


@router.get("/clips/{clip_id}/download")
def download_clip_file(
    clip_id: int,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    clip = (
        db.query(Clip)
        .filter(Clip.id == clip_id, Clip.user_id == current_user.id)
        .first()
    )
    if not clip or not clip.file_path or not os.path.exists(clip.file_path):
        raise not_found("Clip file not found")
    return FileResponse(
        clip.file_path,
        media_type="video/mp4",
        filename=f"tobi-short-part-{clip.part_number:02d}.mp4",
    )


@router.delete("/clips/{clip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clip(
    clip_id: int,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    clip = (
        db.query(Clip)
        .filter(Clip.id == clip_id, Clip.user_id == current_user.id)
        .first()
    )
    if not clip:
        raise not_found("Clip not found")

    # Remove files from disk if present
    for path in (clip.file_path, clip.thumbnail_path):
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

    db.delete(clip)
    db.commit()
    return None
