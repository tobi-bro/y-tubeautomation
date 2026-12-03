"""Add scheduling fields to upload_records (Phase 4).

Revision ID: 0005_upload_scheduling
Revises: 0004_clip_ai_metadata
Create Date: 2026-12-01
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0005_upload_scheduling"
down_revision = "0004_clip_ai_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    ur_cols = {c["name"] for c in inspector.get_columns("upload_records")}
    if "scheduled_at" not in ur_cols:
        op.add_column("upload_records", sa.Column("scheduled_at", sa.DateTime(), nullable=True))
    if "recurrence_cron" not in ur_cols:
        op.add_column("upload_records", sa.Column("recurrence_cron", sa.String(length=100), nullable=True))
    if "next_scheduled_at" not in ur_cols:
        op.add_column("upload_records", sa.Column("next_scheduled_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("upload_records", "next_scheduled_at")
    op.drop_column("upload_records", "recurrence_cron")
    op.drop_column("upload_records", "scheduled_at")
