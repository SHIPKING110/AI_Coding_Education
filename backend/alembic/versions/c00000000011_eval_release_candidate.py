"""eval run release candidate

Revision ID: c00000000011
Revises: c00000000010
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "c00000000011"
down_revision = "c00000000010"
branch_labels = None
depends_on = None

_INDEX_NAME = "ix_rag_eval_runs_release_candidate"


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [c["name"] for c in insp.get_columns("rag_eval_runs")]
    if "release_candidate" not in cols:
        # 发行候选标记（ADR-0037）：人工复核与发布闸门的对象，同集至多一个由业务层保证
        op.add_column(
            "rag_eval_runs",
            sa.Column("release_candidate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        )
    indexes = [ix["name"] for ix in sa.inspect(bind).get_indexes("rag_eval_runs")]
    if _INDEX_NAME not in indexes:
        op.create_index(_INDEX_NAME, "rag_eval_runs", ["release_candidate"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [c["name"] for c in insp.get_columns("rag_eval_runs")]
    if "release_candidate" not in cols:
        return
    indexes = [ix["name"] for ix in sa.inspect(bind).get_indexes("rag_eval_runs")]
    if _INDEX_NAME in indexes:
        op.drop_index(_INDEX_NAME, table_name="rag_eval_runs")
    op.drop_column("rag_eval_runs", "release_candidate")
