from __future__ import annotations

import json
from app.agents.base import BaseAgent
from app.graph.state import AgentState

from app.memory.manager import MemoryManager
from app.memory.models import (
    MemoryType,
)

from app.prompts.memory import (
    MEMORY_SYSTEM_PROMPT,
)


class MemoryAgent(BaseAgent):

    def __init__(
        self,
        llm,
        manager: MemoryManager,
    ):

        super().__init__(
            llm,
            "Memory",
        )

        self.manager = manager

    async def run(
        self,
        state: AgentState,
    ) -> AgentState:

        prompt = f"""
User Request

{state.user_request}

Plan

{state.plan}

Generated Code

{state.generated_code}

Review

{state.review}

Tests

{state.test_output}
"""

        response = await self.invoke_llm(

            MEMORY_SYSTEM_PROMPT,

            prompt,

        )

        data = json.loads(response)

        memories = data.get("memories", [])
        for item in memories:
            try:
                memory_type = MemoryType(item.get("type", MemoryType.EPISODIC.value))
            except ValueError:
                memory_type = MemoryType.EPISODIC
            await self.manager.remember(
                title=item.get("title", item["content"][:80]),
                content=item["content"],
                memory_type=memory_type,
                project_id=str(state.workspace_id),
                conversation_id=state.conversation_id,
            )

        state.memory_count += len(memories)
        state.memory_saved = True

        return state