from __future__ import annotations

import asyncio
import pytest
from fastapi.testclient import TestClient

import app.api.v1.stream as stream_module


def test_start_workflow_success(client: TestClient, monkeypatch):
    async def fake_bg(*args, **kwargs):
        pass

    monkeypatch.setattr(stream_module, "_run_workflow_background", fake_bg)

    payload = {
        "user_request": "Implement user authentication",
        "workspace_id": 1,
        "conversation_id": "conv-123",
        "enable_hitl": True,
    }

    response = client.post("/api/v1/stream/start", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert "workflow_id" in body
    assert body["stream_url"] == f"/api/v1/stream/{body['workflow_id']}"
    assert "Workflow started" in body["message"]


def test_start_workflow_validation_error(client: TestClient):
    # Empty user_request violates min_length=1
    payload = {
        "user_request": "",
        "workspace_id": 1,
    }
    response = client.post("/api/v1/stream/start", json=payload)
    assert response.status_code == 422


def test_stream_workflow_events(client: TestClient):
    workflow_id = "test-stream-workflow"
    queue = stream_module.get_or_create_queue(workflow_id)

    # Pre-populate events in queue
    queue.put_nowait({"type": "node_started", "node_id": "planner", "node_name": "Planner"})
    queue.put_nowait({"type": "workflow_done", "response": "Complete!"})

    with client.stream("GET", f"/api/v1/stream/{workflow_id}") as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]

        lines = [line for line in response.iter_lines() if line]
        assert any("event: connected" in line for line in lines)
        assert any("node_started" in line for line in lines)
        assert any("workflow_done" in line for line in lines)
