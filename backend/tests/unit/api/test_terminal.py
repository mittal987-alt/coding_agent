from __future__ import annotations

import asyncio
import json
import pytest
from types import SimpleNamespace
from fastapi.testclient import TestClient

from app.terminal.manager import terminal_manager


def test_create_terminal_project_not_found(client: TestClient):
    response = client.post("/api/v1/terminal/projects/unknown-proj-id")
    assert response.status_code == 404
    assert "Project not found" in response.json()["detail"]


def test_create_terminal_success(client: TestClient, test_project, monkeypatch):
    fake_session = SimpleNamespace(id="term-test-session-123")
    monkeypatch.setattr(terminal_manager, "create", lambda **kwargs: fake_session)

    response = client.post(f"/api/v1/terminal/projects/{test_project.id}")
    assert response.status_code == 200
    assert response.json()["session_id"] == "term-test-session-123"


def test_websocket_terminal_session_expired(client: TestClient):
    with client.websocket_connect("/ws/non-existent-session") as ws:
        msg = ws.receive_text()
        assert "Session expired" in msg


def test_websocket_terminal_active_session(client: TestClient, monkeypatch):
    class FakeTerminalSession:
        def __init__(self):
            self.id = "active-term-123"
            self.subscribers = []
            self.written = []
            self.resized = []

        def subscribe(self, queue):
            self.subscribers.append(queue)
            # Send immediate greeting
            queue.put_nowait("Welcome to Terminal\r\n$ ")

        def unsubscribe(self, queue):
            if queue in self.subscribers:
                self.subscribers.remove(queue)

        def resize(self, cols, rows):
            self.resized.append((cols, rows))

        def write(self, data):
            self.written.append(data)
            # Echo back to subscribers
            for q in self.subscribers:
                q.put_nowait(data)

    fake_session = FakeTerminalSession()
    monkeypatch.setattr(terminal_manager, "get", lambda sid: fake_session if sid == fake_session.id else None)

    with client.websocket_connect(f"/ws/{fake_session.id}") as ws:
        # Receive greeting
        greeting = ws.receive_text()
        assert "Welcome to Terminal" in greeting

        # Send resize control JSON and an action to yield server loop
        ws.send_text(json.dumps({"type": "resize", "cols": 100, "rows": 30}))
        ws.send_text(json.dumps({"type": "open_file", "path": "main.py"}))
        action_msg = json.loads(ws.receive_text())
        assert action_msg["type"] == "ide_action"
        assert action_msg["path"] == "main.py"
        assert (100, 30) in fake_session.resized

        # Send command text
        ws.send_text("ls\n")
        echoed = ws.receive_text()
        assert "ls\n" in echoed
        assert "ls\n" in fake_session.written
