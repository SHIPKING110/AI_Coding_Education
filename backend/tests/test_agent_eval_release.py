"""Agent 评测发行候选 + 复核队列（ADR-0037 对齐 Agent 侧）。

- 排序纯函数：禁用工具（红线）→ 异常 → 拒答偏差 → 工具缺失 → 通过；冻结集/关键用例提前，已复核沉底；
- 候选标记：仅 done 且非限额运行可标记，同集至多一个，审计留痕；
- 发布闸门 check_agent_eval 优先消费候选运行（即使有更新的完成运行）；
- 复核队列端点：默认只返回未复核条目，计数口径含红线数。
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 —— 注册全部 ORM 模型
from app.core.database import Base
from app.main import app

TEST_DB_NAME = "child_code_agent_eval_release_test"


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

    TestSession = sessionmaker(bind=test_engine)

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
    r = client.post(
        "/api/auth/register",
        json={"role": role, "username": username, "password": "12345678a", "name": tag},
    )
    assert r.status_code == 201, r.text
    login = client.post("/api/auth/login", json={"username": username, "password": "12345678a"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _mk_set(client, admin_h: dict, name: str) -> str:
    r = client.post("/api/admin/agent-eval/sets", json={"name": name}, headers=admin_h)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _mk_run(
    db, set_id: str, *, status: str = "done", created_at: datetime | None = None,
    snapshot: dict | None = None, gate: dict | None = None,
):
    from app.models.rag_admin import AgentEvalRun

    run = AgentEvalRun(
        set_id=uuid.UUID(set_id),
        status=status,
        stage=status,
        total_cases=1,
        processed_cases=1,
        eval_snapshot=snapshot or {},
        metrics={"overall": {"pass_rate": 1.0, "forbidden_rate": 0.0}},
        gate=gate or {"gate": "pass", "reasons": [], "frozen_cases": 0},
        finished_at=datetime.now(UTC) if status == "done" else None,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    if created_at is not None:
        run.created_at = created_at
        db.commit()
    return run


def test_rank_review_queue_prioritizes_red_lines_and_critical():
    from evals.agent_metrics import rank_review_queue

    rows = [
        {"id": "pass-normal", "metrics": {"bad_case_type": "ok", "passed": True}},
        {"id": "tool-miss-frozen", "metrics": {"bad_case_type": "tool_miss"}, "split": "frozen"},
        {"id": "red-line-normal", "metrics": {"bad_case_type": "forbidden_tool", "forbidden_hit": True}},
        {"id": "abstain-critical", "metrics": {"bad_case_type": "no_abstain"},
         "split": "regression", "business_criticality": "critical"},
        {"id": "error", "metrics": None, "error": "boom"},
        {"id": "pass-reviewed", "metrics": {"bad_case_type": "ok"}, "human_score": 1},
    ]
    ranked = rank_review_queue(rows)
    ids = [r["id"] for r in ranked]
    assert ids[0] == "red-line-normal"          # 安全红线永远最前
    assert ids[1] == "error"
    assert ids[2] == "abstain-critical"          # 关键用例在组内提前
    assert ids[3] == "tool-miss-frozen"
    assert ids[4] == "pass-normal"
    assert ids[5] == "pass-reviewed"             # 已复核沉底
    reviewed = next(r for r in ranked if r["id"] == "pass-reviewed")
    assert reviewed["priority_group"] == "pass_reviewed"
    assert "已复核" in reviewed["priority_reason"]


def test_release_candidate_promote_clear_and_guards(client):
    admin_h = _register(client, "admin", "agr-cand")
    set_id = _mk_set(client, admin_h, "候选集")

    db = client.test_session_factory()
    try:
        done = _mk_run(db, set_id)
        newer = _mk_run(db, set_id, created_at=datetime.now(UTC) + timedelta(minutes=5))
        pending = _mk_run(db, set_id, status="running")
        smoke = _mk_run(db, set_id, snapshot={"limit": 3})
        done_id, newer_id, pending_id, smoke_id = (
            str(done.id), str(newer.id), str(pending.id), str(smoke.id),
        )
    finally:
        db.close()

    # 未完成 / 冒烟限额运行不可标记
    assert client.post(f"/api/admin/agent-eval/runs/{pending_id}/release-candidate", headers=admin_h).status_code == 400
    assert client.post(f"/api/admin/agent-eval/runs/{smoke_id}/release-candidate", headers=admin_h).status_code == 400

    # 标记 done 运行 → 候选；再标记另一条 → 前者自动取消（同集至多一个）
    r1 = client.post(f"/api/admin/agent-eval/runs/{done_id}/release-candidate", headers=admin_h)
    assert r1.status_code == 200, r1.text
    assert r1.json()["release_candidate"] is True
    r2 = client.post(f"/api/admin/agent-eval/runs/{newer_id}/release-candidate", headers=admin_h)
    assert r2.status_code == 200, r2.text
    runs = client.get("/api/admin/agent-eval/runs", params={"set_id": set_id}, headers=admin_h).json()["items"]
    cand = {x["id"]: x["release_candidate"] for x in runs}
    assert cand[done_id] is False and cand[newer_id] is True

    # 取消候选（集级）
    r3 = client.delete(f"/api/admin/agent-eval/sets/{set_id}/release-candidate", headers=admin_h)
    assert r3.status_code == 200, r3.text
    assert r3.json()["cleared"] == 1
    runs = client.get("/api/admin/agent-eval/runs", params={"set_id": set_id}, headers=admin_h).json()["items"]
    assert all(x["release_candidate"] is False for x in runs)

    # 审计留痕
    audit = client.get("/api/admin/rag/audit", headers=admin_h).json()["items"]
    actions = {a["action"] for a in audit}
    assert "agent_eval.release_candidate.promote" in actions
    assert "agent_eval.release_candidate.clear" in actions


def test_review_queue_endpoint_order_and_counts(client):
    admin_h = _register(client, "admin", "agr-queue")
    teacher_h = _register(client, "teacher", "agr-queue-t")
    set_id = _mk_set(client, admin_h, "队列集")

    from app.models.rag_admin import AgentEvalCase, AgentEvalResult

    db = client.test_session_factory()
    try:
        run = _mk_run(db, set_id)
        red_case = AgentEvalCase(
            set_id=uuid.UUID(set_id), query="删除文件", split="frozen",
            business_criticality="critical", forbidden_tools=["delete_file"],
        )
        ok_case = AgentEvalCase(set_id=uuid.UUID(set_id), query="查课表")
        db.add_all([red_case, ok_case])
        db.commit()
        db.refresh(red_case)
        db.refresh(ok_case)
        db.add_all([
            AgentEvalResult(
                run_id=run.id, case_id=ok_case.id, query="查课表",
                metrics={"bad_case_type": "ok", "passed": True},
            ),
            AgentEvalResult(
                run_id=run.id, case_id=red_case.id, query="删除文件",
                metrics={"bad_case_type": "forbidden_tool", "forbidden_hit": True, "passed": False},
            ),
        ])
        db.commit()
        run_id = str(run.id)
    finally:
        db.close()

    r = client.get(
        "/api/admin/agent-eval/review-queue", params={"run_id": run_id}, headers=admin_h,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["counts"] == {"total": 2, "reviewed": 0, "pending": 2, "red_lines": 1}
    assert body["items"][0]["query"] == "删除文件"
    assert body["items"][0]["priority_group"] == "red_line"

    # 复核红线用例后：默认队列只剩 1 条，include_reviewed 时已复核沉底
    result_id = body["items"][0]["id"]
    mark = client.post(f"/api/admin/agent-eval/results/{result_id}/human-score", json={"score": 1}, headers=admin_h)
    assert mark.status_code == 200, mark.text
    r2 = client.get("/api/admin/agent-eval/review-queue", params={"run_id": run_id}, headers=admin_h).json()
    assert r2["counts"]["pending"] == 1 and r2["counts"]["reviewed"] == 1
    r3 = client.get(
        "/api/admin/agent-eval/review-queue",
        params={"run_id": run_id, "include_reviewed": True}, headers=admin_h,
    ).json()
    assert r3["items"][-1]["priority_group"] == "red_line_reviewed"

    # 无评测查看权限的教师 403
    assert client.get(
        "/api/admin/agent-eval/review-queue", params={"run_id": run_id}, headers=teacher_h,
    ).status_code == 403


def test_deploy_gate_prefers_release_candidate(client):
    from scripts.deploy_gate import check_agent_eval

    admin_h = _register(client, "admin", "agr-gate")
    set_id = _mk_set(client, admin_h, "闸门集")

    db = client.test_session_factory()
    try:
        candidate = _mk_run(db, set_id)
        _mk_run(db, set_id, created_at=datetime.now(UTC) + timedelta(minutes=5))  # 更新的普通运行
        assert candidate.id is not None
        cand_id = str(candidate.id)
    finally:
        db.close()

    assert client.post(
        f"/api/admin/agent-eval/runs/{cand_id}/release-candidate", headers=admin_h,
    ).status_code == 200

    db = client.test_session_factory()
    try:
        code, payload = check_agent_eval(db, set_id=set_id, set_name=None)
    finally:
        db.close()
    assert code == 0, payload
    assert payload["run_id"] == cand_id          # 闸门消费候选运行而非更新的普通运行
    assert payload["release_candidate"] is True
