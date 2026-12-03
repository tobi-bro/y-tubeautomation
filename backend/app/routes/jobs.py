
"""Processing job status routes."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.session import get_db
from app.database import models


class JobResponse(BaseModel):
    id: int
    source_video_id: int
    status: str
    progress: int
    total_clips: int
    completed_clips: int
    error_message: Optional[str] = None
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)


def _to_job_response(j: models.ProcessingJob) -> JobResponse:
    return JobResponse(
        id=j.id,
        source_video_id=j.source_video_id,
        status=j.status.value if hasattr(j.status, "value") else str(j.status),
        progress=j.progress,
        total_clips=j.total_clips,
        completed_clips=j.completed_clips,
        error_message=j.error_message,
        created_at=str(j.created_at) if j.created_at else "",
        updated_at=str(j.updated_at) if j.updated_at else "",
    )


router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("/", response_model=List[JobResponse])
def list_jobs(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    jobs = (
        db.query(models.ProcessingJob)
        .filter(models.ProcessingJob.user_id == current_user.id)
        .order_by(models.ProcessingJob.created_at.desc())
        .all()
    )
    return [_to_job_response(j) for j in jobs]


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(models.ProcessingJob).filter(
        models.ProcessingJob.id == job_id,
        models.ProcessingJob.user_id == current_user.id,
    ).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return _to_job_response(job)


# Resolve forward references (needed with `from __future__ import annotations`)
JobResponse.model_rebuild()
