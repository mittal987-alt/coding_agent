from __future__ import annotations

from pathlib import Path

import pytest

from app.agent_tools import AgentToolset
from app.testing.detector import TestDetector
from app.testing.models import TestSuite as DetectedTestSuite
from app.terminal.models import CommandResult as ResultFromTestExecutor
from app.terminal.models import CommandStatus as StatusFromTestExecutor
from app.tools.terminal.models import CommandResult as ResultFromTerminalExecutor
from app.tools.terminal.models import CommandStatus as StatusFromTerminalExecutor


def test_workspace_paths_reject_escape_absolute_symlink_and_sibling_prefix(tmp_path):
    workspace = tmp_path / "repo"
    sibling = tmp_path / "repo-evil"
    workspace.mkdir()
    sibling.mkdir()
    (sibling / "secret.txt").write_text("outside", encoding="utf-8")
    tools = AgentToolset(workspace)

    with pytest.raises(PermissionError, match="escapes workspace"):
        tools.paths.validate("../repo-evil/secret.txt")
    with pytest.raises(PermissionError, match="Absolute paths"):
        tools.paths.validate(str(sibling / "secret.txt"))

    link = workspace / "linked-secret.txt"
    try:
        link.symlink_to(sibling / "secret.txt")
    except OSError as exc:
        pytest.skip(f"Symlink creation is unavailable: {exc}")
    with pytest.raises(PermissionError, match="escapes workspace"):
        tools.paths.validate("linked-secret.txt")


@pytest.mark.asyncio
async def test_edit_file_requires_one_exact_match_and_records_a_patch(tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    source = workspace / "sample.py"
    source.write_text("value = 1\n", encoding="utf-8")
    tools = AgentToolset(workspace)

    result = await tools.execute(
        "edit_file",
        {"path": "sample.py", "old_text": "value = 1", "new_text": "value = 2"},
    )

    assert result.ok
    assert source.read_text(encoding="utf-8") == "value = 2\n"
    assert result.metadata["before"] == "value = 1\n"
    assert result.metadata["after"] == "value = 2\n"
    assert result.metadata["patch"]["file_path"] == "sample.py"
    assert result.metadata["unified_diff"].startswith("--- a/sample.py")

    duplicate = await tools.execute(
        "edit_file",
        {"path": "sample.py", "old_text": "missing", "new_text": "item"},
    )
    assert not duplicate.ok
    assert "must match once; found 0" in duplicate.output
    assert source.read_text(encoding="utf-8") == "value = 2\n"

    source.write_text("value = 2\nvalue = 2\n", encoding="utf-8")
    ambiguous = await tools.execute(
        "edit_file",
        {"path": "sample.py", "old_text": "value = 2", "new_text": "value = 3"},
    )
    assert not ambiguous.ok
    assert "must match once; found 2" in ambiguous.output
    assert source.read_text(encoding="utf-8") == "value = 2\nvalue = 2\n"


@pytest.mark.asyncio
async def test_delete_requires_explicit_user_request(tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    source = workspace / "delete-me.txt"
    source.write_text("content", encoding="utf-8")

    denied = await AgentToolset(workspace).execute(
        "delete_file", {"path": "delete-me.txt"}
    )

    assert not denied.ok
    assert denied.requires_approval
    assert denied.metadata["approval_action"] == "delete_file"
    assert source.exists()

    allowed = await AgentToolset(workspace, allow_deletions=True).execute(
        "delete_file", {"path": "delete-me.txt"}
    )

    assert allowed.ok
    assert not source.exists()
    assert allowed.metadata["before"] == "content"
    assert allowed.metadata["patch"]["edit_type"] == "delete"


@pytest.mark.asyncio
async def test_dangerous_commands_require_approval_before_validation_or_execution(
    tmp_path,
):
    tools = AgentToolset(tmp_path)

    result = await tools.execute("run_command", {"command": "rm -rf ."})

    assert not result.ok
    assert result.requires_approval
    assert result.metadata["approval_action"] == "run_command"


@pytest.mark.asyncio
async def test_large_overwrite_and_creation_require_approval(tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    source = workspace / "large.txt"
    source.write_text("x", encoding="utf-8")
    tools = AgentToolset(workspace)
    content = "x" * 100_001

    overwrite = await tools.execute(
        "edit_file",
        {"path": "large.txt", "old_text": "x", "new_text": content},
    )
    creation = await tools.execute(
        "create_file",
        {"path": "large-new.txt", "content": content},
    )

    assert overwrite.requires_approval
    assert creation.requires_approval
    assert source.read_text(encoding="utf-8") == "x"
    assert not (workspace / "large-new.txt").exists()


@pytest.mark.asyncio
async def test_read_file_supports_ranges_and_truncates_with_marker(tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "sample.txt").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")
    tools = AgentToolset(workspace, max_output_lines=2)

    ranged = await tools.execute(
        "read_file",
        {"path": "sample.txt", "start_line": 2, "end_line": 3},
    )
    truncated = await tools.execute("read_file", {"path": "sample.txt"})

    assert ranged.output == "two\nthree"
    assert truncated.output == "one\ntwo\n[truncated 2 lines]"


@pytest.mark.asyncio
async def test_list_dir_and_create_file(tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "existing.txt").write_text("exists", encoding="utf-8")
    tools = AgentToolset(workspace)

    listing = await tools.execute("list_dir", {"path": "."})
    created = await tools.execute(
        "create_file",
        {"path": "nested/new.txt", "content": "new file"},
    )

    assert listing.ok
    assert listing.output == "existing.txt"
    assert created.ok
    assert (workspace / "nested" / "new.txt").read_text(encoding="utf-8") == "new file"
    assert created.metadata["patch"]["edit_type"] == "create"


@pytest.mark.asyncio
async def test_search_code_fallback_redacts_secret_matches(tmp_path, monkeypatch):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "sample.py").write_text(
        'token = "sk-example-secret"\n', encoding="utf-8"
    )
    tools = AgentToolset(workspace)
    monkeypatch.setattr("app.agent_tools.tools.shutil.which", lambda _: None)

    result = await tools.execute(
        "search_code",
        {"query": "sk-example-secret", "glob": "**/*.py"},
    )

    assert result.ok
    assert "sample.py:1" in result.output
    assert "sk-example-secret" not in result.output
    assert "***REDACTED***" in result.output


@pytest.mark.asyncio
async def test_safe_command_uses_validator_and_terminal_executor(tmp_path, monkeypatch):
    tools = AgentToolset(tmp_path)
    validated: list[str] = []
    executed = []

    def validate(command: str) -> bool:
        validated.append(command)
        return True

    async def execute(request):
        executed.append(request)
        return ResultFromTerminalExecutor(
            command=request.command,
            exit_code=0,
            stdout="passed",
            stderr="",
            status=StatusFromTerminalExecutor.SUCCESS,
        )

    monkeypatch.setattr(tools.command_validator, "validate", validate)
    monkeypatch.setattr(tools.terminal_executor, "execute", execute)
    result = await tools.execute("run_command", {"command": "pytest -q", "timeout": 15})

    assert result.ok
    assert result.output == "passed"
    assert validated == ["pytest -q"]
    assert executed[0].working_directory == str(tools.workspace)
    assert executed[0].timeout == 15


@pytest.mark.asyncio
async def test_run_tests_reuses_detector_and_test_executor(tmp_path, monkeypatch):
    tools = AgentToolset(tmp_path)
    detected: list[Path] = []
    executed: list[str] = []

    def detect(workspace: Path):
        detected.append(workspace)
        return DetectedTestSuite.PYTEST

    async def run_pytest(workspace: str):
        executed.append(workspace)
        return ResultFromTestExecutor(
            command="pytest",
            exit_code=0,
            stdout="2 passed",
            stderr="",
            status=StatusFromTestExecutor.SUCCESS,
        )

    monkeypatch.setattr(tools.test_detector, "detect", detect)
    monkeypatch.setattr(tools.test_executor, "run_pytest", run_pytest)
    result = await tools.execute("run_tests", {})

    assert result.ok
    assert result.output == "2 passed"
    assert detected == [tools.workspace]
    assert executed == [str(tools.workspace)]


def test_tool_definitions_expose_pydantic_schemas(tmp_path):
    tools = AgentToolset(tmp_path)

    definitions = tools.definitions()

    assert {definition.name for definition in definitions} == {
        "read_file",
        "list_dir",
        "search_code",
        "edit_file",
        "create_file",
        "delete_file",
        "run_command",
        "run_tests",
    }
    read_schema = next(item for item in definitions if item.name == "read_file")
    assert "path" in read_schema.parameters["properties"]


def test_test_detector_finds_tests_and_does_not_treat_any_pyproject_as_pytest(tmp_path):
    sample_repo = Path(__file__).parent.parent / "fixtures" / "sample_repo"
    assert TestDetector().detect(sample_repo) == DetectedTestSuite.PYTEST

    unrelated_project = tmp_path / "unrelated"
    unrelated_project.mkdir()
    (unrelated_project / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\n", encoding="utf-8"
    )
    assert TestDetector().detect(unrelated_project) == DetectedTestSuite.UNKNOWN
