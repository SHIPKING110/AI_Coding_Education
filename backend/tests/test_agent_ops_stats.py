"""Agent 生产观测指标：纯函数口径 + stats 接口聚合落库验证。"""

import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.main import app
from app.services import observability

TEST_DB_NAME = "child_code_agent_obs_stats_test"


# ---------- 纯函数 ----------


def test_percent_edge_cases():
    assert observability.percent(1, 4) == 0.25
    assert observability.percent(0, 0) is None
    assert observability.percent(3, 0) is None


def test_percentile_edge_cases():
    assert observability.percentile([], 0.5) is None
    # 与 crud/agent_ops.stats 的最近秩口径一致
    assert observability.percentile([10, 20, 30], 0.50) == 10
    assert observability.percentile([10, 20, 30], 0.95) == 20


def test_classify_span_error_categories():
    assert observability.classify_span_error("ok", "") == "ok"
    assert observability.classify_span_error("error", "") == "other"
    assert observability.classify_span_error("error", "Read timeout after 30s") == "timeout"
    assert observability.classify_span_error("error", "连接超时") == "timeout"
    assert observability.classify_span_error("error", "HTTP 429 Too Many Requests") == "rate_limit"
    assert observability.classify_span_error("error", "502 Bad Gateway") == "provider_server"
    assert observability.classify_span_error("error", "ValueError: bad tool args") == "other"


def test_model_call_distribution_buckets():
    dist = observability.model_call_distribution([0, 1, 1, 2, 3, 7])
    assert dist == {"0": 1, "1": 2, "2": 1, "3+": 2}


def test_loop_summary_counts_runs_not_span_names():
    rows = [
        {"run_id": "r1", "span_type": "tool", "name": "sql_query"},
        {"run_id": "r1", "span_type": "tool", "name": "sql_query"},
        {"run_id": "r1", "span_type": "tool", "name": "sql_query"},
        {"run_id": "r2", "span_type": "tool", "name": "sql_query"},
        {"run_id": "r2", "span_type": "tool", "name": "sql_query"},
        {"run_id": "r2", "span_type": "tool", "name": "my_schedule_overview"},
        {"run_id": "r3", "span_type": "model", "name": "model.chat_stream"},
    ]
    out = observability.loop_summary(rows)
    assert out["tool_runs"] == 2
    assert out["runs_with_cycles"] == 1
    assert out["loop_rate"] == 0.5


def test_span_error_summary_rates():
    rows = [
        {"span_type": "model", "status": "ok", "error": ""},
        {"span_type": "model", "status": "error", "error": "Read timeout"},
        {"span_type": "tool", "status": "error", "error": "503 Service Unavailable"},
        {"span_type": "tool", "status": "ok", "error": ""},
        {"span_type": "rag", "status": "error", "error": "ignored"},  # RAG 不重复统计
    ]
    out = observability.span_error_summary(rows)
    assert out["span_total"] == 4
    assert out["span_failed"] == 2
    assert out["span_error_rate"] == 0.5
    assert out["model_error_rate"] == 0.5
    assert out["tool_error_rate"] == 0.5
    assert out["span_errors"]["timeout"] == 1
    assert out["span_errors"]["provider_server"] == 1


def test_tool_health_groups_and_sorts():
    rows = [
        {"span_type": "tool", "name": "sql_query", "status": "ok", "error": "", "latency_ms": 10},
        {"span_type": "tool", "name": "sql_query", "status": "ok", "error": "", "latency_ms": 20},
        {"span_type": "tool", "name": "sql_query", "status": "error", "error": "timeout", "latency_ms": 30},
        {"span_type": "tool", "name": "my_schedule_overview", "status": "ok", "error": "", "latency_ms": 5},
        {"span_type": "model", "name": "model.chat_stream", "status": "ok", "error": "", "latency_ms": 99},
    ]
    out = observability.tool_health(rows)
    assert [t["tool"] for t in out] == ["sql_query", "my_schedule_overview"]
    first = out[0]
    assert first["calls"] == 3
    assert first["errors"] == 1
    assert first["error_rate"] == 0.3333
    assert first["p50_ms"] == 10
    assert first["p95_ms"] == 20


def test_cost_efficiency_never_invents_zero():
    out = observability.cost_efficiency(
        total_runs=10, ok_runs=8, costed_runs=6, cost_total=1.2, tokens_in=1000, tokens_out=500
    )
    assert out["cost_coverage_rate"] == 0.6
    assert out["cost_per_success"] == 0.15
    assert out["tokens_per_success"] == 187
    assert out["output_input_ratio"] == 0.5

    none_out = observability.cost_efficiency(
        total_runs=0, ok_runs=0, costed_runs=0, cost_total=0.0, tokens_in=0, tokens_out=0
    )
    assert none_out["cost_coverage_rate"] is None
    assert none_out["cost_per_success"] is None
    assert none_out["tokens_per_success"] is None


def test_trace_meta_clamps_sample_rate():
    meta = observability.trace_meta(sample_rate=0.1, retention_days=30, window_days=7)
    assert meta["trace_sample_rate"] == 0.1
    assert meta["trace_sampled"] is True
    assert meta["trace_retention_days"] == 30
    assert meta["window_days"] == 7

    full = observability.trace_meta(sample_rate=2.0, retention_days=30, window_days=7)
    assert full["trace_sample_rate"] == 1.0
    assert full["trace_sampled"] is False


def test_reask_summary_only_counts_consecutive_user_pairs():
    rows = [
        {"conversation_id": "c1", "content": "退费政策是什么？"},
        {"conversation_id": "c1", "content": "退费政策是什么"},
        {"conversation_id": "c1", "content": "退费政策怎么规定"},
        {"conversation_id": "c2", "content": "退费政策是什么"},
    ]
    out = observability.reask_summary(rows)
    assert out["pairs"] == 2
    assert out["repeats"] == 1
    assert out["reask_rate"] == 0.5


def test_answer_quality_over_refusal_and_empty():
    rows = [
        {"needs_rag": False, "content": "抱歉，我无法回答这个问题"},
        {"needs_rag": False, "content": "你好，有什么可以帮你"},
        {"needs_rag": True, "content": "抱歉，知识库中没有找到"},
        {"needs_rag": False, "content": "   "},
    ]
    out = observability.answer_quality(rows, abstain_fn=lambda t: t.startswith("抱歉"))
    assert out["answered_runs"] == 4
    assert out["empty_answers"] == 1
    assert out["empty_answer_rate"] == 0.25
    assert out["no_rag_answers"] == 2
    assert out["over_refusal_cases"] == 1
    assert out["over_refusal_rate"] == 0.5


# ---------- stats 接口聚合 ----------


@pytest.fixture(scope="session")
def test_engine():
    from app.core.config import get_settings

    base_url = get_settings().DATABASE_URL.rsplit("/", 1)[0]
    admin_engine = create_engine(base_url + "/postgres", isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {TEST_DB_NAME}"))
    admin_engine.dispose()
    engine = create_engine(base_url + f"/{TEST_DB_NAME}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def client(test_engine):
    from app.api import deps
    from app.services import agent_ops, rag_trace

    TestSession = sessionmaker(bind=test_engine)
    agent_ops._SESSION_FACTORY = TestSession
    rag_trace._SESSION_FACTORY = TestSession
    agent_ops.flush(0.1)

    def override_get_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[deps.get_db] = override_get_db
    c = TestClient(app)
    yield c
    app.dependency_overrides.clear()


def _register(client, role: str, tag: str) -> dict:
    username = f"{tag}-{uuid.uuid4().hex[:8]}"
    client.post(
        "/api/auth/register",
        json={"role": role, "username": username, "password": "12345678a", "name": tag},
    )
    login = client.post("/api/auth/login", json={"username": username, "password": "12345678a"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_stats_includes_production_metrics(client):
    admin_h = _register(client, "admin", "obs-a")
    from app.services import agent_ops

    run_id = agent_ops.start_run(
        conversation_id=None,
        agent_id="assistant",
        user_id=None,
        intent="knowledge_qa",
        needs_rag=True,
        rag_decision="used",
        task_kind="rag_qa",
    )
    agent_ops.record_span(
        run_id=run_id,
        span_type="model",
        name="model.chat_stream",
        status="ok",
        model="deepseek",
        input_tokens=100,
        output_tokens=50,
    )
    agent_ops.record_span(
        run_id=run_id,
        span_type="tool",
        name="sql_query",
        status="error",
        error="Read timeout after 30s",
        latency_ms=30000,
    )
    agent_ops.finish_run(
        run_id,
        status="error",
        latency_ms=31000,
        model_calls=2,
        tool_calls=1,
        error_code="tool_timeout",
    )
    assert agent_ops.flush(3.0)

    deadline = time.time() + 5
    body = None
    while time.time() < deadline:
        r = client.get("/api/admin/agent-ops/stats", headers=admin_h)
        assert r.status_code == 200, r.text
        body = r.json()
        if body["total_runs"] >= 1 and body["tool_health"]:
            break
        time.sleep(0.1)
    assert body is not None and body["total_runs"] == 1

    # R1 错误分型
    assert body["error_breakdown"] == [{"code": "tool_timeout", "runs": 1}]
    # R2 模型调用次数分布
    assert body["model_calls_distribution"] == {"0": 0, "1": 0, "2": 1, "3+": 0}
    # R3 循环率（单次调用不构成循环）
    assert body["loop"]["tool_runs"] == 1
    assert body["loop"]["runs_with_cycles"] == 0
    # R5 工具健康度
    assert body["tool_health"][0]["tool"] == "sql_query"
    assert body["tool_health"][0]["error_rate"] == 1.0
    # R4 span 错误分型
    assert body["span_errors"]["span_errors"]["timeout"] == 1
    assert body["span_errors"]["span_error_rate"] == 0.5
    # R6/R7：没有已计价事件时覆盖率为 0、成本效率为 None（不臆造）
    assert body["efficiency"]["costed_runs"] == 0
    assert body["efficiency"]["cost_coverage_rate"] == 0.0
    assert body["efficiency"]["cost_per_success"] is None
    assert body["efficiency"]["tokens_per_success"] is None
    # R9 采样透明度
    assert body["trace_meta"]["window_days"] == 7
    assert body["trace_meta"]["trace_sample_rate"] == 1.0
    # Q2/Q4-lite：无助手消息/用户消息时分母为 0，不给臆造值
    assert body["answer_quality"]["answered_runs"] == 0
    assert body["answer_quality"]["empty_answer_rate"] is None
    assert body["reask"]["pairs"] == 0
    assert body["reask"]["reask_rate"] is None


# ---------- P5 业务采纳埋点：纯函数 ----------


def test_draft_adoption_categories():
    assert observability.draft_adoption(
        {"content": "完全一致的正文"}, {"content": "完全一致的正文"}
    )["category"] == "fully"

    assert observability.draft_adoption(
        {"content": "项目进度顺利，下周五前完成验收"}, {"content": "项目进度顺利，下周五前完成验收。"}
    )["category"] == "light"

    heavy = observability.draft_adoption(
        {"content": "这是一篇很长的文章，讲述了很多细节"}, {"content": "完全重写的内容，没有任何共同之处"}
    )
    assert heavy["category"] == "heavy"

    abandoned = observability.draft_adoption(
        {"content": "草稿正文"}, {"content": ""}
    )
    assert abandoned["category"] == "abandoned"

    # fields 白名单：只比较指定字段
    sel = observability.draft_adoption(
        {"evaluation": "一样", "topic": "改了"},
        {"evaluation": "一样", "topic": "改了别的"},
        fields=["evaluation"],
    )
    assert sel["category"] == "fully"
    assert sel["changed_fields"] == []
    sel2 = observability.draft_adoption(
        {"evaluation": "一样", "topic": "改了"},
        {"evaluation": "一样", "topic": "改了别的"},
        fields=["topic"],
    )
    assert sel2["category"] != "fully"
    assert sel2["changed_fields"] == ["topic"]


def test_adoption_summary_distribution():
    rows = [
        {"category": "fully", "changed_chars_ratio": 0.0},
        {"category": "light", "changed_chars_ratio": 0.1},
        {"category": "heavy", "changed_chars_ratio": 0.7},
        {"category": "abandoned", "changed_chars_ratio": 1.0},
        {"category": "unknown", "changed_chars_ratio": 0.3},  # 未知类型不计入分布
    ]
    out = observability.adoption_summary(rows)
    assert out["total"] == 4
    assert out["counts"] == {"fully": 1, "light": 1, "heavy": 1, "abandoned": 1}
    assert out["fully_rate"] == 0.25
    assert out["adopted_rate"] == 0.5
    assert out["avg_changed_chars_ratio"] == 0.42

    empty = observability.adoption_summary([])
    assert empty["total"] == 0
    assert empty["fully_rate"] is None
    assert empty["adopted_rate"] is None
    assert empty["avg_changed_chars_ratio"] is None


def test_notification_reach_windows():
    from datetime import UTC, datetime, timedelta

    base = datetime.now(UTC)
    rows = [
        {"type": "feedback_published", "created_at": base, "read_at": base + timedelta(hours=1)},   # 24h
        {"type": "feedback_published", "created_at": base, "read_at": base + timedelta(hours=26)}, # 72h 但非 24h
        {"type": "assignment_published", "created_at": base, "read_at": None},                     # 未读
        {"type": "order_confirmed", "created_at": base, "read_at": base + timedelta(hours=100)},   # 超过 72h
    ]
    out = observability.notification_reach(rows)
    assert out["total"] == 4
    assert out["read"] == 3
    assert out["read_rate"] == 0.75
    assert out["read_24h"] == 1
    assert out["read_24h_rate"] == 0.25
    assert out["read_72h"] == 2
    assert out["read_72h_rate"] == 0.5
    by_type = {t["type"]: t for t in out["by_type"]}
    assert by_type["feedback_published"]["total"] == 2
    assert by_type["feedback_published"]["read_rate"] == 1.0


def test_weekly_active_users_window_and_wow():
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    rows = [
        {"user_id": "u1", "created_at": now - timedelta(days=1)},   # 本周活跃
        {"user_id": "u2", "created_at": now - timedelta(days=2)},   # 本周活跃
        {"user_id": "u1", "created_at": now - timedelta(days=1)},   # 同一用户多条运行
        {"user_id": "u3", "created_at": now - timedelta(days=9)},   # 上周活跃
        {"user_id": None, "created_at": now - timedelta(days=1)},   # 匿名运行不计入用户
    ]
    out = observability.weekly_active_users(rows, now=now)
    assert out["users"] == 2
    assert out["runs"] == 4  # 4 条落在本周窗口（含匿名）
    assert out["runs_per_user"] == 2.0
    assert out["users_prev_week"] == 1
    assert out["wow_rate"] == 1.0

    empty = observability.weekly_active_users([], now=now)
    assert empty["users"] == 0
    assert empty["runs_per_user"] is None
    assert empty["wow_rate"] is None


# ---------- P5 业务采纳埋点：stats 接口聚合 ----------


@pytest.fixture()
def db(test_engine):
    from sqlalchemy.orm import sessionmaker

    TestSession = sessionmaker(bind=test_engine)
    return TestSession()


def test_stats_includes_business_adoption(client, db):
    """B1/B2/B4 统计应随 /api/admin/agent-ops/stats 一并返回。"""
    admin_h = _register(client, "admin", "obs-b1")
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from app.models.agent_trace import AgentRunTrace
    from app.models.audit import AuditLog
    from app.models.notification import Notification, NotificationType
    from app.models.user import User

    admin_user = db.scalar(select(User).where(User.username.like("obs-b1-%")))
    assert admin_user is not None

    # B1：已采纳发布 fully/light 及废弃 abandoned 各一条（冻结进审计快照）
    db.add_all([
        AuditLog(actor_id=admin_user.id, actor_name=admin_user.name, actor_role=admin_user.role,
                 action="ai_draft_adoption", target_type="feedback", target_id="f1",
                 after={"category": "fully", "changed_chars_ratio": 0.0}),
        AuditLog(actor_id=admin_user.id, actor_name=admin_user.name, actor_role=admin_user.role,
                 action="ai_draft_adoption", target_type="evaluation", target_id="e1",
                 after={"category": "light", "changed_chars_ratio": 0.1}),
        AuditLog(actor_id=admin_user.id, actor_name=admin_user.name, actor_role=admin_user.role,
                 action="ai_draft_adoption", target_type="feedback", target_id="f2",
                 after={"category": "abandoned", "changed_chars_ratio": 1.0}),
    ])
    # B2：通知，分别在 1h/26h/100h 后读及未读（24h / 72h 窗口口径）
    base = datetime.now(UTC)
    db.add_all([
        Notification(user_id=admin_user.id, type=NotificationType.FEEDBACK_PUBLISHED, title="x", content="x",
                     read_at=base + timedelta(hours=1), created_at=base),
        Notification(user_id=admin_user.id, type=NotificationType.FEEDBACK_PUBLISHED, title="x", content="x",
                     read_at=base + timedelta(hours=26), created_at=base),
        Notification(user_id=admin_user.id, type=NotificationType.ASSIGNMENT_PUBLISHED, title="x", content="x",
                     read_at=None, created_at=base),
        Notification(user_id=admin_user.id, type=NotificationType.ORDER_CONFIRMED, title="x", content="x",
                     read_at=base + timedelta(hours=100), created_at=base),
    ])
    # B4：本周窗口内 3 条运行（u1 x2、u2 x1；另含 1 条匿名），9 天前 1 条（上周不计入本周活跃）
    u1, u2, u3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    db.add_all([
        AgentRunTrace(run_id="b4-run-1", user_id=u1, intent="knowledge_qa", rag_decision="not_applicable",
                      task_kind="chat", status="ok", created_at=base - timedelta(days=1)),
        AgentRunTrace(run_id="b4-run-2", user_id=u1, intent="knowledge_qa", rag_decision="not_applicable",
                      task_kind="chat", status="ok", created_at=base - timedelta(days=2)),
        AgentRunTrace(run_id="b4-run-3", user_id=u2, intent="knowledge_qa", rag_decision="not_applicable",
                      task_kind="chat", status="ok", created_at=base - timedelta(days=3)),
        AgentRunTrace(run_id="b4-run-4", user_id=None, intent="knowledge_qa", rag_decision="not_applicable",
                      task_kind="chat", status="ok", created_at=base - timedelta(days=1)),
        AgentRunTrace(run_id="b4-run-5", user_id=u3, intent="knowledge_qa", rag_decision="not_applicable",
                      task_kind="chat", status="ok", created_at=base - timedelta(days=9)),
    ])
    db.commit()

    deadline = time.time() + 5
    body = None
    while time.time() < deadline:
        r = client.get("/api/admin/agent-ops/stats", headers=admin_h)
        assert r.status_code == 200, r.text
        body = r.json()
        if body.get("adoption", {}).get("total", 0) >= 3 and body.get("notification_reach", {}).get("total", 0) >= 4:
            break
        time.sleep(0.1)

    assert body is not None
    adoption = body["adoption"]
    assert adoption["total"] == 3
    assert adoption["counts"]["fully"] >= 1
    assert adoption["counts"]["light"] >= 1
    assert adoption["counts"]["abandoned"] >= 1
    assert adoption["adopted_rate"] == 0.6667

    reach = body["notification_reach"]
    assert reach["total"] == 4
    assert reach["read"] == 3
    assert reach["read_24h"] == 1
    assert reach["read_72h"] == 2
    by_type = {t["type"]: t for t in reach["by_type"]}
    assert by_type["feedback_published"]["total"] == 2
    assert by_type["feedback_published"]["read_rate"] == 1.0

    usage = body["usage_penetration"]
    assert usage["users"] == 2  # u1, u2；匿名不计入，u3 在窗口外
    assert usage["runs"] == 3  # 本窗口内 3 条有 user_id 的运行
    assert usage["runs_per_user"] == 1.5
    assert usage["users_prev_week"] == 0
    assert usage["wow_rate"] is None
