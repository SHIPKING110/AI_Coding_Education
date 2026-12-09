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
