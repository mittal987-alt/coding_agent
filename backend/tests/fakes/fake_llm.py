from __future__ import annotations

from collections import defaultdict
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ConfigDict, Field


DEFAULT_RESPONSES = {
    "supervisor": '{"next_agent":"planner","reason":"Start planning."}',
    "planner": (
        '{"summary":"Fix addition behavior.","tasks":["Correct add."],'
        '"files":["calculator.py"]}'
    ),
    "coder": (
        '{"summary":"Correct add to return the sum.","edits":[{'
        '"path":"calculator.py","edit_type":"modify",'
        '"content":"def add(left: int, right: int) -> int:\\n    return left + right\\n",'
        '"explanation":"Use addition instead of subtraction."}]}'
    ),
    "reviewer": '{"approved":true,"summary":"Change is correct.","issues":[]}',
    "terminal": '{"command":"pytest -q"}',
    "tester": '{"summary":"1 passed","passed":true,"recommendations":[]}',
    "evaluator": (
        '{"passed":true,"should_retry":false,"failure_reason":"",'
        '"extracted_traceback":"","feedback_for_coder":""}'
    ),
    "memory": '{"memories":[]}',
    "git": "fix(sample): correct addition behavior",
    "responder": (
        '{"summary":"Fixed addition and verified the tests.",'
        '"completed_tasks":["Corrected add."],"modified_files":["calculator.py"],'
        '"review_status":"approved","testing_status":"passed",'
        '"commit":"created","next_steps":[]}'
    ),
}


def _agent_for_prompt(prompt: str) -> str:
    prompt = prompt.lower()
    markers = {
        "supervisor": ("supervisor agent",),
        "planner": ("software architect",),
        "coder": ("senior software engineer",),
        "reviewer": ("staff software engineer",),
        "terminal": ("terminal agent",),
        "tester": ("test agent", "test output"),
        "evaluator": ("expert evaluator",),
        "memory": ("memory agent",),
        "git": ("git agent",),
        "responder": ("final ai software engineer",),
    }
    for agent, needles in markers.items():
        if any(needle in prompt for needle in needles):
            return agent
    raise ValueError(f"Fake LLM does not recognize system prompt: {prompt[:120]!r}")


class FakeChatModel(BaseChatModel):
    """LangChain chat model that returns scripted responses by system prompt."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    responses: dict[str, list[str] | str] = Field(default_factory=dict)
    _indices: defaultdict[str, int] = defaultdict(int)

    def __init__(self, responses: dict[str, list[str] | str] | None = None, **kwargs: Any):
        super().__init__(responses=responses or DEFAULT_RESPONSES, **kwargs)
        self._indices = defaultdict(int)

    @property
    def _llm_type(self) -> str:
        return "scripted-fake-chat-model"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        system_prompt = next(
            (str(message.content) for message in messages if message.type == "system"),
            "",
        )
        key = _agent_for_prompt(system_prompt)
        scripted = self.responses.get(key)
        if scripted is None:
            raise ValueError(f"No fake response configured for agent {key!r}")
        if isinstance(scripted, str):
            content = scripted
        else:
            index = self._indices[key]
            content = scripted[min(index, len(scripted) - 1)]
            self._indices[key] += 1
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
