"""
Base Agent

All AI agents inherit from this class.

Responsibilities

- LLM access
- Prompt execution
- Logging
- Error handling
- Tool execution
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import logging
import time
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import BaseModel

from app.graph.state import AgentState
from app.core.observability import traced_llm_call
from app.agents.json_utils import parse_json_response

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """
    Base class for all AI agents.
    """

    def __init__(
        self,
        llm: BaseChatModel,
        name: str,
    ):

        self.llm = llm
        self.name = name

    @abstractmethod
    async def run(
        self,
        state: AgentState,
    ) -> AgentState:
        """
        Execute the agent.
        """
        ...

    async def invoke_llm(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """
        Invoke the LLM with system + user messages.

        Automatically traces to LangSmith when LANGCHAIN_TRACING_V2=true
        and LANGCHAIN_API_KEY is set. Falls back to direct invocation
        with zero overhead when tracing is disabled.
        """
        return await traced_llm_call(
            agent_name=self.name,
            llm=self.llm,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )

    async def invoke_llm_json(
        self,
        system: str,
        user: str,
        model: type[BaseModel] | None = None,
        retries: int = 2,
    ):
        parse_feedback = ""
        for attempt in range(retries + 1):
            response = await self.invoke_llm(
                system,
                user + parse_feedback,
            )
            try:
                return parse_json_response(response, model)
            except ValueError as exc:
                if attempt == retries:
                    raise
                parse_feedback = (
                    "\n\nYour previous response was not valid JSON: "
                    f"{exc}. Return only a corrected JSON object."
                )
        raise RuntimeError("JSON response retry loop ended unexpectedly.")

    def log(
        self,
        message: str,
    ) -> None:

        logger.info(
            "[%s] %s",
            self.name,
            message,
        )

    def update_state(
        self,
        state: AgentState,
        **kwargs: Any,
    ) -> AgentState:

        for key, value in kwargs.items():

            setattr(
                state,
                key,
                value,
            )

        return state

    async def safe_run(
        self,
        state: AgentState,
    ) -> AgentState:

        started = time.perf_counter()
        state_data = state.model_dump(exclude={"repository"})
        input_keys = sorted(
            key
            for key, value in state_data.items()
            if value is not None and value != [] and value != {} and value != ""
        )
        outcomes = {
            "Supervisor": "next_agent",
            "Planner": "plan",
            "Repository": "repository_summary",
            "Retriever": "retrieval_prompt",
            "Coder": "generated_code",
            "Reviewer": "review_passed",
            "Terminal": "terminal_success",
            "Tester": "tests_passed",
            "Evaluator": "should_retry",
            "Git": "commit_hash",
            "Memory": "memory_count",
            "Responder": "response",
        }
        logger.info("[%s] input_keys=%s", self.name, input_keys)
        try:

            result = await self.run(
                state
            )

            value = getattr(result, outcomes.get(self.name, ""), "success")
            outcome = str(value).replace("\n", " ")[:120]
            logger.info(
                "[%s] duration=%.3fs outcome=%s",
                self.name,
                time.perf_counter() - started,
                outcome,
            )

            return result

        except Exception as exc:

            logger.exception(
                "[%s] duration=%.3fs outcome=error: %s",
                self.name,
                time.perf_counter() - started,
                exc,
            )

            state.response = str(exc)
            state.failed_agents.append(self.name)

            return state