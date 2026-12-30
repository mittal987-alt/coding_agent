import hashlib
from datetime import datetime
from pathlib import Path

from app.schemas.repository import RepositoryFile


class ScannerManager:
    IGNORE_DIRECTORIES = {
        ".git",
        ".github",
        ".idea",
        ".vscode",
        "__pycache__",
        ".venv",
        "venv",
        "node_modules",
        "dist",
        "build",
        ".next",
        "coverage",
        ".cache",
    }

    SUPPORTED_EXTENSIONS = {
        ".py": "python",
        ".js": "javascript",
        ".jsx": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".java": "java",
        ".cpp": "cpp",
        ".c": "c",
        ".go": "go",
        ".rs": "rust",
        ".dart": "dart",
        ".php": "php",
        ".cs": "csharp",
        ".kt": "kotlin",
        ".swift": "swift",
        ".json": "json",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".md": "markdown",
        ".html": "html",
        ".css": "css",
    }

    def scan(self, repository_path: Path) -> list[RepositoryFile]:
        """Scan a repository and collect metadata for supported files."""
        repository_path = Path(repository_path).resolve()

        if not repository_path.is_dir():
            raise NotADirectoryError(
                f"Repository path is not a directory: {repository_path}"
            )

        files: list[RepositoryFile] = []

        for file in repository_path.rglob("*"):
            if not file.is_file():
                continue



            

            relative_path = file.relative_to(repository_path)

            if any(
                part in self.IGNORE_DIRECTORIES
                for part in relative_path.parts
            ):
                continue

            extension = file.suffix.lower()
            if extension not in self.SUPPORTED_EXTENSIONS:
                continue

            try:
                files.append(self._metadata(repository_path, file))
            except OSError:
                # Skip files that cannot be inspected or read.
                continue

        return files

    def _metadata(
        self,
        repository_root: Path,
        file: Path,
    ) -> RepositoryFile:
        """Extract metadata for one file."""
        relative_path = file.relative_to(repository_root)

        with open(file, "rb") as f:
            data = f.read()

        sha = hashlib.sha256(data).hexdigest()
        text = data.decode("utf-8", errors="ignore")
        lines = len(text.splitlines())
        stat = file.stat()
        extension = file.suffix.lower()

        return RepositoryFile(
            path=str(relative_path),
            extension=extension,
            language=self.SUPPORTED_EXTENSIONS[extension],
            size=stat.st_size,
            lines=lines,
            sha256=sha,
            modified=datetime.fromtimestamp(stat.st_mtime),
        )

    def statistics(self, files: list[RepositoryFile]) -> dict:
        """Calculate aggregate statistics for scanned files."""
        total_lines = sum(file.lines for file in files)
        total_size = sum(file.size for file in files)

        languages: dict[str, int] = {}
        for file in files:
            languages[file.language] = (
                languages.get(file.language, 0) + 1
            )

        return {
            "files": len(files),
            "lines": total_lines,
            "size": total_size,
            "languages": languages,
        }
