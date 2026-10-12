from __future__ import annotations

import json

import httpx
from fastapi.testclient import TestClient


class _FakeProviderResponse:
    status_code = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return None

    async def aiter_lines(self):
        chunk = {"choices": [{"delta": {"content": "Contract response"}}]}
        yield f"data: {json.dumps(chunk)}"
        yield "data: [DONE]"


class _FakeProviderClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return None

    def stream(self, method, url, **kwargs):
        assert method == "POST"
        assert "api.openai.com" in url
        return _FakeProviderResponse()


def test_chat_stream_legacy_event_sequence_and_shape(
    client: TestClient,
    auth_headers: dict[str, str],
    test_project,
    tmp_path,
    monkeypatch,
):
    from app.api.v1 import chat

    monkeypatch.setattr(httpx, "AsyncClient", _FakeProviderClient)
    monkeypatch.setattr(chat, "_load_project_api_keys", lambda project_id: {})
    monkeypatch.setattr(
        chat,
        "_get_api_key",
        lambda keys, provider, settings_attr: "offline-fake-key",
    )
    monkeypatch.setattr(chat.storage, "repository_path", lambda project_id: tmp_path)

    response = client.post(
        f"/api/v1/projects/{test_project.id}/chat/stream",
        headers=auth_headers,
        json={
            "messages": [{"role": "user", "content": "Hello"}],
            "model": "gpt-4o-mini",
            "temperature": 0.2,
            "project_id": str(test_project.id),
        },
    )

    assert response.status_code == 200
    events = [
        json.loads(frame.removeprefix("data: "))
        for frame in response.text.split("\n\n")
        if frame.startswith("data: ")
    ]
    assert [event["type"] for event in events] == ["activity", "token", "done"]
    assert events[0] == {"type": "activity", "step": "Connecting to AI…"}
    assert events[1] == {"type": "token", "content": "Contract response"}
    assert set(events[2]) == {
        "type",
        "modified_files",
        "rejected_files",
        "pending_files",
        "changes_pending_approval",
        "phase",
    }
    assert events[2] == {
        "type": "done",
        "modified_files": [],
        "rejected_files": [],
        "pending_files": [],
        "changes_pending_approval": False,
        "phase": "execute",
    }
