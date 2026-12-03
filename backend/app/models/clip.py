"""Clip model — one vertical 9:16 Short cut from a source video."""

from datetime import datetime
from typing import List, Optional

import enum

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class ClipStatus(str, enum.Enum):
    pending = "pending"
    generated = "generated"
    uploading = "uploading"
    uploaded = "uploaded"
    failed = "failed"


class Clip(Base, TimestampMixin):
    __tablename__ = "clips"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_video_id: Mapped[int] = mapped_column(
        ForeignKey("source_videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    part_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    end_time: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    score: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    file_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    thumbnail_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tags: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # comma-separated
    # AI metadata (Phase 3)
    title_options: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array of 3 titles
    thumbnail_frame_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[ClipStatus] = mapped_column(
        Enum(ClipStatus), default=ClipStatus.pending, nullable=False
    )
    youtube_video_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, unique=True
    )
    youtube_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="clips")
    user: Mapped["User"] = relationship(back_populates="clips")
    source_video: Mapped["SourceVideo"] = relationship(back_populates="clips")
    upload_records: Mapped[List["UploadRecord"]] = relationship(
        back_populates="clip", cascade="all, delete-orphan"
    )
