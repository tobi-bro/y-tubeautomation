"""Add AI metadata fields to clips (Phase 3).

Revision ID: 0004_clip_ai_metadata
Revises: 0003_clip_score_reason
Create Date: 2026-12-01
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0004_clip_ai_metadata"
down_revision = "0003_clip_score_reason"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    clip_cols = {c["name"] for c in inspector.get_columns("clips")}
    if "title_options" not in clip_cols:
        op.add_column("clips", sa.Column("title_options", sa.Text(), nullable=True))
    if "thumbnail_frame_seconds" not in clip_cols:
        op.add_column("clips", sa.Column("thumbnail_frame_seconds", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("clips", "thumbnail_frame_seconds")
    op.drop_column("clips", "title_options")
