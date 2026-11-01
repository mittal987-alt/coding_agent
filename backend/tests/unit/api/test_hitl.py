from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import hitl as hitl_module
from app.graph.state import AgentState


class FakeCheckpointManager:
    def __init__(self):
        self.storage: dict[str, AgentState] = {}
        self.archived: dict[str, AgentState] = {}

    def list_pending(self) -> list[str]:
        return [wid for wid, s in self.storage.items() if s.hitl_pending]

    def exists(self, workflow_id: str) -> bool:
        return workflow_id in self.storage

    def load(self, workflow_id: str) -> AgentState | None:
        return self.storage.get(workflow_id)

    def save(self, workflow_id: str, state: AgentState) -> None:
        self.storage[workflow_id] = state

    def archive_rejected(self, workflow_id: str, state: AgentState) -> None:
        self.archived[workflow_id] = state
        self.storage.pop(workflow_id, None)


@pytest.fixture
def fake_checkpoints(monkeypatch):
    mgr = FakeCheckpointManager()
    monkeypatch.setattr(hitl_module, "_checkpoint_manager", mgr)
    return mgr


def test_list_pending_workflows_empty(client: TestClient, fake_checkpoints):
    response = client.get("/api/v1/hitl/pending")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 0
    assert body["pending"] == []


def test_list_pending_workflows_with_data(client: TestClient, fake_checkpoints):
    state = AgentState(
        user_request="Refactor login flow",
        workspace_id=42,
    )
    state.hitl_pending = True
    state.hitl_node_id = "git"
    state.retry_count = 1
    fake_checkpoints.storage["wf-test-1"] = state

    response = client.get("/api/v1/hitl/pending")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["pending"][0]["workflow_id"] == "wf-test-1"
    assert body["pending"][0]["hitl_node_id"] == "git"
    assert body["pending"][0]["workspace_id"] == 42


def test_get_workflow_status_not_found(client: TestClient, fake_checkpoints):
    response = client.get("/api/v1/hitl/non-existent-wf/status")
    assert response.status_code == 200
    body = response.json()
    assert body["exists"] is False
    assert body["hitl_pending"] is False


def test_get_workflow_status_found(client: TestClient, fake_checkpoints):
    state = AgentState(
        user_request="Add unit tests",
        workspace_id=99,
    )
    state.hitl_pending = True
    state.hitl_node_id = "terminal"
    state.tests_passed = True
    state.modified_files = ["main.py"]
    fake_checkpoints.storage["wf-active"] = state

    response = client.get("/api/v1/hitl/wf-active/status")
    assert response.status_code == 200
    body = response.json()
    assert body["exists"] is True
    assert body["hitl_pending"] is True
    assert body["hitl_node_id"] == "terminal"
    assert body["tests_passed"] is True
    assert body["modified_files"] == ["main.py"]


def test_approve_workflow_success(client: TestClient, fake_checkpoints, monkeypatch):
    import app.api.v1.stream as stream_module

    async def fake_resume(wid):
        pass

    monkeypatch.setattr(stream_module, "resume_workflow_from_checkpoint", fake_resume)

    state = AgentState(
        user_request="Deploy app",
        workspace_id=1,
    )
    state.hitl_pending = True
    fake_checkpoints.storage["wf-approve"] = state

    response = client.post(
        "/api/v1/hitl/wf-approve/approve",
        json={"comment": "Approved by developer"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["action"] == "approve"
    assert fake_checkpoints.storage["wf-approve"].hitl_approved is True
    assert fake_checkpoints.storage["wf-approve"].hitl_pending is False


def test_approve_workflow_not_found(client: TestClient, fake_checkpoints):
    response = client.post(
        "/api/v1/hitl/wf-missing/approve",
        json={"comment": "Approve missing"},
    )
    assert response.status_code == 404


def test_approve_workflow_conflict_when_not_pending(client: TestClient, fake_checkpoints):
    state = AgentState(
        user_request="Already finished",
        workspace_id=1,
    )
    state.hitl_pending = False
    fake_checkpoints.storage["wf-done"] = state

    response = client.post(
        "/api/v1/hitl/wf-done/approve",
        json={"comment": "Approve not pending"},
    )
    assert response.status_code == 409


def test_reject_workflow_success(client: TestClient, fake_checkpoints):
    state = AgentState(
        user_request="Delete database",
        workspace_id=1,
    )
    state.hitl_pending = True
    fake_checkpoints.storage["wf-reject"] = state

    response = client.post(
        "/api/v1/hitl/wf-reject/reject",
        json={"reason": "Dangerous operation rejected"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["action"] == "reject"
    assert "wf-reject" in fake_checkpoints.archived
    assert fake_checkpoints.archived["wf-reject"].hitl_approved is False
    assert fake_checkpoints.archived["wf-reject"].hitl_pending is False


def test_reject_workflow_not_found(client: TestClient, fake_checkpoints):
    response = client.post(
        "/api/v1/hitl/wf-missing/reject",
        json={"reason": "Reject missing"},
    )
    assert response.status_code == 404


def test_reject_workflow_conflict_when_not_pending(client: TestClient, fake_checkpoints):
    state = AgentState(
        user_request="Already finished",
        workspace_id=1,
    )
    state.hitl_pending = False
    fake_checkpoints.storage["wf-done"] = state

    response = client.post(
        "/api/v1/hitl/wf-done/reject",
        json={"reason": "Reject not pending"},
    )
    assert response.status_code == 409
