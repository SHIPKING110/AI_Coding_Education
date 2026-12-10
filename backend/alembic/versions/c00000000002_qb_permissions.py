"""题库操作权限：上传/审核/发布/作业草稿/组卷/归档

Revision ID: c00000000002
Revises: c00000000001
Create Date: 2026-11-24
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.models.permission import TeacherPermission

revision: str = "c00000000002"
down_revision: str | None = "c00000000001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = (
    "question_bank_import",
    "question_bank_review",
    "question_bank_publish",
    "question_bank_assignment",
    "question_bank_blueprint",
    "question_bank_archive",
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    # 基线 a00000000000 把 teacher_permissions 留给 ORM create_all 建表，
    # 导致空库重放到本迁移时报 "relation teacher_permissions does not exist"。
    # 此处幂等补建：表不存在则按 ORM 模型完整建表（含全部题库列），
    # 表已存在则逐列补充缺失的题库权限列。
    if not inspector.has_table("teacher_permissions"):
        TeacherPermission.__table__.create(bind=bind, checkfirst=True)
    else:
        existing = {col["name"] for col in inspector.get_columns("teacher_permissions")}
        for name in _COLUMNS:
            if name not in existing:
                op.add_column(
                    "teacher_permissions",
                    sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.text("false")),
                )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = (
        {col["name"] for col in inspector.get_columns("teacher_permissions")}
        if inspector.has_table("teacher_permissions")
        else set()
    )
    for name in reversed(_COLUMNS):
        if name in existing:
            op.drop_column("teacher_permissions", name)
