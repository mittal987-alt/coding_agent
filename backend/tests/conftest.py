from __future__ import annotations

import os
import sys
from collections.abc import Generator
from pathlib import Path
from uuid import uuid4

# Ensure backend root is on sys.path
backend_root = Path(__file__).resolve().parent.parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.session import get_db
from app.models.base import Base
from main import app

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "sqlite:///./test.db",
)

engine = create_engine(TEST_DATABASE_URL, future=True)
TestingSessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


@pytest.fixture(autouse=True)
def isolate_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db() -> Generator:
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def session(db):
    return db


def override_get_db():
    db_session = TestingSessionLocal()
    try:
        yield db_session
    finally:
        db_session.close()


@pytest.fixture
def client(monkeypatch, test_user):
    import app.database.session as db_session_module
    from app.core.security import get_current_user

    monkeypatch.setattr(db_session_module, "engine", engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: test_user
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def test_user(db):
    from app.models.user import User

    suffix = uuid4().hex
    user = User(
        email=f"test-{suffix}@example.com",
        username=f"test-{suffix}",
        password_hash="hashed_password",
        full_name="Test User",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def test_project(db, test_user):
    from app.models.project import Project

    project = Project(
        name="Demo Project",
        slug=f"demo-project-{uuid4().hex}",
        owner_id=test_user.id,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@pytest.fixture
def auth_headers():
    token = "test-access-token"
    return {
        "Authorization": f"Bearer {token}"
    }


@pytest.fixture
def mock_current_user(test_user):
    from app.api.dependencies.auth import get_current_user

    app.dependency_overrides[get_current_user] = lambda: test_user
    yield test_user
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def temp_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    return workspace


@pytest.fixture
def git_repo(temp_workspace):
    import subprocess

    subprocess.run(
        ["git", "init"],
        cwd=temp_workspace,
        check=True,
    )
    return temp_workspace


@pytest.fixture
def mock_llm():
    class FakeLLM:
        async def chat(self, *args, **kwargs):
            return "Mock response"

    return FakeLLM()


@pytest.fixture
def mock_embeddings():
    return [0.1] * 1536
