from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.llm.langchain_adapter import LLMManagerChatModel
from app.llm.provider import ToolCall, ToolDefinition
from app.llm.router import TaskType


class StubLLMManager:
    def __init__(self):
        self.arguments = None

    async def chat(self, **kwargs):
        self.arguments = kwargs
        return SimpleNamespace(
            message=SimpleNamespace(
                content="adapter response",
                tool_calls=[],
            ),
            usage=SimpleNamespace(
                prompt_tokens=1,
                completion_tokens=2,
                total_tokens=3,
            ),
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


@pytest.mark.asyncio
async def test_adapter_binds_tool_definitions_and_preserves_native_tool_calls():
    manager = StubLLMManager()
    manager.chat = async_return(
        SimpleNamespace(
            message=SimpleNamespace(
                content="",
                tool_calls=[
                    ToolCall(
                        id="call-1",
                        name="read_file",
                        arguments={"path": "main.py"},
                    )
                ],
            ),
            usage=SimpleNamespace(
                prompt_tokens=3,
                completion_tokens=1,
                total_tokens=4,
            ),
        ),
        manager,
    )
    tool = ToolDefinition(
        name="read_file",
        description="Read a file.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    )
    model = LLMManagerChatModel(manager, model_name="test-model")

    result = await model.bind_tools([tool]).ainvoke(
        [HumanMessage(content="Inspect main.")]
    )

    assert len(result.tool_calls) == 1
    assert result.tool_calls[0]["name"] == "read_file"
    assert result.tool_calls[0]["args"] == {"path": "main.py"}
    assert result.tool_calls[0]["id"] == "call-1"
    assert manager.arguments["tools"] == [tool]
    assert manager.arguments["use_cache"] is False


def async_return(response, manager):
    async def chat(**kwargs):
        manager.arguments = kwargs
        return response

    return chat
