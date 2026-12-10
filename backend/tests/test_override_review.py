"""Override 复盘（ADR-0037 后果条目）：release.gate.override 审计的窗口聚合与权限。

- 90 天窗口内按评测集聚合、明细携带放行理由与当时的闸门结论；
- 窗口外（200 天前）的放行不混入默认窗口，但 days=365 时可见；
- 非 override 审计不得混入；无 rag_eval_view 的教师 403。
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 —— 注册全部 ORM 模型
from app.core.database import Base
from app.main import app

TEST_DB_NAME = "child_code_override_review_test"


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


def test_override_audit_aggregates_and_window(client):
    from app.crud import rag_admin as crud
    from app.models.rag_admin import RagAdminAudit

    admin_h = _register(client, "admin", "ovr-a")

    db = client.test_session_factory()
    try:
        for reason in ("客服报障临时放行", "冻结集回退可接受", "校准样本不足但业务紧急"):
            crud.add_audit(
                db, action="release.gate.override", target="家长回归集",
                detail={
                    "reason": reason, "gate": "fail", "exit_code": 1,
                    "run_id": str(uuid.uuid4()), "reasons": ["冻结集 hit@3 回退"],
                    "evidence_problems": [],
                },
            )
        crud.add_audit(db, action="release.gate.override", target="教师回归集",
                       detail={"reason": "低频噪音", "gate": "fail"})
        # 非 override 审计不得混入复盘
        crud.add_audit(db, action="eval.case.update", target="某用例", detail={})
        # 200 天前的放行：默认 90 天窗口外，days=365 可见
        old = RagAdminAudit(
            action="release.gate.override", target="家长回归集",
            detail={"reason": "旧放行", "gate": "fail"},
        )
        db.add(old)
        db.commit()
        db.execute(
            text("UPDATE rag_admin_audit SET created_at = now() - interval '200 days' WHERE id = :id"),
            {"id": old.id},
        )
        db.commit()
    finally:
        db.close()

    r = client.get("/api/admin/rag/eval/override-audit", headers=admin_h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["window_days"] == 90
    assert body["total"] == 4
    assert len(body["items"]) == 4
    assert all(x["gate"] == "fail" for x in body["items"])
    assert all(x["reason"] for x in body["items"])
    assert all(x["run_id"] for x in body["items"] if x["target"] == "家长回归集")
    assert {x["target"]: x["count"] for x in body["by_target"]} == {"家长回归集": 3, "教师回归集": 1}
    assert body["latest_at"]

    wide = client.get("/api/admin/rag/eval/override-audit", params={"days": 365}, headers=admin_h).json()
    assert wide["total"] == 5
    assert any(x["reason"] == "旧放行" for x in wide["items"])


def test_override_audit_requires_eval_permission(client):
    teacher_h = _register(client, "teacher", "ovr-t")
    r = client.get("/api/admin/rag/eval/override-audit", headers=teacher_h)
    assert r.status_code == 403, r.text
