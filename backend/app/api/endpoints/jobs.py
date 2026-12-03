"""Job endpoints: get job progress/status."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DBSession, require_api_rate_limit
from app.core.exceptions import not_found
from app.models.job import Job
from app.schemas.job import JobResponse

router = APIRouter(tags=["jobs"])


def _to_job_response(job: Job) -> JobResponse:
    return JobResponse(
        id=job.id,
        project_id=job.project_id,
        status=job.status.value,
        progress=job.progress,
        total_clips=job.total_clips,
        completed_clips=job.completed_clips,
        error_message=job.error_message,
        created_at=str(job.created_at),
        updated_at=str(job.updated_at),
    )


@router.get("/jobs", response_model=List[JobResponse])
def list_jobs(
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    jobs = (
        db.query(Job)
        .filter(Job.user_id == current_user.id)
        .order_by(Job.created_at.desc())
        .all()
    )
    return [_to_job_response(j) for j in jobs]


@router.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(
    job_id: int,
    request: Request,
    db: DBSession,
    current_user: CurrentUser,
):
    require_api_rate_limit(request, current_user)
    job = (
        db.query(Job)
        .filter(Job.id == job_id, Job.user_id == current_user.id)
        .first()
    )
    if not job:
        raise not_found("Job not found")
    return _to_job_response(job)
