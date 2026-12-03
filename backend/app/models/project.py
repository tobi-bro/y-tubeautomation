"""Project and source-type models."""

from typing import List, Optional

import enum

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class SourceType(str, enum.Enum):
    youtube = "youtube"
    upload = "upload"


class ProjectStatus(str, enum.Enum):
    importing = "importing"
    imported = "imported"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    source_type: Mapped[SourceType] = mapped_column(Enum(SourceType), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[ProjectStatus] = mapped_column(
        Enum(ProjectStatus), default=ProjectStatus.importing, nullable=False
    )
    clip_mode: Mapped[str] = mapped_column(String(20), default="fixed", nullable=False)

    user: Mapped["User"] = relationship(back_populates="projects")
    source_video: Mapped[Optional["SourceVideo"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        uselist=False,
    )
    clips: Mapped[List["Clip"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    jobs: Mapped[List["Job"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
