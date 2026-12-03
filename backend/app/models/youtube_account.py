"""YouTubeAccount model — encrypted OAuth 2.0 tokens (Phase 4)."""

from datetime import datetime
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class YouTubeAccount(Base, TimestampMixin):
    __tablename__ = "youtube_accounts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    channel_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    channel_thumbnail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Encrypted OAuth tokens (never store plaintext)
    access_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    scopes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["User"] = relationship(back_populates="youtube_accounts")
    upload_records: Mapped[List["UploadRecord"]] = relationship(
        back_populates="youtube_account"
    )
