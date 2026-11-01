from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient


def test_apply_patch_create_file(client: TestClient, tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    payload = {
        "workspace_root": str(workspace),
        "patch": {
            "file_path": "src/hello.py",
            "edit_type": "create",
            "full_content": "print('hello world')\n",
            "hunks": [],
            "explanation": "Create new module",
        },
        "create_backup": False,
    }

    response = client.post("/api/v1/patches/apply", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["file_path"] == "src/hello.py"
    assert body["edit_type"] == "create"

    target_file = workspace / "src" / "hello.py"
    assert target_file.exists()
    assert target_file.read_text(encoding="utf-8") == "print('hello world')\n"


def test_apply_patch_modify_file_with_backup(client: TestClient, tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    target_file = workspace / "calc.py"
    target_file.write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")

    payload = {
        "workspace_root": str(workspace),
        "patch": {
            "file_path": "calc.py",
            "edit_type": "modify",
            "hunks": [
                {
                    "start_line": 2,
                    "end_line": 2,
                    "target_content": "    return a - b\n",
                    "replacement_content": "    return a + b\n",
                }
            ],
            "explanation": "Fix addition bug",
        },
        "create_backup": True,
    }

    response = client.post("/api/v1/patches/apply", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["hunks_applied"] == 1
    assert body["backup_path"] is not None

    # Check updated content
    assert target_file.read_text(encoding="utf-8") == "def add(a, b):\n    return a + b\n"
    # Check backup file
    backup_file = workspace / "calc.py.bak"
    assert backup_file.exists()
    assert "return a - b" in backup_file.read_text(encoding="utf-8")


def test_apply_patch_delete_file(client: TestClient, tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    target_file = workspace / "temp.txt"
    target_file.write_text("temporary content", encoding="utf-8")

    payload = {
        "workspace_root": str(workspace),
        "patch": {
            "file_path": "temp.txt",
            "edit_type": "delete",
            "hunks": [],
            "explanation": "Remove temp file",
        },
        "create_backup": False,
    }

    response = client.post("/api/v1/patches/apply", json=payload)
    assert response.status_code == 200
    assert not target_file.exists()


def test_apply_patch_invalid_workspace(client: TestClient, tmp_path: Path):
    non_existent = tmp_path / "does_not_exist"
    payload = {
        "workspace_root": str(non_existent),
        "patch": {
            "file_path": "test.py",
            "edit_type": "create",
            "full_content": "pass\n",
            "hunks": [],
        },
    }
    response = client.post("/api/v1/patches/apply", json=payload)
    assert response.status_code == 404
    assert "Workspace root not found" in response.json()["detail"]


def test_apply_patch_directory_traversal(client: TestClient, tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    payload = {
        "workspace_root": str(workspace),
        "patch": {
            "file_path": "../../secret.txt",
            "edit_type": "create",
            "full_content": "hacked\n",
            "hunks": [],
        },
    }
    response = client.post("/api/v1/patches/apply", json=payload)
    assert response.status_code == 400
    assert "outside workspace" in response.json()["detail"]


def test_apply_patch_missing_target_file(client: TestClient, tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    payload = {
        "workspace_root": str(workspace),
        "patch": {
            "file_path": "missing.py",
            "edit_type": "modify",
            "hunks": [
                {
                    "start_line": 1,
                    "end_line": 1,
                    "target_content": "a",
                    "replacement_content": "b",
                }
            ],
        },
    }
    response = client.post("/api/v1/patches/apply", json=payload)
    assert response.status_code == 404
    assert "Target file not found" in response.json()["detail"]


def test_reject_patch(client: TestClient):
    response = client.post(
        "/api/v1/patches/reject",
        json={"patch_id": "patch-123", "reason": "Formatting issues"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert "Formatting issues" in body["message"]
