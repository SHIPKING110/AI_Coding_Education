"""agent eval run release candidate

Revision ID: c00000000012
Revises: c00000000011
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "c00000000012"
down_revision = "c00000000011"
branch_labels = None
depends_on = None

_INDEX_NAME = "ix_agent_eval_runs_release_candidate"


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    # agent_eval_* 表由应用启动期 create_all 建表（不在早期 alembic 链内）；
    # 表不存在时跳过——首次建表会带上模型里的 release_candidate 列。
    if "agent_eval_runs" not in insp.get_table_names():
        return
    cols = [c["name"] for c in insp.get_columns("agent_eval_runs")]
    if "release_candidate" not in cols:
        # 发行候选标记（ADR-0037 对齐 Agent 侧）：发布闸门与人工复核的对象，同集至多一个由业务层保证
        op.add_column(
            "agent_eval_runs",
            sa.Column("release_candidate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        )
    indexes = [ix["name"] for ix in sa.inspect(bind).get_indexes("agent_eval_runs")]
    if _INDEX_NAME not in indexes:
        op.create_index(_INDEX_NAME, "agent_eval_runs", ["release_candidate"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "agent_eval_runs" not in insp.get_table_names():
        return
    cols = [c["name"] for c in insp.get_columns("agent_eval_runs")]
    if "release_candidate" not in cols:
        return
    indexes = [ix["name"] for ix in sa.inspect(bind).get_indexes("agent_eval_runs")]
    if _INDEX_NAME in indexes:
        op.drop_index(_INDEX_NAME, table_name="agent_eval_runs")
    op.drop_column("agent_eval_runs", "release_candidate")
