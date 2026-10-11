from __future__ import annotations

from app.agents.base import BaseAgent
from app.graph.state import AgentState

from app.prompts.terminal import (
    TERMINAL_SYSTEM_PROMPT,
)

from app.terminal.executor import TerminalExecutor
from app.terminal.models import TerminalCommand


class TerminalAgent(BaseAgent):

    def __init__(self, llm):

        super().__init__(
            llm,
            "Terminal",
        )

        self.executor = TerminalExecutor()

    async def run(
        self,
        state: AgentState,
    ) -> AgentState:

        prompt = f"""
Plan:

{state.plan}

Modified Files:

{state.modified_files}

Determine the next command to execute.
"""

        command = await self.invoke_llm_json(

            TERMINAL_SYSTEM_PROMPT,

            prompt,

            TerminalCommand,
        )

        command.working_directory = state.repository.metadata.workspace_path

        result = await self.executor.execute(
            command
        )

        state.terminal_output = (
            result.stdout
            + "\n"
            + result.stderr
        )

        state.terminal_success = (
            result.status.value == "success"
        )

        state.last_command = result.command
        state.terminal_done = True

        return state