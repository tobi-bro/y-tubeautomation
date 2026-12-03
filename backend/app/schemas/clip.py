"""Clip schemas."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field
from pydantic.config import ConfigDict


class ClipResponse(BaseModel):
    id: int
    project_id: int
    part_number: int
    start_time: Optional[int] = None
    end_time: Optional[int] = None
    duration_seconds: Optional[int] = None
    score: int = 50
    reason: Optional[str] = None
    file_path: Optional[str] = None
    thumbnail_path: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[str] = None
    # AI metadata (Phase 3)
    title_options: Optional[List[str]] = None
    thumbnail_frame_seconds: Optional[int] = None
    status: str
    youtube_video_id: Optional[str] = None
    youtube_url: Optional[str] = None
    uploaded_at: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)


class ClipUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = None
    tags: Optional[str] = None
    start_time: Optional[int] = Field(default=None, ge=0)
    end_time: Optional[int] = Field(default=None, ge=0)
    thumbnail_frame_seconds: Optional[int] = Field(default=None, ge=0)
