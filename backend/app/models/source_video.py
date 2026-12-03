"""SourceVideo model (the downloaded media asset belonging to a project)."""

from datetime import datetime
from typing import List, Optional

import enum

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class VideoStatus(str, enum.Enum):
    imported = "imported"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class SourceVideo(Base, TimestampMixin):
    __tablename__ = "source_videos"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[VideoStatus] = mapped_column(
        Enum(VideoStatus), default=VideoStatus.imported, nullable=False
    )

    # Transcription (Phase 2)
    transcript_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transcript_language: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    transcribed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="source_video")
    clips: Mapped[List["Clip"]] = relationship(
        back_populates="source_video", cascade="all, delete-orphan"
    )
    word_timestamps: Mapped[List["WordTimestamp"]] = relationship(
        back_populates="source_video", cascade="all, delete-orphan"
    )
