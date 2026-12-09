"""观测快照：调度延时、幂等 upsert、趋势接口。"""

import time
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.main import app

TEST_DB_NAME = "child_code_obs_snapshot_test"


def test_next_run_delay_same_day_and_cross_day():
    from scripts.observability_snapshot import next_run_delay

    now = datetime(2026, 12, 9, 10, 0, 0)
    assert next_run_delay(now, "10:30") == 1800
    # 已过时刻 → 顺延到次日
    assert next_run_delay(now, "09:00") == 23 * 3600
    assert next_run_delay(now, "00:05") == 14 * 3600 + 5 * 60
    # 非法/缺省段按默认处理
    assert next_run_delay(now, "") == 14 * 3600 + 5 * 60
    assert next_run_delay(now, "11") == 3600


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


def test_snapshot_idempotent_and_trend_endpoint(client):
    from app.crud import observability as obs_crud
    from app.services import agent_ops
    from scripts.observability_snapshot import snapshot_now

    admin_h = _register(client, "admin", "obs-trend")
    teacher_h = _register(client, "teacher", "obs-trend-t")
    TestSession = client.test_session_factory

    run_id = agent_ops.start_run(
        conversation_id=None,
        agent_id="assistant",
        user_id=None,
        intent="knowledge_qa",
        needs_rag=True,
        rag_decision="used",
        task_kind="rag_qa",
    )
    agent_ops.finish_run(run_id, status="ok", latency_ms=12)
    assert agent_ops.flush(3.0)

    # 等异步落库后连续快照两次（同日应幂等覆盖为一行）
    deadline = time.time() + 5
    last = None
    while time.time() < deadline:
        db = TestSession()
        try:
            last = snapshot_now(db=db)
        finally:
            db.close()
        if (last or {}).get("total_runs"):
            break
        time.sleep(0.1)
    assert last and last["total_runs"] == 1

    db = TestSession()
    try:
        snapshot_now(db=db)
        rows = obs_crud.list_daily(db, since=datetime(2026, 1, 1).date())
    finally:
        db.close()
    today = datetime.now(UTC).date()
    assert len(rows) == 1
    assert rows[0].date == today
    assert rows[0].sampled_rate == 1.0
    assert rows[0].metrics["total_runs"] == 1

    # 趋势接口：管理员可见，口径与快照一致
    r = client.get("/api/admin/agent-ops/trend?days=7", headers=admin_h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["scope"] == "global"
    assert len(body["items"]) == 1
    assert body["items"][0]["date"] == today.isoformat()
    assert body["items"][0]["metrics"]["total_runs"] == 1
    assert body["items"][0]["sampled_rate"] == 1.0

    # 权限：教师 403
    assert client.get("/api/admin/agent-ops/trend", headers=teacher_h).status_code == 403
