"""教师操作权限：管理员可按教师逐项开关；无记录视为默认值。

权限键（PERMISSION_KEYS），按模块分组：
- 学员管理：student_create（新增）、student_edit（编辑基本信息）、
  student_records（查看课时流水）、student_adjust（调课时）、
  student_refund（续费/退费）、student_stop（停课/恢复/跟进）、
  student_delete（删除归档）、class_unenroll（调整学员班级 / 退班）
- 班级管理：class_view（查看详情）、class_create（新建）、
  class_edit（编辑，仅本人所带，硬性规则）、class_delete（删除，仅本人所带空班，硬性规则）
- 教师管理：teacher_add（新增）、teacher_view（查看）、teacher_edit（编辑）、teacher_delete（删除）
- 排课与考勤：schedule_create（新建排课）
- 课时包：package_create（新建）、package_off（下架）
- 订单管理：并入 finance_revenue（创收统计），不再单独设键
- 导航可见：nav_students/nav_invitations/nav_classes/nav_teachers/nav_schedules/
  nav_packages/nav_feedbacks/nav_reports/nav_evaluations/nav_agents/
  nav_assignments/nav_finance/nav_settings
  （教师端侧边栏显隐；默认全部可见，保持现有行为）

硬性规则（即使权限全开也不突破）：
- 教师只能增删改「本人所带」的班级；
- 只有空班级（无在册学员）才能删除。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.database import Base
from app.models.user import User

# 权限键 → 中文说明（供管理端展示）
PERMISSION_KEYS: dict[str, str] = {
    "student_create": "学员管理-新增学员",
    "student_edit": "学员管理-编辑",
    "student_records": "学员管理-流水查看",
    "student_adjust": "学员管理-调课时",
    "student_refund": "学员管理-退费/续费",
    "student_stop": "学员管理-停课/跟进",
    "student_delete": "学员管理-删除",
    "class_unenroll": "班级管理-退班/调班",
    "class_view": "班级管理-查看详情",
    "class_create": "班级管理-新建班级",
    "class_edit": "班级管理-编辑班级（仅本人所带）",
    "class_delete": "班级管理-删除班级（仅本人所带空班）",
    "teacher_add": "教师管理-新增教师",
    "teacher_view": "教师管理-查看详情",
    "teacher_edit": "教师管理-编辑",
    "teacher_delete": "教师管理-删除",
    "schedule_create": "排课与考勤-查看与新建排课",
    "schedule_cancel": "排课与考勤-取消排课",
    "invitation_create": "招生邀约-新建邀约",
    "package_create": "课时包-新建课时包",
    "package_edit": "课时包-编辑",
    "package_off": "课时包-下架",
    "assignment_ai": "AI习题-AI出题",
    "assignment_create": "AI习题-新建作业",
    "agent_skill_import": "Agent工作台-导入ZIP技能包",
    "agent_doc_upload": "Agent工作台-上传知识库文档",
    "settings_manage": "设置-全部设置管理",
    "settings_tab_personalize": "设置-个性化设置（可见与操作）",
    "settings_tab_model": "设置-模型配置（可见与操作）",
    "settings_tab_business": "设置-业务功能设置（可见与操作）",
    "finance_view": "财务管理-可见",
    "finance_revenue": "财务管理-创收统计",
    "finance_records": "财务管理-课时流水",
    "finance_salary": "财务管理-薪资核算（仅看自己）",
    "finance_salary_all": "财务管理-薪资核算（看全员）",
    "service_reply": "教学服务-查看与回复家长会话",
    "rag_overview_view": "后台管理-总览-查看",
    "rag_assets_view": "后台管理-知识资产-查看",
    "rag_assets_reindex": "后台管理-知识资产-重建",
    "rag_assets_delete": "后台管理-知识资产-删除",
    "rag_assets_sweep": "后台管理-知识资产-清理僵尸向量",
    "rag_routes_view": "后台管理-路由测试-查看",
    "rag_routes_save": "后台管理-路由测试-保存",
    "rag_routes_test": "后台管理-路由测试-运行测试",
    "rag_eval_view": "后台管理-评测-查看",
    "rag_eval_set_create": "后台管理-评测-新建评测集",
    "rag_eval_case_add": "后台管理-评测-添加用例",
    "rag_eval_review": "后台管理-评测-人工复核校准（仅打分，不改集）",
    "rag_traces_view": "后台管理-检索追踪-查看",
    "rag_runs_view": "后台管理-任务监控-查看",
    "rag_sessions_view": "后台管理-会话观测-查看",
    "rag_parent_sessions_view": "后台管理-家长会话-查看",
    "rag_settings_view": "后台管理-设置-查看",
    "rag_settings_save": "后台管理-设置-保存配置",
    "question_bank_import": "AI习题-上传题库文档",
    "question_bank_review": "AI习题-全部通过审核",
    "question_bank_publish": "AI习题-发布题库",
    "question_bank_assignment": "AI习题-生成作业草稿",
    "question_bank_blueprint": "AI习题-组卷规则",
    "question_bank_archive": "AI习题-归档题库",
    "usage_view": "用量与成本-查看",
    "usage_price_create": "用量与成本-新增价格",
    "usage_budget_save": "用量与成本-保存预算",
    "usage_recon_upsert": "用量与成本-录入账单",

    "nav_invitations": "导航可见-招生邀约",
    "nav_classes": "导航可见-班级管理",
    "nav_teachers": "导航可见-教师管理",
    "nav_schedules": "导航可见-排课与考勤",
    "nav_packages": "导航可见-课时包管理",
    "nav_feedbacks": "导航可见-课后反馈",
    "nav_reports": "导航可见-报告·总结",
    "nav_evaluations": "导航可见-学员评估",
    "nav_agents": "导航可见-Agent工作台",
    "nav_assignments": "导航可见-AI习题",
    "nav_finance": "导航可见-财务管理",
    "nav_settings": "导航可见-设置",
    "nav_service": "导航可见-教学服务",
}

# 各键默认值（无记录时生效；默认 = 现有行为，避免升级后权限放大）
KEY_DEFAULTS: dict[str, bool] = {
    "student_create": True,
    "student_edit": True,
    "student_records": True,
    "student_adjust": True,
    "student_refund": True,
    "student_stop": True,
    "student_delete": False,
    "class_unenroll": True,
    "class_view": True,
    "class_create": True,
    "class_edit": True,
    "class_delete": True,
    "teacher_add": False,
    "teacher_view": True,
    "teacher_edit": False,
    "teacher_delete": False,
    "schedule_create": True,
    "schedule_cancel": False,
    "invitation_create": True,
    "package_create": False,
    "package_edit": False,
    "package_off": False,
    "assignment_ai": True,
    "assignment_create": True,
    "agent_skill_import": True,
    "agent_doc_upload": True,
    "settings_manage": False,
    "settings_tab_personalize": False,
    "settings_tab_model": False,
    "settings_tab_business": False,
    "finance_view": True,
    "finance_revenue": True,
    "finance_records": False,
    "finance_salary": False,
    "finance_salary_all": False,
    "service_reply": True,
    # 后台管理（RAG）细粒度权限：教师默认关闭（模块仅管理员/教务可见）
    "rag_overview_view": False,
    "rag_assets_view": False,
    "rag_assets_reindex": False,
    "rag_assets_delete": False,
    "rag_assets_sweep": False,
    "rag_routes_view": False,
    "rag_routes_save": False,
    "rag_routes_test": False,
    "rag_eval_view": False,
    "rag_eval_set_create": False,
    "rag_eval_case_add": False,
    "rag_eval_review": False,
    "rag_traces_view": False,
    "rag_runs_view": False,
    "rag_sessions_view": False,
    "rag_parent_sessions_view": False,
    "rag_settings_view": False,
    "rag_settings_save": False,
    "question_bank_import": False,
    "question_bank_review": False,
    "question_bank_publish": False,
    "question_bank_assignment": False,
    "question_bank_blueprint": False,
    "question_bank_archive": False,
    # 用量与成本细粒度权限
    "usage_view": False,
    "usage_price_create": False,
    "usage_budget_save": False,
    "usage_recon_upsert": False,
    "nav_students": True,
    "nav_invitations": True,
    "nav_classes": True,
    "nav_teachers": True,
    "nav_schedules": True,
    "nav_packages": True,
    "nav_feedbacks": True,
    "nav_reports": True,
    "nav_evaluations": True,
    "nav_agents": True,
    "nav_assignments": True,
    "nav_finance": True,
    "nav_settings": False,
    "nav_service": True,
}


class TeacherPermission(Base):
    __tablename__ = "teacher_permissions"

    teacher_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    student_create: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    student_edit: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    student_records: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    student_adjust: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    student_refund: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    student_stop: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    student_delete: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    class_unenroll: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    class_view: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    class_create: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    class_edit: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    class_delete: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    teacher_add: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    teacher_view: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    teacher_edit: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    teacher_delete: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    schedule_create: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    schedule_cancel: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    invitation_create: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    package_create: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    package_edit: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    package_off: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    assignment_ai: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    assignment_create: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    question_bank_import: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    question_bank_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    question_bank_publish: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    question_bank_assignment: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    question_bank_blueprint: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    question_bank_archive: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    agent_skill_import: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    agent_doc_upload: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    settings_manage: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    settings_tab_personalize: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    settings_tab_model: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    settings_tab_business: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    finance_view: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    finance_revenue: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    finance_records: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    finance_salary: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    finance_salary_all: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    nav_students: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_classes: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_teachers: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_schedules: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_packages: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_feedbacks: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_reports: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_evaluations: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_agents: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_assignments: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_invitations: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_finance: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    nav_settings: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    nav_service: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    service_reply: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # 后台管理（RAG）细粒度权限
    rag_overview_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_assets_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_assets_reindex: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_assets_delete: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_assets_sweep: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_routes_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_routes_save: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_routes_test: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_eval_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_eval_set_create: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_eval_case_add: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # 人工复核校准最小权限（ADR-0037）：可给教师仅开打分，不给建集/跑运行
    rag_eval_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_traces_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_runs_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_sessions_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_parent_sessions_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_settings_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    rag_settings_save: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # 用量与成本细粒度权限
    usage_view: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    usage_price_create: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    usage_budget_save: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    usage_recon_upsert: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def get_or_create(db: Session, teacher_id: uuid.UUID) -> TeacherPermission:
    row = db.get(TeacherPermission, teacher_id)
    if row is None:
        row = TeacherPermission(teacher_id=teacher_id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def effective(db: Session, user: User) -> dict[str, bool]:
    """某用户的生效权限：管理员/教务全开；教师按配置（无记录视为默认值）。"""
    if user.role != "teacher":
        return {k: True for k in PERMISSION_KEYS}
    row = db.get(TeacherPermission, user.id)
    if row is None:
        return dict(KEY_DEFAULTS)
    return {k: bool(getattr(row, k, KEY_DEFAULTS[k])) for k in PERMISSION_KEYS}


def check(db: Session, user: User, key: str) -> bool:
    return effective(db, user).get(key, False)


__all__ = [
    "KEY_DEFAULTS",
    "PERMISSION_KEYS",
    "TeacherPermission",
    "check",
    "effective",
    "get_or_create",
]
