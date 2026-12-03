"""Project schemas."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field
from pydantic.config import ConfigDict


class ProjectBase(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    source_type: str
    source_url: Optional[str] = None
    clip_mode: Optional[str] = Field(default="fixed", pattern="^(fixed|smart)$")


class ProjectCreate(ProjectBase):
    pass  # file upload is handled as multipart form data in the endpoint


class ProjectProcessRequest(BaseModel):
    clip_duration_seconds: Optional[int] = Field(default=None, ge=10, le=3600)
    mode: Optional[str] = Field(default=None, pattern="^(fixed|smart)$")


class ProjectResponse(ProjectBase):
    id: int
    user_id: int
    status: str
    duration_seconds: Optional[int] = None
    file_size_bytes: Optional[int] = None
    clip_count: int = 0
    latest_job_id: Optional[int] = None
    latest_job_status: Optional[str] = None
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)


class ProjectListItem(ProjectResponse):
    pass
