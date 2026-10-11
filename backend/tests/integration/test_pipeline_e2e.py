from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess

import pytest

from app.bootstrap.providers import build_memory_manager
from app.graph.state import AgentState
from app.indexers.index_builder import IndexBuilder
from app.retrieval.vector_retriever import KeywordVectorRetriever
from tests.fakes.fake_llm import DEFAULT_RESPONSES, FakeChatModel

SAMPLE_REPO = os.path.join(os.path.dirname(__file__), "..", "fixtures", "sample_repo")


def _prepare_repo(tmp_path):
    repo = tmp_path / "sample"
    shutil.copytree(SAMPLE_REPO, repo)
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Pipeline Test"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "config", "user.email", "pipeline@example.invalid"],
        check=True,
    )
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-m", "test: initial fixture"],
        check=True,
        capture_output=True,
    )
    return repo


async def _execute(repo, llm, *, workflow_id=None):
    from app.graph.workflow import AIWorkflow

    workflow = AIWorkflow(
        llm=llm,
        repository=IndexBuilder(),
        retriever=KeywordVectorRetriever(),
        memory_manager=build_memory_manager(),
        enable_hitl=False,
    )
    nodes = []
    final_state = None
    async for node_name, state_update in workflow.stream(
        user_request="fix the failing test",
        workspace_id=1,
        workspace_path=str(repo.resolve()),
        workflow_id=workflow_id,
    ):
        nodes.append(node_name)
        final_state = (
            AgentState.model_validate(state_update)
            if isinstance(state_update, dict)
            else state_update
        )
    return nodes, final_state


@pytest.mark.asyncio
async def test_fake_pipeline_fixes_tests_and_commits(tmp_path):
    repo = _prepare_repo(tmp_path)

    nodes, state = await _execute(repo, FakeChatModel())

    assert (repo / "calculator.py").read_text(encoding="utf-8").find("return left + right") >= 0
    assert state.tests_passed is True
    assert state.commit_hash
    assert state.response
    assert nodes == [
        "supervisor",
        "planner",
        "repository",
        "retriever",
        "coder",
        "reviewer",
        "terminal",
        "tester",
        "git",
        "memory",
        "responder",
    ]


@pytest.mark.asyncio
async def test_fake_pipeline_retries_after_first_edit_fails(tmp_path):
    repo = _prepare_repo(tmp_path)
    responses = dict(DEFAULT_RESPONSES)
    responses["coder"] = [
        json.dumps(
            {
                "summary": "Keep the incorrect implementation.",
                "edits": [
                    {
                        "path": "calculator.py",
                        "edit_type": "modify",
                        "content": "def add(left: int, right: int) -> int:\n    return left - right\n",
                        "explanation": "First attempt.",
                    }
                ],
            }
        ),
        DEFAULT_RESPONSES["coder"],
    ]
    responses["evaluator"] = json.dumps(
        {
            "passed": False,
            "should_retry": True,
            "retry_count": 1,
            "failure_reason": "Addition still subtracts.",
            "extracted_traceback": "assert 2 == 5",
            "feedback_for_coder": "Return left + right.",
        }
    )

    nodes, state = await _execute(repo, FakeChatModel(responses=responses))

    assert (repo / "calculator.py").read_text(encoding="utf-8").find("return left + right") >= 0
    assert state.tests_passed is True
    assert state.retry_count == 1
    assert state.commit_hash
    assert nodes.count("coder") == 2
    assert nodes.count("evaluator") == 1


@pytest.mark.llm
@pytest.mark.asyncio
@pytest.mark.skipif(
    not any(
        os.getenv(name)
        for name in (
            "OPENAI_API_KEY",
            "ANTHROPIC_API_KEY",
            "GEMINI_API_KEY",
            "MISTRAL_API_KEY",
            "OPENROUTER_API_KEY",
        )
    ),
    reason="No live LLM API key is configured.",
)
async def test_real_llm_pipeline_fixes_sample_repo(tmp_path):
    from app.bootstrap.container import ApplicationContainer
    from app.bootstrap.providers import initialize_providers

    repo = _prepare_repo(tmp_path)
    container = ApplicationContainer()
    initialize_providers(container)
    nodes, state = await _execute(repo, container.resolve("llm_chat"))

    assert "tester" in nodes
    assert state.tests_passed is True


@pytest.mark.asyncio
async def test_stream_hitl_pauses_before_terminal_and_git_then_resumes(tmp_path, monkeypatch):
    from app.bootstrap.container import container
    from app.api.v1 import stream

    repo = _prepare_repo(tmp_path)

    class MemoryCheckpoints:
        saved = None

        def save(self, workflow_id, state):
            self.saved = AgentState.model_validate(
                state.model_dump(exclude={"repository"})
            )

        def load(self, workflow_id):
            if self.saved is None:
                return None
            return AgentState.model_validate(self.saved.model_dump())

    checkpoints = MemoryCheckpoints()
    monkeypatch.setattr(stream, "_checkpoint_manager", checkpoints)
    monkeypatch.setitem(container._services, "llm_chat", FakeChatModel())
    monkeypatch.setitem(container._services, "repository_manager", IndexBuilder())
    monkeypatch.setitem(container._services, "vector_retriever", KeywordVectorRetriever())
    monkeypatch.setitem(container._services, "memory_manager", build_memory_manager())

    workflow_id = "hitl-test"
    await stream._run_workflow_background(
        workflow_id=workflow_id,
        user_request="fix the failing test",
        workspace_id=1,
        conversation_id=None,
        enable_hitl=True,
        initial_state=AgentState(
            user_request="fix the failing test",
            workspace_id=1,
            workspace_path=str(repo.resolve()),
        ),
    )
    assert checkpoints.saved.hitl_node_id == "terminal"

    checkpoints.saved.hitl_pending = False
    checkpoints.saved.hitl_approved = True
    await stream.resume_workflow_from_checkpoint(workflow_id)
    resumed_events = [
        (event.get("type"), event.get("node_id"), event.get("error"))
        for event in stream.get_or_create_queue(workflow_id)._queue
    ]
    assert checkpoints.saved.hitl_node_id == "git", list(
        resumed_events[-10:]
    )

    checkpoints.saved.hitl_pending = False
    checkpoints.saved.hitl_approved = True
    await stream.resume_workflow_from_checkpoint(workflow_id)

    events = []
    queue = stream.get_or_create_queue(workflow_id)
    while not queue.empty():
        events.append(queue.get_nowait()["type"])
    assert "node_started" in events
    assert "node_completed" in events
    assert "hitl_interrupt" in events
    assert "workflow_done" in events


@pytest.mark.asyncio
async def test_stream_start_publishes_node_and_completion_events(tmp_path, monkeypatch):
    from app.bootstrap.container import container
    from app.api.v1 import stream
    from app.utils.storage_manager import StorageManager

    repo = _prepare_repo(tmp_path)
    monkeypatch.setitem(container._services, "llm_chat", FakeChatModel())
    monkeypatch.setitem(container._services, "repository_manager", IndexBuilder())
    monkeypatch.setitem(container._services, "vector_retriever", KeywordVectorRetriever())
    monkeypatch.setitem(container._services, "memory_manager", build_memory_manager())
    monkeypatch.setattr(
        StorageManager,
        "repository_path",
        lambda self, workspace_id: repo,
    )

    started = await stream.start_workflow(
        stream.WorkflowStartRequest(
            user_request="fix the failing test",
            workspace_id=25,
            enable_hitl=False,
        )
    )
    queue = stream.get_or_create_queue(started.workflow_id)
    event_types = []
    while "workflow_done" not in event_types:
        event = await asyncio.wait_for(queue.get(), timeout=30)
        event_types.append(event["type"])

    assert "node_started" in event_types
    assert "node_completed" in event_types
    assert event_types[-1] == "workflow_done"


def test_stream_start_http_endpoint_emits_sse_events(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.bootstrap.container import container
    from app.utils.storage_manager import StorageManager
    from app.bootstrap import startup
    from main import app

    repo = _prepare_repo(tmp_path)
    monkeypatch.setitem(container._services, "llm_chat", FakeChatModel())
    monkeypatch.setitem(container._services, "repository_manager", IndexBuilder())
    monkeypatch.setitem(container._services, "vector_retriever", KeywordVectorRetriever())
    monkeypatch.setitem(container._services, "memory_manager", build_memory_manager())
    monkeypatch.setattr(
        StorageManager,
        "repository_path",
        lambda self, workspace_id: repo,
    )
    monkeypatch.setattr(startup, "initialize_providers", lambda app_container: None)

    with TestClient(app) as client:
        start = client.post(
            "/api/v1/stream/start",
            json={
                "user_request": "fix the failing test",
                "workspace_id": 26,
                "enable_hitl": False,
            },
        )
        assert start.status_code == 200

        events = client.get(start.json()["stream_url"])
        assert events.status_code == 200
        assert "event: node_started" in events.text
        assert "event: node_completed" in events.text
        assert "event: workflow_done" in events.text
