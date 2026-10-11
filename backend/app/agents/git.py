from __future__ import annotations

from app.agents.base import BaseAgent
from app.graph.state import AgentState

from app.git.executor import GitExecutor

from app.prompts.git import GIT_SYSTEM_PROMPT


class GitAgent(BaseAgent):

    def __init__(self, llm):

        super().__init__(

            llm,

            "Git",

        )

        self.git = GitExecutor()

    async def run(

        self,

        state: AgentState,

    ) -> AgentState:

        workspace = state.repository.metadata.workspace_path
        add_result = await self.git.add(working_directory=workspace)
        if add_result.exit_code != 0:
            raise RuntimeError(f"git add failed: {add_result.stderr}")

        prompt = f"""
User Request

{state.user_request}

Plan

{state.plan}

Summary

{state.generated_code}
"""

        commit_message = await self.invoke_llm(

            GIT_SYSTEM_PROMPT,

            prompt,

        )

        result = await self.git.commit(

            commit_message.strip(),
            working_directory=workspace,

        )
        if result.exit_code != 0:
            raise RuntimeError(f"git commit failed: {result.stderr}")

        state.commit_hash = result.stdout

        state.git_commit_message = commit_message.strip()

        return state