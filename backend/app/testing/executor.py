from app.terminal.executor import TerminalExecutor
from app.terminal.models import TerminalCommand


class TestExecutor:

    def __init__(self):

        self.executor = TerminalExecutor()

    async def run_pytest(self, workspace: str = "."):

        return await self.executor.execute(

            TerminalCommand(

                command="pytest",
                working_directory=workspace,

            )

        )

    async def run_jest(self, workspace: str = "."):

        return await self.executor.execute(

            TerminalCommand(

                command="npm test",
                working_directory=workspace,

            )

        )

    async def run_flutter(self, workspace: str = "."):

        return await self.executor.execute(

            TerminalCommand(

                command="flutter test",
                working_directory=workspace,

            )

        )