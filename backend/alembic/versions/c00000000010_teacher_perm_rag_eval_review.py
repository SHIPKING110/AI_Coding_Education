"""teacher permission rag_eval_review

Revision ID: c00000000010
Revises: c00000000009
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "c00000000010"
down_revision = "c00000000009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [c["name"] for c in insp.get_columns("teacher_permissions")]
    if "rag_eval_review" in cols:
        return
    # 人工复核校准最小权限（ADR-0037）：默认关闭，管理员按教师授权
    op.add_column(
        "teacher_permissions",
        sa.Column("rag_eval_review", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [c["name"] for c in insp.get_columns("teacher_permissions")]
    if "rag_eval_review" not in cols:
        return
    op.drop_column("teacher_permissions", "rag_eval_review")
