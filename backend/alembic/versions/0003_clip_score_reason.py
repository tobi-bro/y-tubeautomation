"""Add score and reason to clips.

Revision ID: 0003_clip_score_reason
Revises: 0002_phase2_transcript_clips
Create Date: 2026-12-01
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0003_clip_score_reason"
down_revision = "0002_phase2_transcript_clips"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    clip_cols = {c["name"] for c in inspector.get_columns("clips")}
    if "score" not in clip_cols:
        op.add_column("clips", sa.Column("score", sa.Integer(), nullable=False, server_default="50"))
    if "reason" not in clip_cols:
        op.add_column("clips", sa.Column("reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("clips", "reason")
    op.drop_column("clips", "score")
