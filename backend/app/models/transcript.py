"""Transcript and word-level timestamp models (Phase 2)."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import ForeignKey, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class WordTimestamp(Base, TimestampMixin):
    """A single transcribed word with its time interval within a source video."""

    __tablename__ = "word_timestamps"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    source_video_id: Mapped[int] = mapped_column(
        ForeignKey("source_videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    word: Mapped[str] = mapped_column(String(200), nullable=False)
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)

    source_video = relationship("SourceVideo", back_populates="word_timestamps")
