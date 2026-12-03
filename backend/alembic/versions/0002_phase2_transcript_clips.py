"""Phase 2: word-level timestamps, transcript fields, clip mode.

Revision ID: 0002_phase2_transcript_clips
Revises: 0001_initial_schema
Create Date: 2026-12-01
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0002_phase2_transcript_clips"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("word_timestamps"):
        op.create_table(
            "word_timestamps",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("source_video_id", sa.Integer(), nullable=False),
            sa.Column("word", sa.String(length=200), nullable=False),
            sa.Column("start_time", sa.Float(), nullable=False),
            sa.Column("end_time", sa.Float(), nullable=False),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("order_index", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["source_video_id"], ["source_videos.id"], ondelete="CASCADE"
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_word_timestamps_id"), "word_timestamps", ["id"], unique=False
        )
        op.create_index(
            op.f("ix_word_timestamps_source_video_id"),
            "word_timestamps",
            ["source_video_id"],
            unique=False,
        )

    sv_cols = {c["name"] for c in inspector.get_columns("source_videos")}
    if "transcript_text" not in sv_cols:
        op.add_column("source_videos", sa.Column("transcript_text", sa.Text(), nullable=True))
    if "transcript_language" not in sv_cols:
        op.add_column("source_videos", sa.Column("transcript_language", sa.String(length=20), nullable=True))
    if "transcribed_at" not in sv_cols:
        op.add_column("source_videos", sa.Column("transcribed_at", sa.DateTime(), nullable=True))

    proj_cols = {c["name"] for c in inspector.get_columns("projects")}
    if "clip_mode" not in proj_cols:
        op.add_column(
            "projects",
            sa.Column("clip_mode", sa.String(length=20), nullable=False, server_default="fixed"),
        )


def downgrade() -> None:
    op.drop_column("projects", "clip_mode")
    op.drop_column("source_videos", "transcribed_at")
    op.drop_column("source_videos", "transcript_language")
    op.drop_column("source_videos", "transcript_text")
    op.drop_index(op.f("ix_word_timestamps_source_video_id"), table_name="word_timestamps")
    op.drop_index(op.f("ix_word_timestamps_id"), table_name="word_timestamps")
    op.drop_table("word_timestamps")
