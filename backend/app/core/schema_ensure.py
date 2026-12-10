"""存量库轻量自迁移（无 alembic 时期的过渡方案，幂等）：

- 新表：campuses / subjects / revenue_ledger / finance_settings（create_all 已覆盖新建库）
- 存量表补列/改型：students.lesson_balance、lesson_records.delta/balance_after 改数值型；
  lesson_packages 加 subject_id/tag/sale_start/sale_end/published_at；
  orders 加 expires_at；teacher_permissions 加 settings_manage/finance_view 及 nav_* 导航可见键。

M-B（ADR-0029）之后由 alembic 基线接管；`SCHEMA_ENSURE_MODE=verify` 时只读校验不落 DDL。
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def verify_business_schema(engine: Engine) -> list[str]:
    """只读校验：模型与库内 schema 的差异（不执行任何 DDL）。

    返回差异清单（空列表=一致）；调用方负责告警。校验口径：
    - 模型里的表在库中缺失；
    - 模型里的列在对应表中缺失。
    """
    from app.core.database import Base

    issues: list[str] = []
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    for table_name, table in Base.metadata.tables.items():
        if table_name not in existing_tables:
            issues.append(f"缺表：{table_name}")
            continue
        db_cols = {c["name"] for c in insp.get_columns(table_name)}
        missing = [c.name for c in table.columns if c.name not in db_cols]
        if missing:
            issues.append(f"{table_name} 缺列：{', '.join(missing)}")
    return issues


def _cols(engine: Engine, table: str) -> set[str]:
    with engine.connect() as conn:
        return {c["name"] for c in inspect(conn).get_columns(table)}


def _col_type(engine: Engine, table: str, col: str) -> str:
    with engine.connect() as conn:
        for c in inspect(conn).get_columns(table):
            if c["name"] == col:
                return str(c["type"]).upper()
    return ""


def ensure_business_schema(engine: Engine) -> None:
    from app.core.database import Base

    # 全量建表（已存在的跳过；按外键拓扑排序，空库也不会因建表顺序报错）
    Base.metadata.create_all(engine, checkfirst=True)

    stmts: list[str] = []

    def addcol(table: str, ddl: str, col: str) -> None:
        if col not in _cols(engine, table):
            stmts.append(f"ALTER TABLE {table} ADD COLUMN {ddl}")

    # 课时包扩展
    addcol("lesson_packages", "subject_id UUID REFERENCES subjects(id)", "subject_id")
    addcol("lesson_packages", "tag VARCHAR(16) NOT NULL DEFAULT 'regular'", "tag")
    addcol("lesson_packages", "sale_start TIMESTAMPTZ", "sale_start")
    addcol("lesson_packages", "sale_end TIMESTAMPTZ", "sale_end")
    addcol("lesson_packages", "published_at TIMESTAMPTZ", "published_at")
    # 订单过期
    addcol("orders", "expires_at TIMESTAMPTZ", "expires_at")
    # 透支上限（欠费继续上课）
    addcol("finance_settings", "overdraft_max NUMERIC(6,1) DEFAULT 10", "overdraft_max")
    # 欠费消耗标记（计入创收但挂应收）
    addcol("revenue_ledger", "is_overdraft BOOLEAN DEFAULT FALSE", "is_overdraft")
    # AI 费用预算（用量与成本仪表盘）
    addcol("system_settings", "llm_monthly_budget DOUBLE PRECISION DEFAULT 0", "llm_monthly_budget")
    addcol(
        "system_settings",
        "llm_budget_alert_ratio DOUBLE PRECISION DEFAULT 0.8",
        "llm_budget_alert_ratio",
    )
    # 排课班级可空（体验课可排教师空余时段不绑班级）
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE schedules ALTER COLUMN class_id DROP NOT NULL"))
    # 课时流水计价（人工调整带单价入账本）
    addcol("lesson_records", "unit_price NUMERIC(10,4)", "unit_price")
    addcol("lesson_records", "amount NUMERIC(10,2)", "amount")
    # 体验域：学员体验标记/生源 + 邀约记录 + 排课/考勤体验标记
    addcol("students", "gender VARCHAR(8) DEFAULT ''", "gender")
    addcol("students", "trial_status VARCHAR(16) DEFAULT 'none'", "trial_status")
    addcol("students", "source VARCHAR(16) DEFAULT 'normal'", "source")
    addcol("students", "referrer VARCHAR(64)", "referrer")
    addcol("schedules", "is_trial BOOLEAN DEFAULT FALSE", "is_trial")
    addcol("attendances", "is_trial BOOLEAN DEFAULT FALSE", "is_trial")
    # 职务基本工资 + 教师级别/基本工资
    addcol("job_titles", "base_salary NUMERIC(10,2) NOT NULL DEFAULT 0", "base_salary")
    addcol("users", "teacher_level_id VARCHAR(64)", "teacher_level_id")
    addcol("users", "teacher_level_name VARCHAR(64)", "teacher_level_name")
    addcol("users", "base_salary NUMERIC(10,2)", "base_salary")
    # 强制改密标记（管理员代建账号/重置密码后为 TRUE）
    addcol("users", "must_change_password BOOLEAN NOT NULL DEFAULT FALSE", "must_change_password")
    # 教师权限新键
    addcol(
        "teacher_permissions",
        "settings_manage BOOLEAN NOT NULL DEFAULT FALSE",
        "settings_manage",
    )
    addcol(
        "teacher_permissions",
        "finance_view BOOLEAN NOT NULL DEFAULT FALSE",
        "finance_view",
    )
    # 教师端导航可见开关（默认全开，保持现有行为）
    for _nav_col in (
        "nav_students",
        "nav_invitations",
        "nav_classes",
        "nav_teachers",
        "nav_schedules",
        "nav_packages",
        "nav_feedbacks",
        "nav_reports",
        "nav_evaluations",
        "nav_agents",
        "nav_assignments",
    ):
        addcol(
            "teacher_permissions",
            f"{_nav_col} BOOLEAN NOT NULL DEFAULT TRUE",
            _nav_col,
        )
    # Agent 扩展表补列（后加字段，存量库幂等补齐）
    addcol("agent_skills", "files JSON DEFAULT '[]'", "files")
    addcol("custom_agents", "mcp_ids JSON DEFAULT '[]'", "mcp_ids")
    addcol("custom_agents", "skill_ids JSON DEFAULT '[]'", "skill_ids")
    # 敏感模块导航（默认关闭，需管理员显式授予）
    for _nav_col in ("nav_finance", "nav_settings"):
        addcol(
            "teacher_permissions",
            f"{_nav_col} BOOLEAN NOT NULL DEFAULT FALSE",
            _nav_col,
        )
    # 后台管理（RAG）细粒度权限（默认关闭）
    for _rag_col in (
        "rag_overview_view", "rag_assets_view", "rag_assets_reindex", "rag_assets_delete",
        "rag_assets_sweep", "rag_routes_view", "rag_routes_save", "rag_routes_test",
        "rag_eval_view", "rag_eval_set_create", "rag_eval_case_add", "rag_traces_view",
        "rag_runs_view", "rag_sessions_view", "rag_parent_sessions_view",
        "rag_settings_view", "rag_settings_save",
    ):
        addcol("teacher_permissions", f"{_rag_col} BOOLEAN NOT NULL DEFAULT FALSE", _rag_col)
    # 评测运行进度（后加字段，存量库幂等补齐）
    addcol("rag_eval_runs", "total_cases INTEGER NOT NULL DEFAULT 0", "total_cases")
    addcol("rag_eval_runs", "processed_cases INTEGER NOT NULL DEFAULT 0", "processed_cases")
    addcol("rag_eval_runs", "stage VARCHAR(32) NOT NULL DEFAULT 'pending'", "stage")
    addcol("rag_eval_runs", "progress INTEGER NOT NULL DEFAULT 0", "progress")
    addcol("rag_eval_runs", "eval_snapshot JSON", "eval_snapshot")
    addcol("rag_eval_runs", "retrieval_mode VARCHAR(16) NOT NULL DEFAULT 'auto'", "retrieval_mode")
    addcol("rag_eval_runs", "parent_mode BOOLEAN NOT NULL DEFAULT FALSE", "parent_mode")
    addcol("rag_eval_cases", "answerability VARCHAR(16) NOT NULL DEFAULT 'unlabeled'", "answerability")
    addcol("rag_eval_cases", "split VARCHAR(16) NOT NULL DEFAULT 'regression'", "split")
    addcol("rag_eval_cases", "business_criticality VARCHAR(16) NOT NULL DEFAULT 'normal'", "business_criticality")
    addcol("rag_eval_results", "human_score INTEGER", "human_score")
    addcol("rag_eval_results", "human_judge VARCHAR(64)", "human_judge")
    addcol("rag_eval_results", "human_at TIMESTAMPTZ", "human_at")
    addcol("rag_eval_results", "human_reason TEXT", "human_reason")
    # Agent 行为评测：评测驱动的对话标记 eval，列表按来源隔离
    addcol("agent_conversations", "source VARCHAR(16) NOT NULL DEFAULT 'chat'", "source")
    # Agent 评测运行发行候选（ADR-0037 对齐；表可能尚未创建，由 create_all 建表时带上该列）
    if "agent_eval_runs" in inspect(engine).get_table_names():
        addcol("agent_eval_runs", "release_candidate BOOLEAN NOT NULL DEFAULT FALSE", "release_candidate")
    # 用量与成本细粒度权限（默认关闭）
    for _usage_col in ("usage_view", "usage_price_create", "usage_budget_save", "usage_recon_upsert"):
        addcol("teacher_permissions", f"{_usage_col} BOOLEAN NOT NULL DEFAULT FALSE", _usage_col)
    # 题库操作细粒度权限，存量库按权限默认值放行，后续可由管理员逐项收紧
    for _qb_col in (
        "question_bank_import",
        "question_bank_review",
        "question_bank_publish",
        "question_bank_assignment",
        "question_bank_blueprint",
        "question_bank_archive",
    ):
        addcol("teacher_permissions", f"{_qb_col} BOOLEAN NOT NULL DEFAULT FALSE", _qb_col)
    addcol("question_bank_sets", "exam_month VARCHAR(7)", "exam_month")
    # 整数余额 → 数值（支持半课时），仅当还是 INTEGER 时执行
    if _col_type(engine, "students", "lesson_balance").startswith("INTEGER"):
        stmts.append(
            "ALTER TABLE students ALTER COLUMN lesson_balance "
            "TYPE NUMERIC(10,1) USING lesson_balance::numeric"
        )
    if _col_type(engine, "lesson_records", "delta").startswith("INTEGER"):
        stmts.append(
            "ALTER TABLE lesson_records ALTER COLUMN delta "
            "TYPE NUMERIC(10,1) USING delta::numeric"
        )
    if _col_type(engine, "lesson_records", "balance_after").startswith("INTEGER"):
        stmts.append(
            "ALTER TABLE lesson_records ALTER COLUMN balance_after "
            "TYPE NUMERIC(10,1) USING balance_after::numeric"
        )

    if stmts:
        with engine.begin() as conn:
            for sql in stmts:
                conn.execute(text(sql))

    # 默认教师级别 + 提成规则种子（幂等）
    with engine.begin() as conn:
        if "teacher_levels" in inspect(conn).get_table_names():
            n = conn.execute(text("SELECT COUNT(*) FROM teacher_levels")).scalar() or 0
            if n == 0:
                conn.execute(
                    text(
                        "INSERT INTO teacher_levels (id, name, ratio, active, sort) VALUES "
                        "(:a,'P1',0.10,true,1),(:b,'P2',0.15,true,2),(:c,'P3',0.20,true,3)"
                    ),
                    {
                        k: str(__import__("uuid").uuid4())
                        for k in "abc"
                    },
                )
        if "commission_rules" in inspect(conn).get_table_names():
            n = conn.execute(text("SELECT COUNT(*) FROM commission_rules")).scalar() or 0
            if n == 0:
                conn.execute(
                    text(
                        "INSERT INTO commission_rules (id, key, label, amount, unit, active) VALUES "
                        "(:a,'invite','电话意向人头奖',5,'元/人',true),"
                        "(:b,'trial','邀约到场体验课提成',30,'元/人',true),"
                        "(:c,'convert','体验课转化报名提成',100,'元/单',true),"
                        "(:d,'renew','续费提成',80,'元/单',true),"
                        "(:e,'refer','口碑转介绍奖',50,'元/人',true),"
                        "(:f,'trial_lesson','体验课课时提成',20,'元/人',true)"
                    ),
                    {k: str(__import__("uuid").uuid4()) for k in "abcdef"},
                )
