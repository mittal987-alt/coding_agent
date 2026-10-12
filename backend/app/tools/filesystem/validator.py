from pathlib import Path


class PathValidator:
    def __init__(
        self,
        workspace: Path,
    ):

        self.workspace = workspace.resolve()

    def validate(
        self,
        path: str,
    ) -> Path:

        relative_path = Path(path)
        if relative_path.is_absolute() or relative_path.drive or relative_path.root:
            raise PermissionError("Absolute paths are not allowed.")

        target = (self.workspace / relative_path).resolve()
        if not target.is_relative_to(self.workspace):
            raise PermissionError("Path escapes workspace.")

        return target
