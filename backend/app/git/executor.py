from __future__ import annotations

from app.terminal.executor import TerminalExecutor
from app.terminal.models import TerminalCommand


class GitExecutor:

    def __init__(self):

        self.executor = TerminalExecutor()

    async def status(self, working_directory: str = "."):

        return await self.executor.execute(

            TerminalCommand(command="git status --short", working_directory=working_directory)

        )

    async def diff(self, working_directory: str = "."):

        return await self.executor.execute(

            TerminalCommand(command="git diff", working_directory=working_directory)

        )

    async def add(self, working_directory: str = "."):

        return await self.executor.execute(

            TerminalCommand(command="git add .", working_directory=working_directory)

        )

    async def commit(
        self,
        message: str,
        working_directory: str = ".",
    ):

        return await self.executor.execute(

            TerminalCommand(

                command=f'git commit -m "{message}"',
                working_directory=working_directory,

            )

        )