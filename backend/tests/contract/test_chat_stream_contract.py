from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient

from app.agents.coder_loop import CoderLoopResult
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
        expected_types = (
            ["activity", "token", "done"]
            if legacy_path
            else ["activity", "mode", "token", "done"]
        )
        assert [event["type"] for event in events] == expected_types
        assert events[0] == {"type": "activity", "step": "Connecting to AI…"}
        token_index = 1 if legacy_path else 2
        done_index = token_index + 1
        if not legacy_path:
            assert events[1] == {"type": "mode", "mode": "ask"}
        assert events[token_index] == {"type": "token", "content": "Contract response"}
        expected_done_fields = {
            "type",
            "modified_files",
            "rejected_files",
            "pending_files",
            "changes_pending_approval",
            "phase",
        }
        if not legacy_path:
            expected_done_fields.add("run_id")
        assert set(events[done_index]) == expected_done_fields
        expected_done = {
            "type": "done",
            "modified_files": [],
            "rejected_files": [],
            "pending_files": [],
            "changes_pending_approval": False,
            "phase": "execute",
        }
        if not legacy_path:
            assert events[done_index]["run_id"]
            replay = client.get(
                f"/api/v1/projects/{test_project.id}/chat/runs/{events[done_index]['run_id']}",
                headers=auth_headers,
            )
            assert replay.status_code == 200
            assert replay.json()["messages"][-1]["content"] == "Hello"
            assert replay.json()["assistant_response"] == "Contract response"
        assert {key: value for key, value in events[done_index].items() if key != "run_id"} == expected_done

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
        "mode",
        "activity",
        "token",
        "done",
    ]
    assert fallback_events[1] == {"type": "mode", "mode": "ask"}
    assert (
        fallback_events[2]["step"] == "Local Ollama offline. Falling back to Mistral…"
    )
    assert fallback_events[3] == {"type": "token", "content": "Fallback response"}


def test_code_mode_runs_loop_in_temporary_workspace_and_returns_pending_files(
    tmp_path,
    monkeypatch,
):
    from app.api.v1 import chat

    original = tmp_path / "sample.py"
    original.write_text("value = 1\n", encoding="utf-8")

    class _FakeManager:
        registry = SimpleNamespace(providers=lambda: ["openai"])

    class _FakeCoderLoop:
        def __init__(self, manager):
            assert isinstance(manager, _FakeManager)

        async def run(self, **kwargs):
            workspace = kwargs["workspace"]
            (workspace / "sample.py").write_text("value = 2\n", encoding="utf-8")
            await kwargs["on_event"](
                {
                    "type": "tool_call",
                    "name": "edit_file",
                    "args_summary": '{"path": "sample.py"}',
                }
            )
            return CoderLoopResult(
                status="completed",
                final_answer="Updated the value.",
                steps=2,
                files_changed=["sample.py"],
            )

    monkeypatch.setattr(chat, "_project_llm_manager", lambda keys: _FakeManager())
    monkeypatch.setattr(chat, "_load_project_api_keys", lambda project_id: {})
    monkeypatch.setattr(chat, "_build_project_context", lambda project_id, messages: "")
    monkeypatch.setattr(chat.storage, "repository_path", lambda project_id: tmp_path)
    monkeypatch.setattr(chat, "CoderLoop", _FakeCoderLoop)

    response = asyncio.run(
        chat._shared_chat_stream_endpoint(
            chat.ChatRequestPayload(
                messages=[{"role": "user", "content": "Change the sample value"}],
                mode="code",
                model="gpt-4o-mini",
                project_id="test-project",
            )
        )
    )
    frames = asyncio.run(_read_streaming_response(response))

    events = [
        json.loads(frame.removeprefix("data: "))
        for frame in "\n\n".join(frames).split("\n\n")
        if frame.startswith("data: ")
    ]
    assert {"type": "mode", "mode": "code"} in events
    assert {
        "type": "tool_call",
        "name": "edit_file",
        "args_summary": '{"path": "sample.py"}',
    } in events
    assert original.read_text(encoding="utf-8") == "value = 1\n"
    done = next(event for event in events if event["type"] == "done")
    assert done["modified_files"] == []
    assert done["pending_files"][0]["path"] == "sample.py"
    assert done["pending_files"][0]["original_content"] == "value = 1\n"
    assert done["pending_files"][0]["content"] == "value = 2\n"


def test_chat_apply_requires_explicit_deletion_approval_and_can_undo(
    tmp_path,
    monkeypatch,
):
    from app.api.v1 import chat

    target = tmp_path / "remove_me.txt"
    target.write_text("keep for undo\n", encoding="utf-8")
    monkeypatch.setattr(chat.storage, "repository_path", lambda project_id: tmp_path)
    body = chat.ApplyFilesPayload(
        files=[{"path": "remove_me.txt", "content": "", "delete": True}]
    )

    blocked = asyncio.run(chat.apply_chat_files("test-project", body))
    assert blocked["rejected_files"][0]["reason"] == (
        "File deletion requires explicit approval."
    )
    assert target.read_text(encoding="utf-8") == "keep for undo\n"

    approved = asyncio.run(
        chat.apply_chat_files(
            "test-project",
            chat.ApplyFilesPayload(
                files=body.files,
                allow_deletions=True,
            ),
        )
    )
    assert approved["modified_files"] == ["remove_me.txt"]
    assert not target.exists()

    restored = asyncio.run(
        chat.undo_chat_files(
            "test-project",
            chat.UndoFilesPayload(paths=["remove_me.txt"]),
        )
    )
    assert restored["restored_files"] == ["remove_me.txt"]
    assert target.read_text(encoding="utf-8") == "keep for undo\n"


def test_auto_chat_mode_distinguishes_questions_from_coding_requests():
    from app.api.v1.chat import ChatRequestPayload, _classify_chat_mode

    question = ChatRequestPayload(
        messages=[{"role": "user", "content": "Explain what this repository does."}]
    )
    coding_request = ChatRequestPayload(
        messages=[{"role": "user", "content": "Fix the failing test."}]
    )
    assert _classify_chat_mode(question) == "ask"
    assert _classify_chat_mode(coding_request) == "code"


async def _read_streaming_response(response):
    return [
        frame.decode() if isinstance(frame, bytes) else frame
        async for frame in response.body_iterator
    ]
