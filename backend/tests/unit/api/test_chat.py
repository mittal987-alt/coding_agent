from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient

from app.api.v1 import chat as chat_module
from app.bootstrap.container import container
from app.models.chat_run import ChatRun


def test_chat_apply_files_and_undo(client: TestClient, test_project, tmp_path, monkeypatch):
    from app.services import project_service

    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(chat_module.storage, "repository_path", lambda pid: repo_dir)

    # 1. Apply file creation
    payload = {
        "files": [{"path": "src/app.py", "content": "print('hello')\n"}],
        "allow_deletions": False,
    }
    response = client.post(f"/api/v1/projects/{test_project.id}/chat/apply", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert "src/app.py" in body["modified_files"]
    assert (repo_dir / "src" / "app.py").exists()

    # 2. Apply file modification (creates .bak)
    update_payload = {
        "files": [{"path": "src/app.py", "content": "print('hello updated')\n"}],
        "allow_deletions": False,
    }
    response = client.post(f"/api/v1/projects/{test_project.id}/chat/apply", json=update_payload)
    assert response.status_code == 200

    # 3. Undo file modification
    undo_payload = {"paths": ["src/app.py"]}
    undo_resp = client.post(f"/api/v1/projects/{test_project.id}/chat/undo", json=undo_payload)
    assert undo_resp.status_code == 200
    undo_body = undo_resp.json()
    assert undo_body["success"] is True
    assert "src/app.py" in undo_body["restored_files"]


def test_chat_undo_missing_backup(client: TestClient, test_project, tmp_path, monkeypatch):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    target = repo_dir / "no_backup.py"
    target.write_text("code", encoding="utf-8")
    monkeypatch.setattr(chat_module.storage, "repository_path", lambda pid: repo_dir)

    response = client.post(
        f"/api/v1/projects/{test_project.id}/chat/undo",
        json={"paths": ["no_backup.py"]},
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["rejected_files"]) == 1
    assert "No backup is available" in body["rejected_files"][0]["reason"]


def test_chat_get_run_not_found(client: TestClient, test_project):
    response = client.get(f"/api/v1/projects/{test_project.id}/chat/runs/non-existent-run")
    assert response.status_code == 404
    assert "Chat run not found" in response.json()["detail"]


def test_chat_get_run_found(client: TestClient, test_project, db):
    run = ChatRun(
        project_id=str(test_project.id),
        model_name="gpt-4o",
        mode="code",
        status="completed",
        messages=[{"role": "user", "content": "Add feature"}],
        assistant_response="Feature added",
        files_changed=["main.py"],
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    response = client.get(f"/api/v1/projects/{test_project.id}/chat/runs/{run.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == run.id
    assert body["model"] == "gpt-4o"
    assert body["assistant_response"] == "Feature added"


def test_chat_endpoint_manager_uninitialized(client: TestClient, monkeypatch):
    monkeypatch.setattr(container, "llm_manager", None)
    payload = {
        "messages": [{"role": "user", "content": "Hello"}],
    }
    response = client.post("/api/v1/projects/proj-123/chat/", json=payload)
    assert response.status_code == 500
    assert "LLM Manager is not initialized" in response.json()["detail"]


def test_chat_endpoint_success(client: TestClient, test_project, monkeypatch):
    class FakeLLM:
        model = "gpt-4o-mini"

        async def complete(self, request):
            return SimpleNamespace(
                message=SimpleNamespace(content="Here is your solution"),
            )

    class FakeRouter:
        async def route(self, req):
            return FakeLLM()

    class FakeTokenizer:
        def prepare_messages(self, messages):
            return messages

    fake_manager = SimpleNamespace(
        tokenizer=FakeTokenizer(),
    )

    monkeypatch.setattr(container, "llm_manager", fake_manager)
    monkeypatch.setattr(container, "llm_router", FakeRouter())

    payload = {
        "project_id": str(test_project.id),
        "messages": [{"role": "user", "content": "Write a function"}],
        "model": "gpt-4o-mini",
    }
    response = client.post(f"/api/v1/projects/{test_project.id}/chat/", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Here is your solution"
