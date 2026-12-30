from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.security import get_current_user
from app.database.session import get_db
from main import app
from tests.conftest import override_get_db


def test_register_login_and_user_project_isolation(tmp_path, monkeypatch):
    from app.services import project_service

    for method in (
        "repository_path",
        "upload_path",
        "vectorstore_path",
        "logs_path",
        "temp_path",
    ):
        monkeypatch.setattr(
            project_service.storage,
            method,
            lambda project_id, method=method: tmp_path / method / project_id,
        )

    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as raw_client:
            # Unauthenticated access to projects is rejected
            unauth = raw_client.get("/api/v1/projects/")
            assert unauth.status_code == 401

            # Register User A
            reg_a = raw_client.post(
                "/api/v1/auth/register",
                json={
                    "name": "Alice Dev",
                    "email": "alice@example.com",
                    "password": "password123",
                },
            )
            assert reg_a.status_code == 201, reg_a.text
            token_a = reg_a.json()["data"]["access_token"]
            headers_a = {"Authorization": f"Bearer {token_a}"}

            # Register User B
            reg_b = raw_client.post(
                "/api/v1/auth/register",
                json={
                    "name": "Bob Dev",
                    "email": "bob@example.com",
                    "password": "password123",
                },
            )
            assert reg_b.status_code == 201, reg_b.text
            token_b = reg_b.json()["data"]["access_token"]
            headers_b = {"Authorization": f"Bearer {token_b}"}

            # Login works for User A
            login_a = raw_client.post(
                "/api/v1/auth/login",
                json={"email": "alice@example.com", "password": "password123"},
            )
            assert login_a.status_code == 200
            assert login_a.json()["data"]["user"]["email"] == "alice@example.com"

            # User A creates a project
            proj_a = raw_client.post(
                "/api/v1/projects/",
                headers=headers_a,
                json={"name": "Alice Secret App"},
            )
            assert proj_a.status_code == 201, proj_a.text
            proj_a_id = proj_a.json()["data"]["id"]

            # User B creates a project
            proj_b = raw_client.post(
                "/api/v1/projects/",
                headers=headers_b,
                json={"name": "Bob Secret App"},
            )
            assert proj_b.status_code == 201, proj_b.text
            proj_b_id = proj_b.json()["data"]["id"]

            # Each user only sees their own projects
            list_a = raw_client.get("/api/v1/projects/", headers=headers_a).json()["data"]
            list_b = raw_client.get("/api/v1/projects/", headers=headers_b).json()["data"]
            assert [p["id"] for p in list_a] == [proj_a_id]
            assert [p["id"] for p in list_b] == [proj_b_id]

            # User B cannot access or delete User A's project
            assert raw_client.get(f"/api/v1/projects/{proj_a_id}", headers=headers_b).status_code == 404
            assert raw_client.delete(f"/api/v1/projects/{proj_a_id}", headers=headers_b).status_code == 404
    finally:
        app.dependency_overrides.clear()
