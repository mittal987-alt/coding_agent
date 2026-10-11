from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from app.agents.base import BaseAgent
from app.graph.state import AgentState

from app.prompts.tester import TESTER_SYSTEM_PROMPT

from app.testing.detector import TestDetector
from app.testing.executor import TestExecutor
from app.testing.models import TestSuite


class TesterAgent(BaseAgent):

    def __init__(self, llm):

        super().__init__(

            llm,

            "Tester",

        )

        self.detector = TestDetector()

        self.executor = TestExecutor()

    async def run(

        self,

        state: AgentState,

    ) -> AgentState:

        workspace = Path(

            state.repository.metadata.workspace_path

        )

        suite = self.detector.detect(

            workspace

        )

        if suite == TestSuite.PYTEST:
            result = await self.executor.run_pytest(str(workspace))

        elif suite == TestSuite.JEST:
            result = await self.executor.run_jest(str(workspace))

        elif suite == TestSuite.FLUTTER:
            result = await self.executor.run_flutter(str(workspace))

        else:

            state.tests_passed = True
            state.test_output = "No tests detected"
            state.test_warning = True
            state.tests_done = True
            return state

        prompt = f"""

Test Output

{result.stdout}

"""

        analysis = await self.invoke_llm_json(

            TESTER_SYSTEM_PROMPT,

            prompt,

            TestAnalysis,
        )

        state.test_output = f"{result.stdout}{result.stderr}".strip()
        state.tests_passed = result.exit_code == 0
        state.tests_done = True
        state.test_warning = False
        state.test_recommendations = analysis.recommendations
        state.test_summary = analysis.summary

        return state


class TestAnalysis(BaseModel):
    summary: str
    passed: bool
    recommendations: list[str]