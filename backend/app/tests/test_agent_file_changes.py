from pathlib import Path

from app.api.v1.chat import (
    _extract_json_from_text,
    _patch_removes_content,
    _write_project_files,
)


def test_extracts_json_with_surrounding_markdown():
    result = _extract_json_from_text('Here is the change:\n```json\n{"files": []}\n```')
    assert result == {"files": []}


def test_deletion_detection_uses_diff_opcodes():
    assert _patch_removes_content("one\ntwo\n", "one\n") is True
    assert _patch_removes_content("one\n", "one\ntwo\n") is False


def test_writer_rejects_paths_outside_repository(monkeypatch, tmp_path: Path):
    repo = tmp_path / "repository"
    repo.mkdir()
    monkeypatch.setattr("app.api.v1.chat.storage.repository_path", lambda project_id: repo)

    result = _write_project_files("project", [{"path": "../outside.py", "content": "bad"}])

    assert result["written"] == []
    assert result["rejected"]
    assert not (tmp_path / "outside.py").exists()


def test_writer_reports_deletion_without_explicit_permission(monkeypatch, tmp_path: Path):
    repo = tmp_path / "repository"
    repo.mkdir()
    target = repo / "module.py"
    target.write_text("keep\nremove\n", encoding="utf-8")
    monkeypatch.setattr("app.api.v1.chat.storage.repository_path", lambda project_id: repo)

    result = _write_project_files(
        "project",
        [{"path": "module.py", "content": "keep\n"}],
        allow_deletions=False,
    )

    assert result["written"] == []
    assert result["rejected"][0]["path"] == "module.py"
    assert target.read_text(encoding="utf-8") == "keep\nremove\n"
