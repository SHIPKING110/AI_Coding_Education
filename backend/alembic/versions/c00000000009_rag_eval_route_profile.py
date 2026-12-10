"""rag eval route profile

Revision ID: c00000000009
Revises: c00000000008
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "c00000000009"
down_revision = "c00000000008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [c["name"] for c in insp.get_columns("rag_eval_runs")]
    if "route_profile" in cols:
        return
    op.add_column(
        "rag_eval_runs",
        sa.Column("route_profile", sa.String(length=16), nullable=False, server_default="eval"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [c["name"] for c in insp.get_columns("rag_eval_runs")]
    if "route_profile" not in cols:
        return
    op.drop_column("rag_eval_runs", "route_profile")
