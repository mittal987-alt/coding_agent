from __future__ import annotations

from pathlib import Path

from app.coding.models import EditType, FileEdit


def apply_edits(workspace_path: str | Path, edits: list[FileEdit]) -> list[str]:
    """Apply complete-file edits, refusing any resolved path outside the workspace."""
    root = Path(workspace_path).resolve()
    errors: list[str] = []
    for edit in edits:
        target = (root / edit.path).resolve()
        if not target.is_relative_to(root):
            errors.append(f"{edit.path}: path is outside the workspace")
            continue
        try:
            if edit.edit_type == EditType.CREATE:
                if target.exists():
                    raise FileExistsError("file already exists")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(edit.content, encoding="utf-8")
            elif edit.edit_type == EditType.MODIFY:
                if not target.is_file():
                    raise FileNotFoundError("file to modify does not exist")
                target.write_text(edit.content, encoding="utf-8")
            elif edit.edit_type == EditType.DELETE:
                if not target.is_file():
                    raise FileNotFoundError("file to delete does not exist")
                target.unlink()
        except OSError as exc:
            errors.append(f"{edit.path}: {exc}")
    return errors
