"""UploadRecord model — tracks YouTube uploads per clip (Phase 4)."""

from datetime import datetime
from typing import Optional

import enum

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class UploadStatus(str, enum.Enum):
    pending = "pending"
    uploading = "uploading"
    success = "success"
    failed = "failed"
    scheduled = "scheduled"


class UploadRecord(Base, TimestampMixin):
    __tablename__ = "upload_records"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    clip_id: Mapped[int] = mapped_column(
        ForeignKey("clips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    youtube_account_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("youtube_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[UploadStatus] = mapped_column(
        Enum(UploadStatus), default=UploadStatus.pending, nullable=False
    )
    youtube_video_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    youtube_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Scheduling (Phase 4)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    recurrence_cron: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )  # e.g. "0 18 * * *" for daily at 6 PM
    next_scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    clip: Mapped["Clip"] = relationship(back_populates="upload_records")
    user: Mapped["User"] = relationship(back_populates="upload_records")
    youtube_account: Mapped[Optional["YouTubeAccount"]] = relationship(
        back_populates="upload_records"
    )
