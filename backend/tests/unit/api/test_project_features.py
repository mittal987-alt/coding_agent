from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from app.api.v1 import project as project_module


def test_env_vars_crud(client: TestClient, test_project):
    # 1. Get initial env vars (empty)
    res = client.get(f"/api/v1/projects/{test_project.id}/env-vars")
    assert res.status_code == 200
    assert res.json()["data"] == []

    # 2. Put env vars
    res = client.put(
        f"/api/v1/projects/{test_project.id}/env-vars",
        json={"NODE_ENV": "production", "PORT": "3000"},
    )
    assert res.status_code == 200
    assert res.json()["success"] is True

    # 3. Get updated env vars
    res = client.get(f"/api/v1/projects/{test_project.id}/env-vars")
    assert res.status_code == 200
    env_keys = [item["key"] for item in res.json()["data"]]
    assert "NODE_ENV" in env_keys
    assert "PORT" in env_keys


def test_api_keys_crud(client: TestClient, test_project, tmp_path, monkeypatch):
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(project_module.storage, "logs_path", lambda pid: logs_dir / "logs.txt")

    # 1. Add API key
    add_res = client.post(
        f"/api/v1/projects/{test_project.id}/api-keys",
        json={"label": "OpenAI Main", "provider": "OpenAI", "key_value": "sk-1234567890abcdef"},
    )
    assert add_res.status_code == 200
    key_data = add_res.json()["data"]
    key_id = key_data["id"]
    assert key_data["preview"] == "••••cdef"
    assert "key_value" not in key_data

    # 2. List API keys
    list_res = client.get(f"/api/v1/projects/{test_project.id}/api-keys")
    assert list_res.status_code == 200
    keys = list_res.json()["data"]
    assert any(k["id"] == key_id for k in keys)

    # 3. Delete API key
    del_res = client.delete(f"/api/v1/projects/{test_project.id}/api-keys/{key_id}")
    assert del_res.status_code == 200

    # 4. Confirm deletion
    list_after = client.get(f"/api/v1/projects/{test_project.id}/api-keys")
    assert not any(k["id"] == key_id for k in list_after.json()["data"])


def test_files_operations(client: TestClient, test_project, tmp_path, monkeypatch):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(project_module.storage, "repository_path", lambda pid: repo_dir)

    # 1. Create file
    create_res = client.post(
        f"/api/v1/projects/{test_project.id}/files/create",
        json={"path": "src/index.js", "is_directory": False, "content": "console.log('hi');"},
    )
    assert create_res.status_code == 200
    assert (repo_dir / "src" / "index.js").exists()

    # 2. Read file content
    content_res = client.get(
        f"/api/v1/projects/{test_project.id}/files/content",
        params={"path": "src/index.js"},
    )
    assert content_res.status_code == 200
    assert content_res.json()["data"]["content"] == "console.log('hi');"

    # 3. Update file content
    update_res = client.put(
        f"/api/v1/projects/{test_project.id}/files/content",
        params={"path": "src/index.js"},
        json={"content": "console.log('updated');"},
    )
    assert update_res.status_code == 200
    assert (repo_dir / "src" / "index.js").read_text(encoding="utf-8") == "console.log('updated');"

    # 4. Rename file
    rename_res = client.post(
        f"/api/v1/projects/{test_project.id}/files/rename",
        json={"old_path": "src/index.js", "new_path": "src/main.js"},
    )
    assert rename_res.status_code == 200
    assert not (repo_dir / "src" / "index.js").exists()
    assert (repo_dir / "src" / "main.js").exists()

    # 5. List file tree
    files_res = client.get(f"/api/v1/projects/{test_project.id}/files")
    assert files_res.status_code == 200
    assert len(files_res.json()["data"]) > 0

    # 6. Delete file
    del_res = client.delete(
        f"/api/v1/projects/{test_project.id}/files/delete",
        params={"path": "src/main.js"},
    )
    assert del_res.status_code == 200
    assert not (repo_dir / "src" / "main.js").exists()


def test_file_security_traversal(client: TestClient, test_project, tmp_path, monkeypatch):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(project_module.storage, "repository_path", lambda pid: repo_dir)

    # Attempt directory traversal
    res = client.get(
        f"/api/v1/projects/{test_project.id}/files/content",
        params={"path": "../../secret.txt"},
    )
    assert res.status_code == 403


def test_files_search(client: TestClient, test_project, tmp_path, monkeypatch):
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    test_file = repo_dir / "sample.py"
    test_file.write_text("def find_me():\n    return 42\n", encoding="utf-8")
    monkeypatch.setattr(project_module.storage, "repository_path", lambda pid: repo_dir)

    res = client.get(
        f"/api/v1/projects/{test_project.id}/search",
        params={"q": "find_me"},
    )
    assert res.status_code == 200
    results = res.json()["data"]
    assert len(results) >= 1
    assert any("find_me" in r["preview"] for r in results)


def test_project_stats(client: TestClient, test_project, monkeypatch):
    from app.services.project_service import ProjectService

    fake_stats = {
        "commits_count": 12,
        "branches_count": 2,
        "contributors_count": 1,
        "files_count": 25,
        "languages": {"Python": 80, "TypeScript": 20},
    }
    monkeypatch.setattr(ProjectService, "get_stats", lambda self, proj: fake_stats)

    res = client.get(f"/api/v1/projects/{test_project.id}/stats")
    assert res.status_code == 200
    assert res.json()["data"]["commits_count"] == 12


def test_project_run(client: TestClient, test_project, tmp_path, monkeypatch):
    from app.terminal.manager import terminal_manager

    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "main.py").write_text("print('hello')", encoding="utf-8")
    monkeypatch.setattr(project_module.storage, "repository_path", lambda pid: repo_dir)

    fake_session = MagicMock()
    fake_session.id = "run-session-xyz"
    monkeypatch.setattr(terminal_manager, "create", lambda **kwargs: fake_session)

    res = client.post(f"/api/v1/projects/{test_project.id}/run")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["data"]["run_id"] == "run-session-xyz"


def test_git_branch_endpoints(client: TestClient, test_project, tmp_path, monkeypatch):
    import subprocess

    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(["git", "branch", "-M", "main"], cwd=str(repo_dir), check=True, capture_output=True)
    (repo_dir / "README.md").write_text("hi\n", encoding="utf-8")
    subprocess.run(["git", "-c", "user.email=t@e.com", "-c", "user.name=Test", "add", "-A"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.email=t@e.com", "-c", "user.name=Test", "commit", "-m", "init"], cwd=str(repo_dir), check=True, capture_output=True)
    monkeypatch.setattr(project_module.storage, "repository_path", lambda pid: repo_dir)

    cur = client.get(f"/api/v1/projects/{test_project.id}/git/branch")
    assert cur.status_code == 200
    assert cur.json()["data"]["branch"] == "main"

    created = client.post(
        f"/api/v1/projects/{test_project.id}/git/branches",
        json={"name": "feature/tests"},
    )
    assert created.status_code == 200 and created.json()["success"] is True

    branches = client.get(f"/api/v1/projects/{test_project.id}/git/branches")
    assert branches.status_code == 200
    assert branches.json()["data"]["current"] == "feature/tests"
    assert "main" in branches.json()["data"]["branches"]

    chk = client.post(
        f"/api/v1/projects/{test_project.id}/git/checkout",
        json={"branch": "main"},
    )
    assert chk.status_code == 200 and chk.json()["success"] is True

    deleted = client.delete(f"/api/v1/projects/{test_project.id}/git/branches/feature/tests")
    assert deleted.status_code == 200 and deleted.json()["success"] is True


def test_snapshots_crud(client: TestClient, test_project, tmp_path, monkeypatch):
    repo_dir = tmp_path / "repo"
    snaps_dir = tmp_path / "snapshots"
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "app.py").write_text("v = 1\n", encoding="utf-8")
    monkeypatch.setattr(project_module.storage, "repository_path", lambda pid: repo_dir)
    monkeypatch.setattr(project_module.storage, "snapshots_path", lambda pid: snaps_dir)

    create_res = client.post(
        f"/api/v1/projects/{test_project.id}/snapshots",
        json={"label": "v1"},
    )
    assert create_res.status_code == 201
    snap_id = create_res.json()["data"]["id"]

    list_res = client.get(f"/api/v1/projects/{test_project.id}/snapshots")
    assert list_res.status_code == 200
    assert len(list_res.json()["data"]) == 1

    (repo_dir / "app.py").write_text("v = 2\n", encoding="utf-8")
    (repo_dir / "extra.py").write_text("extra\n", encoding="utf-8")

    restore_res = client.post(f"/api/v1/projects/{test_project.id}/snapshots/{snap_id}/restore")
    assert restore_res.status_code == 200
    assert restore_res.json()["data"]["status"] == "restored"
    assert (repo_dir / "app.py").read_text(encoding="utf-8") == "v = 1\n"
    assert not (repo_dir / "extra.py").exists()

    del_res = client.delete(f"/api/v1/projects/{test_project.id}/snapshots/{snap_id}")
    assert del_res.status_code == 200


def test_mcp_servers_crud(client: TestClient, test_project, tmp_path, monkeypatch):
    from app.mcp import project_config as mcp_cfg

    monkeypatch.setattr(mcp_cfg.storage, "project_path", lambda pid: tmp_path / str(pid))

    put_res = client.put(
        f"/api/v1/projects/{test_project.id}/mcp-servers",
        json=[{"name": "Local MCP", "url": "http://127.0.0.1:9999/mcp", "api_key": "k123", "enabled": True}],
    )
    assert put_res.status_code == 200
    saved = put_res.json()["data"]
    assert saved[0]["has_api_key"] is True
    assert "api_key" not in saved[0]

    get_res = client.get(f"/api/v1/projects/{test_project.id}/mcp-servers")
    assert get_res.status_code == 200
    assert len(get_res.json()["data"]) == 1


def test_agent_memory_session_crud(client: TestClient, test_project, tmp_path, monkeypatch):
    from app.api.v1 import memory as memory_module

    monkeypatch.setattr(memory_module.storage, "project_path", lambda pid: tmp_path / str(pid))

    add_res = client.post(
        f"/api/v1/memory/session/{test_project.id}",
        json={"content": "Use pytest fixtures"},
    )
    assert add_res.status_code == 201
    mem_id = add_res.json()["data"]["id"]

    list_res = client.get(f"/api/v1/memory/session/{test_project.id}")
    assert list_res.status_code == 200 and len(list_res.json()["data"]) == 1

    del_one = client.delete(f"/api/v1/memory/session/{test_project.id}/{mem_id}")
    assert del_one.status_code == 200

    clear_res = client.delete(f"/api/v1/memory/session/{test_project.id}")
    assert clear_res.status_code == 200
    assert client.get(f"/api/v1/memory/session/{test_project.id}").json()["data"] == []
