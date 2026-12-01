"""SQLAlchemy ORM models for TOBI SHORTS STUDIO."""

import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database.session import Base


class SourceType(str, enum.Enum):
    youtube = "youtube"
    upload = "upload"


class VideoStatus(str, enum.Enum):
    imported = "imported"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class ShortStatus(str, enum.Enum):
    generated = "generated"
    uploading = "uploading"
    uploaded = "uploaded"
    failed = "failed"
    pending = "pending"


class JobStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class PrivacyStatus(str, enum.Enum):
    private = "private"
    unlisted = "unlisted"
    public = "public"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=True)
    hashed_password = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    youtube_accounts = relationship("YouTubeAccount", back_populates="user", cascade="all, delete-orphan")
    source_videos = relationship("SourceVideo", back_populates="user", cascade="all, delete-orphan")
    shorts = relationship("Short", back_populates="user", cascade="all, delete-orphan")
    jobs = relationship("ProcessingJob", back_populates="user", cascade="all, delete-orphan")
    upload_history = relationship("UploadHistory", back_populates="user", cascade="all, delete-orphan")
    settings = relationship("AppSetting", back_populates="user", cascade="all, delete-orphan")


class YouTubeAccount(Base):
    __tablename__ = "youtube_accounts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    channel_id = Column(String(255), nullable=False, index=True)
    channel_title = Column(String(255), nullable=True)
    channel_thumbnail = Column(Text, nullable=True)

    # Encrypted OAuth tokens (never store plaintext passwords)
    access_token = Column(Text, nullable=True)
    refresh_token = Column(Text, nullable=True)
    token_expires_at = Column(DateTime, nullable=True)
    scopes = Column(Text, nullable=True)

    connected_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="youtube_accounts")
    upload_history = relationship("UploadHistory", back_populates="youtube_account")


class SourceVideo(Base):
    __tablename__ = "source_videos"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    title = Column(String(500), nullable=False)
    source_type = Column(Enum(SourceType), nullable=False)
    source_url = Column(Text, nullable=True)  # YouTube URL or local file path reference
    file_path = Column(Text, nullable=True)  # stored local file path
    duration_seconds = Column(Integer, nullable=True)
    file_size_bytes = Column(Integer, nullable=True)

    status = Column(Enum(VideoStatus), default=VideoStatus.imported, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="source_videos")
    shorts = relationship("Short", back_populates="source_video", cascade="all, delete-orphan")
    jobs = relationship("ProcessingJob", back_populates="source_video", cascade="all, delete-orphan")


class Short(Base):
    __tablename__ = "shorts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    source_video_id = Column(Integer, ForeignKey("source_videos.id", ondelete="CASCADE"), nullable=False, index=True)

    part_number = Column(Integer, nullable=False)
    start_time = Column(Integer, nullable=True)  # seconds
    end_time = Column(Integer, nullable=True)  # seconds
    duration_seconds = Column(Integer, nullable=True)

    file_path = Column(Text, nullable=True)
    thumbnail_path = Column(Text, nullable=True)

    title = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    hashtags = Column(Text, nullable=True)  # comma-separated

    status = Column(Enum(ShortStatus), default=ShortStatus.pending, nullable=False)
    youtube_video_id = Column(String(255), nullable=True, unique=True)
    youtube_url = Column(Text, nullable=True)
    uploaded_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="shorts")
    source_video = relationship("SourceVideo", back_populates="shorts")
    upload_history = relationship("UploadHistory", back_populates="short")


class UploadHistory(Base):
    __tablename__ = "upload_history"

    id = Column(Integer, primary_key=True, index=True)
    short_id = Column(Integer, ForeignKey("shorts.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    youtube_account_id = Column(
        Integer, ForeignKey("youtube_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )

    status = Column(String(50), nullable=False)  # success | failed | retrying
    youtube_video_id = Column(String(255), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    short = relationship("Short", back_populates="upload_history")
    user = relationship("User", back_populates="upload_history")
    youtube_account = relationship("YouTubeAccount", back_populates="upload_history")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    source_video_id = Column(Integer, ForeignKey("source_videos.id", ondelete="CASCADE"), nullable=False, index=True)

    status = Column(Enum(JobStatus), default=JobStatus.pending, nullable=False)
    progress = Column(Integer, default=0, nullable=False)  # 0-100
    total_clips = Column(Integer, default=0, nullable=False)
    completed_clips = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="jobs")
    source_video = relationship("SourceVideo", back_populates="jobs")


class AppSetting(Base):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String(100), nullable=False)
    value = Column(Text, nullable=True)

    user = relationship("User", back_populates="settings")

    __table_args__ = (
        # Ensure one setting per key per user
    )
