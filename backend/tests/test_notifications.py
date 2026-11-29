"""通知已读：批量选择已读 / 全部已读 / 越权保护。"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.main import app

TEST_DB_NAME = "child_code_notifications_test"


@pytest.fixture(scope="session")
def test_engine():
    from sqlalchemy import create_engine, text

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
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def db_session(test_engine):
    Session = sessionmaker(bind=test_engine)
    session = Session()
    yield session
    session.close()


def _register(client, role, tag):
    username = f"{tag}-{uuid.uuid4().hex[:8]}"
    r = client.post(
        "/api/auth/register",
        json={"role": role, "username": username, "password": "12345678a", "name": tag},
    )
    assert r.status_code == 201, r.text
    login = client.post("/api/auth/login", json={"username": username, "password": "12345678a"})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _seed_notifications(db_session, username_tag, count=3):
    """给最近注册的家长写 count 条未读通知，返回通知 id 列表。"""
    from app.crud import notification as notification_crud
    from app.models.user import User

    user = db_session.query(User).filter(User.username.like(f"{username_tag}-%")).first()
    ids = []
    for i in range(count):
        n = notification_crud.create(
            db_session,
            user_id=user.id,
            type="feedback_published",
            title=f"测试通知 {i}",
            content=f"这是一条很长的通知正文 {i}，" * 10,
        )
        ids.append(n.id)
    return ids


def test_read_batch_marks_selected_only(client, db_session):
    headers = _register(client, "parent", "notif-teacher")
    ids = _seed_notifications(db_session, "notif-teacher", count=3)

    r = client.post("/api/notifications/read-batch", headers=headers, json={"ids": [str(ids[0]), str(ids[1])]})
    assert r.status_code == 200, r.text
    assert r.json()["marked_count"] == 2

    page = client.get("/api/notifications", headers=headers).json()
    read_map = {item["id"]: item["read_at"] for item in page["items"]}
    assert read_map[str(ids[0])] is not None
    assert read_map[str(ids[1])] is not None
    assert read_map[str(ids[2])] is None

    unread = client.get("/api/notifications/unread-count", headers=headers).json()
    assert unread["count"] == 1


def test_read_batch_idempotent_and_owner_scoped(client, db_session):
    headers = _register(client, "parent", "notif-owner")
    ids = _seed_notifications(db_session, "notif-owner", count=1)

    first = client.post("/api/notifications/read-batch", headers=headers, json={"ids": [str(ids[0])]})
    assert first.json()["marked_count"] == 1
    again = client.post("/api/notifications/read-batch", headers=headers, json={"ids": [str(ids[0])]})
    assert again.json()["marked_count"] == 0

    other_headers = _register(client, "parent", "notif-other")
    other_ids = _seed_notifications(db_session, "notif-other", count=1)
    # 用他人身份批量标记「我的」通知：不应生效
    cross = client.post("/api/notifications/read-batch", headers=other_headers, json={"ids": [str(ids[0])]})
    assert cross.json()["marked_count"] == 0
    unread_other = client.get("/api/notifications/unread-count", headers=other_headers).json()
    assert unread_other["count"] == 1
    assert other_ids  # 确保他人通知存在


def test_read_all_clears_unread(client, db_session):
    headers = _register(client, "parent", "notif-all")
    _seed_notifications(db_session, "notif-all", count=4)

    r = client.post("/api/notifications/read-all", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["marked_count"] == 4
    unread = client.get("/api/notifications/unread-count", headers=headers).json()
    assert unread["count"] == 0
