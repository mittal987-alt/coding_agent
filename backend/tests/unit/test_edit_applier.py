import pytest

from app.coding.edit_applier import apply_edits
from app.coding.models import EditType, FileEdit


def test_apply_edits_writes_inside_workspace(tmp_path):
    target = tmp_path / "module.py"
    target.write_text("old\n", encoding="utf-8")

    errors = apply_edits(
        tmp_path,
        [
            FileEdit(
                path="module.py",
                edit_type=EditType.MODIFY,
                content="new\n",
                explanation="update",
            )
        ],
    )

    assert errors == []
    assert target.read_text(encoding="utf-8") == "new\n"


def test_apply_edits_refuses_path_outside_workspace(tmp_path):
    outside = tmp_path.parent / "outside.txt"

    errors = apply_edits(
        tmp_path,
        [
            FileEdit(
                path="../outside.txt",
                edit_type=EditType.CREATE,
                content="unsafe",
                explanation="escape",
            )
        ],
    )

    assert errors == ["../outside.txt: path is outside the workspace"]
    assert not outside.exists()
