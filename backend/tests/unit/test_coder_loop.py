from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from app.agent_tools import AgentToolset
from app.agents.coder_loop import CoderLoop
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
    ToolCall,
)
from app.llm.registry import LLMRegistry
from app.llm.router import LLMRouter
from app.llm.tokenizer import ModelInfo, Tokenizer


class _ScriptedProvider(BaseLLMProvider):
    def __init__(
        self,
        responses: list[ChatResponse],
        *,
        provider_name: str = "openai",
        model: str = "test-model",
        delay: float = 0,
    ):
        super().__init__(model)
        self.responses = responses
        self.name = provider_name
        self.delay = delay
        self.requests: list[ChatRequest] = []

    @property
    def provider_name(self) -> str:
        return self.name

    async def chat(self, request: ChatRequest) -> ChatResponse:
        self.requests.append(request)
        if self.delay:
            await asyncio.sleep(self.delay)
        return self.responses.pop(0)

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        yield StreamChunk(content="")

    async def embeddings(self, texts: list[str]) -> list[list[float]]:
        return []

    async def health_check(self) -> bool:
        return True

    async def available_models(self) -> list[str]:
        return [self.model]


def _turn(
    content: str = "",
    *,
    calls: list[ToolCall] | None = None,
) -> ChatResponse:
    return ChatResponse(
        model="test-model",
        message=ChatMessage(
            role=MessageRole.ASSISTANT,
            content=content,
            tool_calls=calls or [],
        ),
        finish_reason=FinishReason.TOOL_CALL if calls else FinishReason.STOP,
    )


def _manager(provider: _ScriptedProvider) -> LLMManager:
    registry = LLMRegistry()
    registry.register(provider)
    return LLMManager(
        registry=registry,
        router=LLMRouter(registry),
        tokenizer=Tokenizer(
            ModelInfo(name=provider.model, context_window=4096, max_output_tokens=512)
        ),
        prompt_builder=PromptBuilder(PromptRegistry()),
    )


def _messages(request: str) -> list[ChatMessage]:
    return [
        ChatMessage(role=MessageRole.SYSTEM, content="Test coding system prompt."),
        ChatMessage(role=MessageRole.USER, content=request),
    ]


@pytest.mark.asyncio
async def test_native_tool_calls_run_and_return_a_final_answer(tmp_path):
    source = tmp_path / "sample.py"
    source.write_text("answer = 42\n", encoding="utf-8")
    provider = _ScriptedProvider(
        [
            _turn(
                calls=[
                    ToolCall(
                        id="call-1",
                        name="read_file",
                        arguments={"path": "sample.py"},
                    )
                ]
            ),
            _turn("The file sets answer to 42."),
        ]
    )
    toolset = AgentToolset(tmp_path)
    events: list[dict] = []

    async def on_event(event):
        events.append(event)

    result = await CoderLoop(_manager(provider)).run(
        workspace=tmp_path,
        messages=_messages("Explain the answer."),
        model=provider.model,
        toolset=toolset,
        on_event=on_event,
    )

    assert result.status == "completed"
    assert result.final_answer == "The file sets answer to 42."
    assert result.steps == 2
    assert provider.requests[0].tools
    assert [event["type"] for event in events] == ["tool_call", "tool_result"]


@pytest.mark.asyncio
async def test_repeated_identical_tool_call_is_not_executed_twice(tmp_path):
    provider = _ScriptedProvider(
        [
            _turn(
                calls=[
                    ToolCall(
                        id="first",
                        name="read_file",
                        arguments={"path": "missing.txt"},
                    )
                ]
            ),
            _turn(
                calls=[
                    ToolCall(
                        id="second",
                        name="read_file",
                        arguments={"path": "missing.txt"},
                    )
                ]
            ),
            _turn("I cannot proceed because the file is missing."),
        ]
    )

    result = await CoderLoop(_manager(provider)).run(
        workspace=tmp_path,
        messages=_messages("Inspect the missing file."),
        model=provider.model,
        toolset=AgentToolset(tmp_path),
    )

    assert result.status == "stuck"
    assert len(result.tool_calls) == 1
    assert len(provider.requests) == 3
    assert "missing" in result.final_answer


@pytest.mark.asyncio
async def test_step_cap_stops_a_loop_that_keeps_making_progress_calls(tmp_path):
    (tmp_path / "one.txt").write_text("one", encoding="utf-8")
    (tmp_path / "two.txt").write_text("two", encoding="utf-8")
    provider = _ScriptedProvider(
        [
            _turn(
                calls=[
                    ToolCall(
                        id="one",
                        name="read_file",
                        arguments={"path": "one.txt"},
                    )
                ]
            ),
            _turn(
                calls=[
                    ToolCall(
                        id="two",
                        name="read_file",
                        arguments={"path": "two.txt"},
                    )
                ]
            ),
        ]
    )

    result = await CoderLoop(_manager(provider), max_steps=2).run(
        workspace=tmp_path,
        messages=_messages("Inspect the source files."),
        model=provider.model,
        toolset=AgentToolset(tmp_path),
    )

    assert result.status == "step_limit"
    assert result.steps == 2
    assert len(result.tool_calls) == 2
    assert "Tools tried" in result.final_answer


@pytest.mark.asyncio
async def test_wall_clock_timeout_stops_a_slow_model_call(tmp_path):
    provider = _ScriptedProvider([_turn("late answer")], delay=0.1)

    result = await CoderLoop(
        _manager(provider),
        wall_clock_timeout=0.01,
    ).run(
        workspace=tmp_path,
        messages=_messages("Answer quickly."),
        model=provider.model,
        toolset=AgentToolset(tmp_path),
    )

    assert result.status == "timeout"
    assert "timeout" in result.final_answer


@pytest.mark.asyncio
async def test_token_budget_stops_before_calling_the_model(tmp_path):
    provider = _ScriptedProvider([_turn("unused")])

    result = await CoderLoop(_manager(provider), token_budget=1).run(
        workspace=tmp_path,
        messages=_messages("Explain this repository."),
        model=provider.model,
        toolset=AgentToolset(tmp_path),
    )

    assert result.status == "token_budget"
    assert result.steps == 0
    assert not provider.requests


@pytest.mark.asyncio
async def test_json_fallback_parses_actions_and_final_turns(tmp_path):
    source = tmp_path / "sample.py"
    source.write_text("answer = 1\n", encoding="utf-8")
    provider = _ScriptedProvider(
        [
            _turn(
                '{"action":{"name":"edit_file","arguments":'
                '{"path":"sample.py","old_text":"answer = 1","new_text":"answer = 2"}}}'
            ),
            _turn('{"final":"Updated sample.py and verified the change."}'),
        ],
        provider_name="ollama",
    )

    result = await CoderLoop(_manager(provider)).run(
        workspace=tmp_path,
        messages=_messages("Change answer to 2."),
        model=provider.model,
        toolset=AgentToolset(tmp_path),
    )

    assert result.status == "completed"
    assert source.read_text(encoding="utf-8") == "answer = 2\n"
    assert result.final_answer == "Updated sample.py and verified the change."
    assert result.files_changed == ["sample.py"]
    assert len(result.patches) == 1
    assert result.file_changes[0]["before"] == "answer = 1\n"
    assert result.file_changes[0]["after"] == "answer = 2\n"
    assert not provider.requests[0].tools


@pytest.mark.asyncio
async def test_large_request_streams_plan_before_editing(tmp_path):
    source = tmp_path / "sample.py"
    source.write_text("answer = 1\n", encoding="utf-8")
    provider = _ScriptedProvider(
        [
            _turn(
                '{"plan":"Inspect the project and update the answer safely.",'
                '"action":{"name":"edit_file","arguments":'
                '{"path":"sample.py","old_text":"answer = 1","new_text":"answer = 2"}}}'
            ),
            _turn(
                '{"action":{"name":"edit_file","arguments":'
                '{"path":"sample.py","old_text":"answer = 1","new_text":"answer = 2"}}}'
            ),
            _turn('{"final":"The update is complete."}'),
        ],
        provider_name="ollama",
    )
    events: list[dict] = []

    async def on_event(event):
        events.append(event)

    result = await CoderLoop(_manager(provider)).run(
        workspace=tmp_path,
        messages=_messages("Refactor across the whole repo to update answer."),
        model=provider.model,
        toolset=AgentToolset(tmp_path),
        on_event=on_event,
    )

    event_types = [event["type"] for event in events]
    assert result.status == "completed"
    assert event_types.index("plan") < event_types.index("tool_call")
    assert source.read_text(encoding="utf-8") == "answer = 2\n"


@pytest.mark.asyncio
async def test_loop_stops_after_configured_test_fix_attempts(tmp_path, monkeypatch):
    from app.terminal.models import CommandResult, CommandStatus
    from app.testing.models import TestSuite

    source = tmp_path / "sample.py"
    source.write_text("answer = 1\n", encoding="utf-8")
    provider = _ScriptedProvider(
        [
            _turn(
                calls=[
                    ToolCall(
                        id="edit-1",
                        name="edit_file",
                        arguments={
                            "path": "sample.py",
                            "old_text": "answer = 1",
                            "new_text": "answer = 2",
                        },
                    )
                ]
            ),
            _turn(
                calls=[
                    ToolCall(
                        id="edit-2",
                        name="edit_file",
                        arguments={
                            "path": "sample.py",
                            "old_text": "answer = 2",
                            "new_text": "answer = 3",
                        },
                    )
                ]
            ),
            _turn(
                calls=[
                    ToolCall(
                        id="edit-3",
                        name="edit_file",
                        arguments={
                            "path": "sample.py",
                            "old_text": "answer = 3",
                            "new_text": "answer = 4",
                        },
                    )
                ]
            ),
        ]
    )
    toolset = AgentToolset(tmp_path)
    monkeypatch.setattr(toolset.test_detector, "detect", lambda _: TestSuite.PYTEST)

    async def failing_tests(_):
        return CommandResult(
            command="pytest",
            exit_code=1,
            stdout="1 failed",
            stderr="",
            status=CommandStatus.FAILED,
        )

    monkeypatch.setattr(toolset.test_executor, "run_pytest", failing_tests)

    result = await CoderLoop(_manager(provider), max_fix_attempts=3).run(
        workspace=tmp_path,
        messages=_messages("Fix the failing test."),
        model=provider.model,
        toolset=toolset,
    )

    assert result.status == "fix_attempt_limit"
    assert result.steps == 3
    assert result.test_result == {
        "passed": False,
        "summary": "1 failed",
        "suite": "pytest",
    }
    assert source.read_text(encoding="utf-8") == "answer = 4\n"


@pytest.mark.asyncio
async def test_sensitive_values_are_redacted_before_provider_calls(tmp_path):
    provider = _ScriptedProvider([_turn("Done.")])

    result = await CoderLoop(_manager(provider)).run(
        workspace=tmp_path,
        messages=_messages("My key is project-private-value. Answer briefly."),
        model=provider.model,
        toolset=AgentToolset(tmp_path),
        sensitive_values=["project-private-value"],
    )

    assert result.status == "completed"
    sent_messages = "\n".join(
        message.content for message in provider.requests[0].messages
    )
    assert "project-private-value" not in sent_messages
    assert "***REDACTED***" in sent_messages
