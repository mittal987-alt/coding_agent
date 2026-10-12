from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from pydantic import ConfigDict

from app.llm.manager import LLMManager
from app.llm.provider import ChatMessage, MessageRole, ToolDefinition
from app.llm.router import TaskType


class LLMManagerChatModel(BaseChatModel):
    """Adapt the application's provider-routed manager to LangChain's chat API."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    manager: Any
    model_name: str = "gpt-4o-mini"

    def __init__(
        self, manager: LLMManager, model_name: str = "gpt-4o-mini", **kwargs: Any
    ):
        super().__init__(manager=manager, model_name=model_name, **kwargs)

    @property
    def _llm_type(self) -> str:
        return "llm-manager-adapter"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        raise NotImplementedError("LLMManagerChatModel supports async invocation only.")

    def bind_tools(
        self,
        tools: Sequence[ToolDefinition | dict[str, Any]],
        *,
        tool_choice: Any = None,
        **kwargs: Any,
    ) -> Runnable:
        if tool_choice not in (None, "auto"):
            raise ValueError("Only automatic tool selection is supported.")
        definitions = [
            tool
            if isinstance(tool, ToolDefinition)
            else ToolDefinition.model_validate(tool)
            for tool in tools
        ]
        return self.bind(tools=definitions, **kwargs)

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        role_map = {
            "system": MessageRole.SYSTEM,
            "human": MessageRole.USER,
            "ai": MessageRole.ASSISTANT,
            "tool": MessageRole.TOOL,
        }
        provider_messages = []
        for message in messages:
            if message.type not in role_map:
                raise ValueError(f"Unsupported LangChain message type: {message.type}")
            content = (
                message.content
                if isinstance(message.content, str)
                else "".join(
                    str(block.get("text", ""))
                    for block in message.content
                    if isinstance(block, dict)
                )
            )
            provider_messages.append(
                ChatMessage(
                    role=role_map[message.type],
                    content=content,
                    name=getattr(message, "name", None),
                )
            )
        tools = [
            tool
            if isinstance(tool, ToolDefinition)
            else ToolDefinition.model_validate(tool)
            for tool in kwargs.get("tools", [])
        ]
        response = await self.manager.chat(
            task=TaskType.CODING,
            messages=provider_messages,
            model=self.model_name,
            temperature=kwargs.get("temperature", 0.2),
            max_tokens=kwargs.get("max_tokens"),
            tools=tools,
            use_cache=not tools,
        )
        usage = response.usage
        usage_data = {
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
        }
        return ChatResult(
            generations=[
                ChatGeneration(
                    message=AIMessage(
                        content=response.message.content or "",
                        tool_calls=[
                            {
                                "name": call.name,
                                "args": call.arguments,
                                "id": call.id,
                            }
                            for call in response.message.tool_calls
                        ],
                        usage_metadata={
                            "input_tokens": usage_data["prompt_tokens"],
                            "output_tokens": usage_data["completion_tokens"],
                            "total_tokens": usage_data["total_tokens"],
                        },
                    )
                )
            ],
            llm_output={"token_usage": usage_data},
        )
