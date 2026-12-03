"""Upload / scheduling schemas (Phase 4)."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field
from pydantic.config import ConfigDict


class UploadRequest(BaseModel):
    clip_ids: List[int]
    privacy_status: str = Field(default="private", pattern="^(private|unlisted|public)$")
    scheduled_at: Optional[datetime] = None  # if set, schedule instead of immediate upload


class UploadResult(BaseModel):
    clip_id: int
    status: str  # success | failed | scheduled | skipped
    youtube_video_id: Optional[str] = None
    youtube_url: Optional[str] = None
    error: Optional[str] = None


class UploadResponse(BaseModel):
    results: List[UploadResult]


class ChannelResponse(BaseModel):
    connected: bool
    channel_id: Optional[str] = None
    channel_title: Optional[str] = None
    channel_thumbnail: Optional[str] = None
    subscriber_count: Optional[str] = None


class ConnectResponse(BaseModel):
    auth_url: str


class DailyQueueRequest(BaseModel):
    enabled: bool
    hour: int = Field(default=18, ge=0, le=23)  # default 6 PM
    minute: int = Field(default=0, ge=0, le=59)
    privacy_status: str = Field(default="private", pattern="^(private|unlisted|public)$")


class DailyQueueResponse(BaseModel):
    enabled: bool
    hour: int
    minute: int
    privacy_status: str
    next_run_at: Optional[str] = None
    queued_clip_ids: List[int] = []


class UploadRecordResponse(BaseModel):
    id: int
    clip_id: int
    status: str
    youtube_video_id: Optional[str] = None
    youtube_url: Optional[str] = None
    error_message: Optional[str] = None
    scheduled_at: Optional[str] = None
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)
