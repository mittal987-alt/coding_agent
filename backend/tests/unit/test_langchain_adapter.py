from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.llm.langchain_adapter import LLMManagerChatModel
from app.llm.router import TaskType


class StubLLMManager:
    def __init__(self):
        self.arguments = None

    async def chat(self, **kwargs):
        self.arguments = kwargs
        return SimpleNamespace(
            message=SimpleNamespace(content="adapter response")
        )


@pytest.mark.asyncio
async def test_adapter_translates_messages_and_returns_ai_message():
    manager = StubLLMManager()
    model = LLMManagerChatModel(manager, model_name="test-model")

    result = await model.ainvoke(
        [
            SystemMessage(content="system"),
            HumanMessage(content="question"),
        ]
    )

    assert isinstance(result, AIMessage)
    assert result.content == "adapter response"
    assert manager.arguments["task"] is TaskType.CODING
    assert manager.arguments["model"] == "test-model"
    assert [message.content for message in manager.arguments["messages"]] == [
        "system",
        "question",
    ]
