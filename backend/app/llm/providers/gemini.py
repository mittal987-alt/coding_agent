from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from google import genai
from google.genai import types

from app.llm.exceptions import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderError,
    ProviderTimeoutError,
    RateLimitError,
)
from app.llm.provider import (
    BaseLLMProvider,
    ChatMessage,
    ChatRequest,
    ChatResponse,
    FinishReason,
    MessageRole,
    StreamChunk,
    TokenUsage,
    ToolCall,
    ToolDefinition,
)


class GeminiProvider(BaseLLMProvider):
    """Google Gemini provider backed by the google-genai asynchronous client."""

    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 120.0,
        base_url: str | None = None,
    ) -> None:
        super().__init__(model="gemini-3.6-flash")
        self.api_key = api_key
        self.timeout = timeout
        self.base_url = base_url
        http_options = (
            types.HttpOptions(timeout=int(timeout * 1000), base_url=base_url)
            if base_url
            else types.HttpOptions(timeout=int(timeout * 1000))
        )
        self.client = genai.Client(
            api_key=api_key,
            http_options=http_options,
        )

    @property
    def provider_name(self) -> str:
        return "gemini"

    def _build_contents(self, request: ChatRequest) -> list[dict[str, Any]]:
        contents = []
        for message in request.messages:
            if message.role == MessageRole.SYSTEM:
                continue
            role = "model" if message.role == MessageRole.ASSISTANT else "user"
            contents.append(
                {
                    "role": role,
                    "parts": [{"text": message.content}],
                }
            )
        return contents

    @staticmethod
    def _system_instruction(request: ChatRequest) -> str | None:
        for message in request.messages:
            if message.role == MessageRole.SYSTEM:
                return message.content
        return None

    @staticmethod
    def _build_tools(
        tools: list[ToolDefinition],
    ) -> list[dict[str, Any]] | None:
        if not tools:
            return None
        return [
            {
                "function_declarations": [
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                    }
                    for tool in tools
                ]
            }
        ]

    def _build_request(self, request: ChatRequest) -> dict[str, Any]:
        config: dict[str, Any] = {
            "temperature": request.temperature,
            "top_p": request.top_p,
            "max_output_tokens": request.max_tokens,
            "stop_sequences": request.stop,
            "system_instruction": self._system_instruction(request),
            "tools": self._build_tools(request.tools),
        }
        return {
            "model": request.model,
            "contents": self._build_contents(request),
            "config": types.GenerateContentConfig(
                **{key: value for key, value in config.items() if value is not None}
            ),
        }

    async def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            response = await self.client.aio.models.generate_content(
                **self._build_request(request)
            )
        except Exception as exc:
            raise self._map_error(exc) from exc
        return self._parse_response(response, model=request.model)

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        try:
            response_stream = await self.client.aio.models.generate_content_stream(
                **self._build_request(request)
            )
            async for chunk in response_stream:
                text = getattr(chunk, "text", None) or ""
                if text:
                    yield StreamChunk(content=text)
                finish_reason = self._finish_reason(chunk)
                if finish_reason is not None:
                    yield StreamChunk(content="", finish_reason=finish_reason)
        except Exception as exc:
            raise self._map_error(exc) from exc

    def _parse_response(self, response: Any, *, model: str) -> ChatResponse:
        try:
            text = response.text or ""
        except (AttributeError, ValueError):
            text = ""
        tool_calls = self._parse_tool_calls(response)
        return ChatResponse(
            model=model,
            message=ChatMessage(
                role=MessageRole.ASSISTANT,
                content=text,
                tool_calls=tool_calls,
            ),
            finish_reason=self._finish_reason(response) or FinishReason.STOP,
            usage=self._parse_usage(response),
        )

    @staticmethod
    def _parse_tool_calls(response: Any) -> list[ToolCall]:
        calls = []
        for candidate in getattr(response, "candidates", []) or []:
            content = getattr(candidate, "content", None)
            for part in getattr(content, "parts", []) or []:
                function_call = getattr(part, "function_call", None)
                if function_call is None:
                    continue
                arguments = getattr(function_call, "args", {}) or {}
                if not isinstance(arguments, dict):
                    arguments = dict(arguments)
                name = function_call.name
                calls.append(
                    ToolCall(
                        id=name,
                        name=name,
                        arguments=arguments,
                    )
                )
        return calls

    @staticmethod
    def _parse_usage(response: Any) -> TokenUsage:
        usage = getattr(response, "usage_metadata", None)
        if usage is None:
            return TokenUsage()
        prompt_tokens = getattr(usage, "prompt_token_count", 0) or 0
        completion_tokens = getattr(usage, "candidates_token_count", 0) or 0
        return TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=getattr(usage, "total_token_count", None)
            or prompt_tokens + completion_tokens,
        )

    @staticmethod
    def _finish_reason(response: Any) -> FinishReason | None:
        candidates = getattr(response, "candidates", []) or []
        if not candidates:
            return None
        reason = str(getattr(candidates[0], "finish_reason", "")).upper()
        if reason.endswith("MAX_TOKENS"):
            return FinishReason.LENGTH
        if reason.endswith("SAFETY") or reason.endswith("BLOCKLIST"):
            return FinishReason.CONTENT_FILTER
        if reason.endswith("STOP"):
            return FinishReason.STOP
        return None

    async def embeddings(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = await self.client.aio.models.embed_content(
                model="text-embedding-004",
                contents=texts,
            )
        except Exception as exc:
            raise self._map_error(exc) from exc
        return [
            list(embedding.values)
            for embedding in response.embeddings or []
        ]

    async def health_check(self) -> bool:
        try:
            await self.client.aio.models.generate_content(
                model=self.model,
                contents="ping",
            )
        except Exception:
            return False
        return True

    async def available_models(self) -> list[str]:
        return [
            "gemini-2.5-pro",
            "gemini-3.6-flash",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
        ]

    @staticmethod
    def _map_error(error: Exception) -> Exception:
        message = str(error).lower()
        if "authentication" in message or "unauthorized" in message:
            return ProviderAuthenticationError(str(error))
        if "429" in message or "rate limit" in message:
            return RateLimitError(str(error))
        if "timeout" in message:
            return ProviderTimeoutError(str(error))
        if "503" in message or "unavailable" in message or "high demand" in message or "overloaded" in message or "connection" in message:
            return ProviderConnectionError(str(error))
        return ProviderError(str(error))
