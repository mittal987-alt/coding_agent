from __future__ import annotations

from collections.abc import AsyncIterator

import pytest

from app.llm.manager import LLMManager
from app.llm.prompts import PromptBuilder, PromptRegistry
from app.llm.provider import (
    BaseLLMProvider,
    ChatMessage,
    ChatRequest,
    ChatResponse,
    MessageRole,
    StreamChunk,
)
from app.llm.exceptions import ModelNotFoundError
from app.llm.registry import LLMRegistry
from app.llm.router import LLMRouter, RouteRequest, TaskType
from app.llm.tokenizer import ModelInfo, Tokenizer


class _StreamingProvider(BaseLLMProvider):
    def __init__(self):
        super().__init__(model="gpt-4o-mini")
        self.requests: list[ChatRequest] = []

    @property
    def provider_name(self) -> str:
        return "openai"

    async def chat(self, request: ChatRequest) -> ChatResponse:
        raise NotImplementedError

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        self.requests.append(request)
        yield StreamChunk(content="first ")
        yield StreamChunk(content="second")

    async def embeddings(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    async def health_check(self) -> bool:
        return True

    async def available_models(self) -> list[str]:
        return ["gpt-4o-mini"]


@pytest.mark.asyncio
async def test_manager_stream_routes_model_and_emits_chunks_as_received():
    provider = _StreamingProvider()
    registry = LLMRegistry()
    registry.register(provider)
    router = LLMRouter(registry)
    manager = LLMManager(
        registry=registry,
        router=router,
        tokenizer=Tokenizer(
            ModelInfo(name="gpt-4o-mini", context_window=4096, max_output_tokens=512)
        ),
        prompt_builder=PromptBuilder(PromptRegistry()),
    )
    emitted: list[str] = []

    async def on_chunk(chunk: StreamChunk) -> None:
        emitted.append(chunk.content)

    result = await manager.stream(
        task=TaskType.CODING,
        messages=[ChatMessage(role=MessageRole.USER, content="Say hello.")],
        model="gpt-4o-mini",
        on_chunk=on_chunk,
    )

    assert [request.model for request in provider.requests] == ["gpt-4o-mini"]
    assert emitted == ["first ", "second"]
    assert result.message.content == "first second"


@pytest.mark.asyncio
async def test_router_does_not_silently_replace_an_unknown_requested_model():
    registry = LLMRegistry()
    registry.register(_StreamingProvider())
    router = LLMRouter(registry)

    with pytest.raises(ModelNotFoundError):
        await router.route(
            RouteRequest(task=TaskType.CODING, model="unregistered-model")
        )


def test_project_api_key_uses_request_scoped_provider(monkeypatch):
    from app.api.v1 import chat

    original_provider = _StreamingProvider()
    registry = LLMRegistry()
    registry.register(original_provider)
    base_manager = LLMManager(
        registry=registry,
        router=LLMRouter(registry),
        tokenizer=Tokenizer(
            ModelInfo(name="gpt-4o-mini", context_window=4096, max_output_tokens=512)
        ),
        prompt_builder=PromptBuilder(PromptRegistry()),
    )
    project_provider = _StreamingProvider()

    def build_project_provider(api_key: str):
        assert api_key == "project-only-key"
        return project_provider

    monkeypatch.setattr(chat.container, "llm_manager", base_manager)
    monkeypatch.setitem(chat._PROVIDER_BUILDERS, "openai", build_project_provider)

    request_manager = chat._project_llm_manager({"openai": "project-only-key"})

    assert request_manager is not base_manager
    assert request_manager.registry.get("openai") is project_provider
    assert base_manager.registry.get("openai") is original_provider


def test_provider_errors_redact_project_keys_and_common_secret_formats():
    from app.api.v1.chat import _redact_provider_error

    error_message = _redact_provider_error(
        "project-only-key rejected; token sk-secret-token was rejected",
        {"openai": "project-only-key"},
    )

    assert error_message == "***REDACTED*** rejected; token ***REDACTED*** was rejected"
