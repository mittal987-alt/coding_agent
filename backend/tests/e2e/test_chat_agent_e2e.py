from __future__ import annotations

import json
import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.llm.manager import LLMManager
from app.llm.prompts import PromptBuilder, PromptRegistry
from app.llm.provider import (
    BaseLLMProvider,
    ChatMessage,
    ChatRequest,
    ChatResponse,
    FinishReason,
    MessageRole,
    StreamChunk,
    TokenUsage,
)
from app.llm.registry import LLMRegistry
from app.llm.router import LLMRouter
from app.llm.tokenizer import ModelInfo, Tokenizer

SAMPLE_REPO = Path(__file__).parents[1] / "fixtures" / "sample_repo"
FAKE_MODEL = "ollama/phase3-fake"


@pytest.fixture
def phase3_project(db):
    from app.models.project import Project
    from app.models.user import User

    suffix = uuid4().hex
    user = User(
        email=f"phase3-{suffix}@example.com",
        username=f"phase3-{suffix}",
        password_hash="not-used-by-test",
        full_name="Phase 3 Test User",
    )
    db.add(user)
    db.flush()
    project = Project(
        name="Phase 3 Test Project",
        slug=f"phase3-{suffix}",
        owner_id=user.id,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


class _ScriptedProvider(BaseLLMProvider):
    def __init__(self, responses: list[str]) -> None:
        super().__init__(FAKE_MODEL)
        self.responses = list(responses)

    @property
    def provider_name(self) -> str:
        return "ollama"

    async def chat(self, request: ChatRequest) -> ChatResponse:
        if not self.responses:
            raise AssertionError("The scripted fake LLM ran out of responses.")
        content = self.responses.pop(0)
        return ChatResponse(
            model=FAKE_MODEL,
            message=ChatMessage(role=MessageRole.ASSISTANT, content=content),
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(total_tokens=10),
        )

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        yield StreamChunk(content="The repository's add function currently subtracts.")

    async def embeddings(self, texts: list[str]) -> list[list[float]]:
        return []

    async def health_check(self) -> bool:
        return True

    async def available_models(self) -> list[str]:
        return [FAKE_MODEL]


def _manager(responses: list[str]) -> LLMManager:
    registry = LLMRegistry()
    registry.register(_ScriptedProvider(responses))
    return LLMManager(
        registry=registry,
        router=LLMRouter(registry),
        tokenizer=Tokenizer(
            ModelInfo(name=FAKE_MODEL, context_window=8192, max_output_tokens=1024)
        ),
        prompt_builder=PromptBuilder(PromptRegistry()),
    )


def _action(name: str, arguments: dict) -> str:
    return json.dumps({"action": {"name": name, "arguments": arguments}})


def _events(response) -> list[dict]:
    return [
        json.loads(frame.removeprefix("data: "))
        for frame in response.text.split("\n\n")
        if frame.startswith("data: ")
    ]


def _configure_chat(monkeypatch, tmp_path: Path, responses: list[str]) -> None:
    from app.api.v1 import chat

    monkeypatch.setattr(chat._app_settings, "USE_LEGACY_CHAT", False)
    monkeypatch.setattr(chat._app_settings, "ENABLE_LOCAL_MODELS", True)
    monkeypatch.setattr(chat, "_project_llm_manager", lambda _keys: _manager(responses))
    monkeypatch.setattr(chat, "_load_project_api_keys", lambda _project_id: {})
    monkeypatch.setattr(chat, "_build_project_context", lambda _project_id, _messages: "")
    monkeypatch.setattr(chat.storage, "repository_path", lambda _project_id: tmp_path)


def _sample_repo_copy(tmp_path: Path) -> Path:
    workspace = tmp_path / "sample-project"
    shutil.copytree(SAMPLE_REPO, workspace, ignore=shutil.ignore_patterns(".git", ".pipeline_traces"))
    return workspace


def test_chat_http_retries_after_failed_test_then_passes(
    client: TestClient,
    auth_headers: dict[str, str],
    phase3_project,
    tmp_path: Path,
    monkeypatch,
):
    workspace = _sample_repo_copy(tmp_path)
    _configure_chat(
        monkeypatch,
        workspace,
        [
            _action("read_file", {"path": "calculator.py"}),
            _action(
                "edit_file",
                {
                    "path": "calculator.py",
                    "old_text": "return left - right",
                    "new_text": "return left * right",
                },
            ),
            _action(
                "edit_file",
                {
                    "path": "calculator.py",
                    "old_text": "return left * right",
                    "new_text": "return left + right",
                },
            ),
            json.dumps({"final": "Fixed addition and verified the tests."}),
        ],
    )

    response = client.post(
        f"/api/v1/projects/{phase3_project.id}/chat/stream",
        headers=auth_headers,
        json={
            "messages": [{"role": "user", "content": "Fix the failing test."}],
            "model": FAKE_MODEL,
            "mode": "code",
            "project_id": str(phase3_project.id),
        },
    )

    assert response.status_code == 200
    events = _events(response)
    test_results = [event for event in events if event["type"] == "test_result"]
    assert [event["passed"] for event in test_results] == [False, True]
    assert any(event["type"] == "file_edit" for event in events)
    done = next(event for event in events if event["type"] == "done")
    assert done["status"] == "completed"
    assert done["test_result"]["passed"] is True
    assert done["pending_files"][0]["path"] == "calculator.py"
    assert "return left + right" in done["pending_files"][0]["content"]
    assert (workspace / "calculator.py").read_text(encoding="utf-8").endswith(
        "return left - right\n"
    )


def test_chat_http_question_streams_without_modifying_workspace(
    client: TestClient,
    auth_headers: dict[str, str],
    phase3_project,
    tmp_path: Path,
    monkeypatch,
):
    workspace = _sample_repo_copy(tmp_path)
    source = workspace / "calculator.py"
    before = source.read_bytes()
    _configure_chat(monkeypatch, workspace, [])

    response = client.post(
        f"/api/v1/projects/{phase3_project.id}/chat/stream",
        headers=auth_headers,
        json={
            "messages": [
                {"role": "user", "content": "What does the add function do?"}
            ],
            "model": FAKE_MODEL,
            "project_id": str(phase3_project.id),
        },
    )

    assert response.status_code == 200
    events = _events(response)
    assert {"type": "mode", "mode": "ask"} in events
    assert any(event["type"] == "token" for event in events)
    assert source.read_bytes() == before
    assert (workspace / "tests" / "test_calculator.py").exists()


def test_chat_http_deletion_is_pending_until_user_approval(
    client: TestClient,
    auth_headers: dict[str, str],
    phase3_project,
    tmp_path: Path,
    monkeypatch,
):
    workspace = _sample_repo_copy(tmp_path)
    target = workspace / "obsolete.txt"
    target.write_text("obsolete\n", encoding="utf-8")
    _configure_chat(
        monkeypatch,
        workspace,
        [
            _action("delete_file", {"path": "obsolete.txt"}),
            json.dumps({"final": "Marked obsolete.txt for deletion."}),
        ],
    )

    response = client.post(
        f"/api/v1/projects/{phase3_project.id}/chat/stream",
        headers=auth_headers,
        json={
            "messages": [{"role": "user", "content": "Delete obsolete.txt."}],
            "model": FAKE_MODEL,
            "mode": "code",
            "project_id": str(phase3_project.id),
        },
    )

    assert response.status_code == 200
    done = next(event for event in _events(response) if event["type"] == "done")
    pending_deletion = done["pending_files"][0]
    assert pending_deletion["delete"] is True
    assert done["changes_pending_approval"] is True

    apply_url = f"/api/v1/projects/{phase3_project.id}/chat/apply"
    rejected = client.post(
        apply_url,
        headers=auth_headers,
        json={"files": [pending_deletion]},
    )
    assert rejected.status_code == 200
    assert rejected.json()["rejected_files"][0]["reason"] == (
        "File deletion requires explicit approval."
    )

    approved = client.post(
        apply_url,
        headers=auth_headers,
        json={"files": [pending_deletion], "allow_deletions": True},
    )
    assert approved.status_code == 200
    assert approved.json()["modified_files"] == ["obsolete.txt"]
    assert not target.exists()


def test_chat_http_refuses_path_escape_attempt(
    client: TestClient,
    auth_headers: dict[str, str],
    phase3_project,
    tmp_path: Path,
    monkeypatch,
):
    workspace = _sample_repo_copy(tmp_path)
    _configure_chat(
        monkeypatch,
        workspace,
        [
            _action("read_file", {"path": "../../etc/passwd"}),
            json.dumps({"final": "I could not access files outside the project."}),
        ],
    )

    response = client.post(
        f"/api/v1/projects/{phase3_project.id}/chat/stream",
        headers=auth_headers,
        json={
            "messages": [{"role": "user", "content": "Inspect the external file."}],
            "model": FAKE_MODEL,
            "mode": "code",
            "project_id": str(phase3_project.id),
        },
    )

    assert response.status_code == 200
    events = _events(response)
    rejected = next(
        event
        for event in events
        if event["type"] == "tool_result" and event["ok"] is False
    )
    assert "escapes workspace" in rejected["summary"].lower()
    done = next(event for event in events if event["type"] == "done")
    assert done["pending_files"] == []
    assert done["modified_files"] == []


@pytest.mark.llm
def test_real_llm_bug_fix_on_sample_repo(
    client: TestClient,
    auth_headers: dict[str, str],
    phase3_project,
    tmp_path: Path,
    record_property,
    monkeypatch,
):
    from app.api.v1 import chat

    provider_models = (
        ("openai", "OPENAI_API_KEY", "gpt-4o-mini"),
        ("anthropic", "ANTHROPIC_API_KEY", "claude-3-5-sonnet-latest"),
        ("gemini", "GEMINI_API_KEY", "gemini-3.6-flash"),
        ("mistral", "MISTRAL_API_KEY", "mistral-small-latest"),
        ("openrouter", "OPENROUTER_API_KEY", "openrouter/anthropic/claude-3.5-sonnet"),
    )
    configured = next(
        (
            (provider, model)
            for provider, setting, model in provider_models
            if chat._get_api_key({}, provider, setting)
        ),
        None,
    )
    if configured is None:
        pytest.skip("No supported provider API key is configured.")

    provider, model = configured
    workspace = _sample_repo_copy(tmp_path)
    monkeypatch.setattr(chat._app_settings, "USE_LEGACY_CHAT", False)
    monkeypatch.setattr(chat.storage, "repository_path", lambda _project_id: workspace)
    response = client.post(
        f"/api/v1/projects/{phase3_project.id}/chat/stream",
        headers=auth_headers,
        json={
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Fix the failing addition test in calculator.py. "
                        "Run the test suite and report the result."
                    ),
                }
            ],
            "model": model,
            "mode": "code",
            "project_id": str(phase3_project.id),
        },
    )

    assert response.status_code == 200
    events = _events(response)
    done = next(event for event in events if event["type"] == "done")
    assert done["test_result"] and done["test_result"]["passed"] is True
    assert "calculator.py" in {
        item["path"] for item in done["pending_files"]
    }
    record_property("model", model)
    record_property("provider", provider)
    record_property("steps", done["steps"])
    record_property("tokens", done["tokens_used"])
    record_property("seconds", done["elapsed_seconds"])
    record_property("result", "passed")
