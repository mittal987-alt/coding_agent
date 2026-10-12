from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient

from app.llm.exceptions import ProviderConnectionError
from app.llm.provider import StreamChunk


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


class _FakeLLMManager:
    def __init__(self):
        self.registry = SimpleNamespace(providers=lambda: [])

    async def stream(
        self,
        *,
        task,
        messages,
        model,
        temperature,
        on_chunk,
    ):
        assert model == "gpt-4o-mini"
        assert temperature == 0.2
        await on_chunk(StreamChunk(content="Contract response"))


class _FakeFallbackLLMManager(_FakeLLMManager):
    async def stream(
        self,
        *,
        task,
        messages,
        model,
        temperature,
        on_chunk,
    ):
        if model.startswith("ollama"):
            raise ProviderConnectionError("Local model is offline")
        assert model == "mistral-small-latest"
        await on_chunk(StreamChunk(content="Fallback response"))


def test_chat_stream_contract_event_sequence_and_shape(
    client: TestClient,
    auth_headers: dict[str, str],
    test_project,
    tmp_path,
    monkeypatch,
):
    from app.api.v1 import chat

    monkeypatch.setattr(httpx, "AsyncClient", _FakeProviderClient)
    monkeypatch.setattr(
        chat,
        "_project_llm_manager",
        lambda project_keys: _FakeLLMManager(),
    )
    monkeypatch.setattr(chat, "_load_project_api_keys", lambda project_id: {})
    monkeypatch.setattr(
        chat,
        "_get_api_key",
        lambda keys, provider, settings_attr: (
            "offline-fake-key" if provider == "openai" else ""
        ),
    )
    monkeypatch.setattr(chat.storage, "repository_path", lambda project_id: tmp_path)

    for legacy_path in (True, False):
        monkeypatch.setattr(chat._app_settings, "USE_LEGACY_CHAT", legacy_path)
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

    monkeypatch.setattr(chat._app_settings, "USE_LEGACY_CHAT", False)
    monkeypatch.setattr(chat._app_settings, "ENABLE_LOCAL_MODELS", True)
    monkeypatch.setattr(
        chat,
        "_project_llm_manager",
        lambda project_keys: _FakeFallbackLLMManager(),
    )
    monkeypatch.setattr(
        chat,
        "_get_api_key",
        lambda keys, provider, settings_attr: (
            "offline-mistral-key" if provider == "mistral" else ""
        ),
    )
    response = client.post(
        f"/api/v1/projects/{test_project.id}/chat/stream",
        headers=auth_headers,
        json={
            "messages": [{"role": "user", "content": "Hello"}],
            "model": "ollama/llama3",
            "temperature": 0.2,
            "project_id": str(test_project.id),
        },
    )
    fallback_events = [
        json.loads(frame.removeprefix("data: "))
        for frame in response.text.split("\n\n")
        if frame.startswith("data: ")
    ]

    assert response.status_code == 200
    assert [event["type"] for event in fallback_events] == [
        "activity",
        "activity",
        "token",
        "done",
    ]
    assert fallback_events[1]["step"] == "Local Ollama offline. Falling back to Mistral…"
    assert fallback_events[2] == {"type": "token", "content": "Fallback response"}
