from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ConfigDict

from app.llm.manager import LLMManager
from app.llm.provider import ChatMessage, MessageRole
from app.llm.router import TaskType


class LLMManagerChatModel(BaseChatModel):
    """Adapt the application's provider-routed manager to LangChain's chat API."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    manager: Any
    model_name: str = "gpt-4o-mini"

    def __init__(self, manager: LLMManager, model_name: str = "gpt-4o-mini", **kwargs: Any):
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
        provider_messages = [
            ChatMessage(
                role=role_map[message.type],
                content=(
                    message.content
                    if isinstance(message.content, str)
                    else "".join(
                        str(block.get("text", ""))
                        for block in message.content
                        if isinstance(block, dict)
                    )
                ),
            )
            for message in messages
        ]
        response = await self.manager.chat(
            task=TaskType.CODING,
            messages=provider_messages,
            model=self.model_name,
        )
        return ChatResult(
            generations=[
                ChatGeneration(message=AIMessage(content=response.message.content))
            ]
        )
