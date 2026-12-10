"""add rag_eval_runs.is_baseline

Revision ID: c00000000007
Revises: c00000000006
Create Date: 2026-12-02
"""

import sqlalchemy as sa

from alembic import op

revision: str = "c00000000007"
down_revision: str | None = "c00000000006"
branch_labels = None
depends_on = None


def _columns(bind) -> set[str]:
    return {c["name"] for c in sa.inspect(bind).get_columns("rag_eval_runs")}


def _indexes(bind) -> set[str]:
    return {i["name"] for i in sa.inspect(bind).get_indexes("rag_eval_runs")}


def upgrade() -> None:
    bind = op.get_bind()
    if "is_baseline" not in _columns(bind):
        op.add_column(
            "rag_eval_runs",
            sa.Column("is_baseline", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    if "ix_rag_eval_runs_is_baseline" not in _indexes(bind):
        op.create_index(
            op.f("ix_rag_eval_runs_is_baseline"),
            "rag_eval_runs",
            ["is_baseline"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "ix_rag_eval_runs_is_baseline" in _indexes(bind):
        op.drop_index(op.f("ix_rag_eval_runs_is_baseline"), table_name="rag_eval_runs")
    if "is_baseline" in _columns(bind):
        op.drop_column("rag_eval_runs", "is_baseline")
