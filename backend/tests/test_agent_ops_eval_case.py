"""trace → 评测用例：权限、幂等去重、source=trace 落库。"""

import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.main import app

TEST_DB_NAME = "child_code_agent_ops_eval_case_test"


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
    c.test_session_factory = TestSession  # type: ignore[attr-defined]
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


def _create_eval_set(client) -> str:
    from sqlalchemy import select

    from app.models.rag_admin import AgentEvalSet
    from app.models.user import Role, User

    db = client.test_session_factory()
    try:
        admin = db.scalar(select(User).where(User.role == Role.ADMIN).limit(1))
        assert admin is not None
        eset = AgentEvalSet(
            owner_id=admin.id,
            created_by=admin.id,
            name=f"trace-cases-{uuid.uuid4().hex[:6]}",
            description="trace 沉淀测试",
            agent_scope="teacher",
        )
        db.add(eset)
        db.commit()
        db.refresh(eset)
        return str(eset.id)
    finally:
        db.close()


def test_run_to_eval_case_admin_only(client):
    teacher_h = _register(client, "teacher", "case-t")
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
    agent_ops.finish_run(run_id, status="ok", latency_ms=10)
    assert agent_ops.flush(3.0)

    payload = {"set_id": str(uuid.uuid4()), "query": "退费政策怎么规定"}
    # 教师无权限（router 级 admin 门禁），先于业务校验
    assert (
        client.post(f"/api/admin/agent-ops/runs/{run_id}/to-eval-case", json=payload, headers=teacher_h).status_code
        == 403
    )


def test_run_to_eval_case_idempotent_and_trace_source(client):
    admin_h = _register(client, "admin", "case-b")
    set_id = _create_eval_set(client)
    from app.models.rag_admin import AgentEvalCase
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
    agent_ops.finish_run(run_id, status="ok", latency_ms=10)
    assert agent_ops.flush(3.0)

    payload = {"set_id": set_id, "query": "退费政策怎么规定", "split": "regression"}

    # run 异步落库：先轮询 404 转 200
    deadline = time.time() + 5
    r = None
    while time.time() < deadline:
        r = client.post(f"/api/admin/agent-ops/runs/{run_id}/to-eval-case", json=payload, headers=admin_h)
        if r.status_code == 200:
            break
        assert r.status_code == 404, r.text
        time.sleep(0.1)
    assert r is not None and r.status_code == 200, r.text if r is not None else "no response"
    body = r.json()
    assert body["created"] is True

    # 同集同问（忽略大小写）幂等去重
    r2 = client.post(f"/api/admin/agent-ops/runs/{run_id}/to-eval-case", json=payload, headers=admin_h)
    assert r2.status_code == 200
    assert r2.json()["created"] is False
    assert r2.json()["case_id"] == body["case_id"]

    # 落库校验：source=trace、notes 含 run_id
    db = client.test_session_factory()
    try:
        case = db.get(AgentEvalCase, uuid.UUID(body["case_id"]))
        assert case is not None
        assert case.source == "trace"
        assert case.split == "regression"
        assert run_id in (case.notes or "")
        assert case.query == "退费政策怎么规定"
    finally:
        db.close()

    # 空 query 400
    bad = client.post(
        f"/api/admin/agent-ops/runs/{run_id}/to-eval-case",
        json={"set_id": set_id, "query": "   "},
        headers=admin_h,
    )
    assert bad.status_code == 400


def test_eval_coverage_and_gate_history(client):
    admin_h = _register(client, "admin", "gov-a")
    teacher_h = _register(client, "teacher", "gov-t")
    set_id = _create_eval_set(client)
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
    agent_ops.finish_run(run_id, status="ok", latency_ms=5)
    assert agent_ops.flush(3.0)

    payload = {"set_id": set_id, "query": "治理覆盖度专用查询"}
    deadline = time.time() + 5
    r = None
    while time.time() < deadline:
        r = client.post(f"/api/admin/agent-ops/runs/{run_id}/to-eval-case", json=payload, headers=admin_h)
        if r.status_code == 200:
            break
        assert r.status_code == 404, r.text
        time.sleep(0.1)
    assert r is not None and r.status_code == 200, r.text if r is not None else "no response"

    # G1 覆盖度：teacher 域出现 trace 沉淀用例，split=trace_ratio 一致
    cov = client.get("/api/admin/agent-ops/eval-coverage", headers=admin_h)
    assert cov.status_code == 200, cov.text
    items = cov.json()["items"]
    teacher = next((i for i in items if i["agent_scope"] == "teacher"), None)
    assert teacher is not None
    assert teacher["trace_cases"] >= 1
    assert teacher["cases"] >= teacher["trace_cases"]
    reg = next((s for s in teacher["splits"] if s["split"] == "regression"), None)
    assert reg is not None and reg["trace_cases"] >= 1

    # G3 闸门历史：管理员可读，教师 403（即使暂无用例也返回空 items）
    hist = client.get("/api/admin/agent-ops/eval-gate-history?weeks=4", headers=admin_h)
    assert hist.status_code == 200, hist.text
    assert isinstance(hist.json()["items"], list)
    assert (
        client.get("/api/admin/agent-ops/eval-gate-history", headers=teacher_h).status_code
        == 403
    )

    # run.gate 是 dict（{"gate": ...}），验证按状态聚合而非整列 GROUP BY（PG JSON 不支持）
    from app.models.rag_admin import AgentEvalRun

    db = client.test_session_factory()
    try:
        set_uuid = uuid.UUID(set_id)
        db.add_all(
            [
                AgentEvalRun(set_id=set_uuid, status="done", gate={"gate": "pass", "reasons": []}),
                AgentEvalRun(set_id=set_uuid, status="done", gate={"gate": "fail", "reasons": ["x"]}),
                AgentEvalRun(set_id=set_uuid, status="done", gate=None),
            ]
        )
        db.commit()
    finally:
        db.close()

    hist2 = client.get("/api/admin/agent-ops/eval-gate-history?weeks=4", headers=admin_h)
    assert hist2.status_code == 200, hist2.text
    by_state = {(i["agent_scope"], i["gate"]): i["runs"] for i in hist2.json()["items"]}
    assert by_state.get(("teacher", "pass")) == 1
    assert by_state.get(("teacher", "fail")) == 1
    assert by_state.get(("teacher", "pending")) == 1


def test_prompt_fingerprint_stable_and_scoped():
    """A3：评测运行指纹可复现；不同 agent 配置产生不同指纹。"""
    from app.services.agent_eval_runner import prompt_fingerprint

    first = prompt_fingerprint("assistant")
    second = prompt_fingerprint("assistant")
    assert first["fingerprint"] == second["fingerprint"]
    assert len(first["fingerprint"]) == 64
    assert len(first["system_sha"]) == 12
    assert first["tools"] >= 1
    assert prompt_fingerprint("class_parent_ppt")["fingerprint"] != first["fingerprint"]
