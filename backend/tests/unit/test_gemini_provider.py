from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from google.genai import types
                           
from app.llm.provider import ChatMessage, ChatRequest, MessageRole
from app.llm.providers.gemini import GeminiProvider


@pytest.mark.asyncio
async def test_gemini_chat_uses_sdk_config_and_parses_response(monkeypatch):
    provider = GeminiProvider(api_key="test-key")
    response = SimpleNamespace(
        text="Mock Gemini response",
        candidates=[
            SimpleNamespace(
                finish_reason="STOP",
                content=SimpleNamespace(parts=[]),
            )
        ],
        usage_metadata=SimpleNamespace(
            prompt_token_count=3,
            candidates_token_count=4,
            total_token_count=7,
        ),
    )
    generate_content = AsyncMock(return_value=response)
    monkeypatch.setattr(
        provider.client.aio.models,
        "generate_content",
        generate_content,
    )
    request = ChatRequest(
        model="gemini-3.6-flash",
        messages=[
            ChatMessage(role=MessageRole.SYSTEM, content="Be concise."),
            ChatMessage(role=MessageRole.USER, content="Say hello."),
        ],
    )

    result = await provider.chat(request)

    generate_content.assert_awaited_once()
    call = generate_content.await_args.kwargs
    assert isinstance(call["config"], types.GenerateContentConfig)
    assert call["config"].system_instruction == "Be concise."
    assert call["contents"][0]["role"] == "user"
    assert result.message.content == "Mock Gemini response"
    assert result.usage.total_tokens == 7


@pytest.mark.asyncio
async def test_gemini_embeddings_use_mocked_sdk_response(monkeypatch):
    provider = GeminiProvider(api_key="test-key")
    embed_content = AsyncMock(
        return_value=SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=[0.1, 0.2]),
                SimpleNamespace(values=[0.3, 0.4]),
            ]
        )
    )
    monkeypatch.setattr(
        provider.client.aio.models,
        "embed_content",
        embed_content,
    )

    result = await provider.embeddings(["first", "second"])

    assert result == [[0.1, 0.2], [0.3, 0.4]]
    embed_content.assert_awaited_once_with(
        model="text-embedding-004",
        contents=["first", "second"],
    )


@pytest.mark.asyncio
async def test_gemini_stream_awaits_coroutine_and_yields_chunks(monkeypatch):
    provider = GeminiProvider(api_key="test-key")

    async def fake_async_iter():
        yield SimpleNamespace(text="Hello ", candidates=[])
        yield SimpleNamespace(text="world", candidates=[SimpleNamespace(finish_reason="STOP")])

    generate_content_stream = AsyncMock(return_value=fake_async_iter())
    monkeypatch.setattr(
        provider.client.aio.models,
        "generate_content_stream",
        generate_content_stream,
    )
    request = ChatRequest(
        model="gemini-3.6-flash",
        messages=[ChatMessage(role=MessageRole.USER, content="hi")],
    )

    chunks = [chunk async for chunk in provider.stream(request)]
    assert [c.content for c in chunks if c.content] == ["Hello ", "world"]


def test_mistral_and_openrouter_serialize_role_values():
    from app.llm.providers.mistral import MistralProvider
    from app.llm.providers.openrouter import OpenRouterProvider

    request = ChatRequest(
        model="mistral-small-latest",
        messages=[
            ChatMessage(role=MessageRole.SYSTEM, content="sys"),
            ChatMessage(role=MessageRole.USER, content="hi"),
            ChatMessage(role=MessageRole.ASSISTANT, content="ok"),
        ],
    )
    for cls in (MistralProvider, OpenRouterProvider):
        p = cls(api_key="test-key")
        built = p._build_messages(request)
        assert [m["role"] for m in built] == ["system", "user", "assistant"]
        assert all(type(m["role"]) is str for m in built)
