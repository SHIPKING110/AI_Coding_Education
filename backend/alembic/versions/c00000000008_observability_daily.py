"""observability daily snapshot

Revision ID: c00000000008
Revises: c00000000007
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "c00000000008"
down_revision = "c00000000007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "observability_daily" in insp.get_table_names():
        return
    op.create_table(
        "observability_daily",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("scope", sa.String(length=64), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=True),
        sa.Column("sampled_rate", sa.Float(), nullable=False),
        sa.Column("window_days", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("scope", "date", name="uq_observability_daily_scope_date"),
    )
    op.create_index("ix_observability_daily_date", "observability_daily", ["date"])
    op.create_index("ix_observability_daily_scope", "observability_daily", ["scope"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "observability_daily" not in insp.get_table_names():
        return
    op.drop_index("ix_observability_daily_scope", table_name="observability_daily")
    op.drop_index("ix_observability_daily_date", table_name="observability_daily")
    op.drop_table("observability_daily")
