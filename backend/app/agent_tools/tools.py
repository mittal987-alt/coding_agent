from __future__ import annotations

import fnmatch
import json
import logging
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, Field, ValidationError

from app.llm.provider import ToolDefinition
from app.coding.diff_engine import LineDiffEngine
from app.sandbox.security.secrets import SecretRedactor
from app.testing.detector import TestDetector
from app.testing.executor import TestExecutor
from app.testing.models import TestSuite
from app.tools.filesystem.validator import PathValidator
from app.tools.filesystem.writer import FileWriter
from app.tools.terminal.executor import TerminalExecutor
from app.tools.terminal.models import CommandRequest, CommandStatus
from app.tools.terminal.validator import CommandValidator
from app.tools.tool_executor.approvals import ApprovalManager

logger = logging.getLogger(__name__)

MAX_TOOL_OUTPUT_LINES = 200
MAX_OVERWRITE_BYTES = 100_000
MAX_SEARCH_RESULTS = 100

_DANGEROUS_COMMANDS = (
    re.compile(r"\brm\s+-(?:[^\s]*r[^\s]*f|[^\s]*f[^\s]*r)\b", re.IGNORECASE),
    re.compile(
        r"\bgit\s+push\b[^\n]*(?:--force(?:-with-lease)?|\s-f(?:\s|$))", re.IGNORECASE
    ),
    re.compile(
        r"\b(?:curl|wget)\b[^|\n]*\|\s*(?:sudo\s+)?(?:sh|bash|zsh)\b", re.IGNORECASE
    ),
    re.compile(r"\bgit\s+clean\b[^\n]*-[^\n]*f", re.IGNORECASE),
    re.compile(r"\bgit\s+reset\b[^\n]*--hard", re.IGNORECASE),
    re.compile(r"\bgit\s+(?:restore|checkout)\b", re.IGNORECASE),
    re.compile(r"\b(?:sudo|mkfs|shutdown|reboot)\b", re.IGNORECASE),
    re.compile(r"\bremove-item\b[^\n]*(?:-recurse|-force)", re.IGNORECASE),
    re.compile(r"\b(?:del|rd|rmdir)\b[^\n]*/(?:s|q)\b", re.IGNORECASE),
    re.compile(r"\bfind\b[^\n]*\s-delete\b", re.IGNORECASE),
)


class ReadFileInput(BaseModel):
    path: str = Field(
        ..., description="Relative file path within the project workspace."
    )
    start_line: int | None = Field(
        default=None, ge=1, description="Optional 1-based first line to read."
    )
    end_line: int | None = Field(
        default=None, ge=1, description="Optional inclusive 1-based last line to read."
    )


class ListDirInput(BaseModel):
    path: str = Field(
        default=".", description="Relative directory path within the project workspace."
    )


class SearchCodeInput(BaseModel):
    query: str = Field(
        ..., min_length=1, description="Literal text to search for in project files."
    )
    glob: str | None = Field(
        default=None, description="Optional relative glob filter such as **/*.py."
    )


class EditFileInput(BaseModel):
    path: str = Field(
        ..., description="Relative file path within the project workspace."
    )
    old_text: str = Field(
        ..., min_length=1, description="Exact text that must occur once in the file."
    )
    new_text: str = Field(..., description="Replacement text.")


class CreateFileInput(BaseModel):
    path: str = Field(..., description="Relative path for the new file.")
    content: str = Field(..., description="Complete contents of the new file.")


class DeleteFileInput(BaseModel):
    path: str = Field(
        ..., description="Relative file path to delete; directories are not supported."
    )


class RunCommandInput(BaseModel):
    command: str = Field(
        ..., min_length=1, description="Command to run from the project workspace."
    )
    timeout: int = Field(
        default=120, ge=1, le=900, description="Maximum execution time in seconds."
    )


class RunTestsInput(BaseModel):
    pass


class AgentToolResult(BaseModel):
    ok: bool
    output: str
    requires_approval: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


@dataclass(frozen=True)
class _ToolSpec:
    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[[BaseModel], Awaitable[AgentToolResult]]


class AgentToolset:
    """Workspace-scoped tools exposed to the iterative coder."""

    def __init__(
        self,
        workspace: Path | str,
        *,
        allow_deletions: bool = False,
        sensitive_values: list[str] | None = None,
        max_output_lines: int = MAX_TOOL_OUTPUT_LINES,
        mcp_manager: Any | None = None,
    ) -> None:
        self.workspace = Path(workspace).resolve()
        if not self.workspace.is_dir():
            raise NotADirectoryError(f"Workspace is not a directory: {self.workspace}")
        self.paths = PathValidator(self.workspace)
        self.allow_deletions = allow_deletions
        self.sensitive_values = [value for value in (sensitive_values or []) if value]
        self.max_output_lines = max_output_lines
        self.mcp_manager = mcp_manager
        self.writer = FileWriter()
        self.command_validator = CommandValidator()
        self.terminal_executor = TerminalExecutor()
        self.test_detector = TestDetector()
        self.test_executor = TestExecutor()
        self.approvals = ApprovalManager()
        self.redactor = SecretRedactor()
        self._specs = {
            spec.name: spec
            for spec in (
                _ToolSpec(
                    "read_file",
                    "Read a workspace file, optionally using an inclusive line range.",
                    ReadFileInput,
                    self._read_file,
                ),
                _ToolSpec(
                    "list_dir",
                    "List the direct children of a workspace directory.",
                    ListDirInput,
                    self._list_dir,
                ),
                _ToolSpec(
                    "search_code",
                    "Search workspace source files for literal text.",
                    SearchCodeInput,
                    self._search_code,
                ),
                _ToolSpec(
                    "edit_file",
                    "Replace one exact, unique text range in a workspace file.",
                    EditFileInput,
                    self._edit_file,
                ),
                _ToolSpec(
                    "create_file",
                    "Create a new workspace file without overwriting an existing file.",
                    CreateFileInput,
                    self._create_file,
                ),
                _ToolSpec(
                    "delete_file",
                    "Delete a workspace file; guarded by the user's deletion request.",
                    DeleteFileInput,
                    self._delete_file,
                ),
                _ToolSpec(
                    "run_command",
                    "Run a validated command from the project workspace.",
                    RunCommandInput,
                    self._run_command,
                ),
                _ToolSpec(
                    "run_tests",
                    "Detect and run the project's supported test suite.",
                    RunTestsInput,
                    self._run_tests,
                ),
            )
        }
        self._mcp_tool_names: dict[str, str] = {}
        if self.mcp_manager is not None:
            for mcp_tool in self.mcp_manager.list_available_tools():
                exposed = (
                    f"mcp_{mcp_tool.name}"
                    if mcp_tool.name in self._specs or mcp_tool.name in self._mcp_tool_names
                    else mcp_tool.name
                )
                self._mcp_tool_names[exposed] = mcp_tool.name

    def definitions(self) -> list[ToolDefinition]:
        defs = [
            ToolDefinition(
                name=spec.name,
                description=spec.description,
                parameters=spec.input_model.model_json_schema(),
            )
            for spec in self._specs.values()
        ]
        if self.mcp_manager is not None:
            tools_by_name = {
                t.name: t for t in self.mcp_manager.list_available_tools()
            }
            for exposed_name, original_name in self._mcp_tool_names.items():
                mcp_tool = tools_by_name.get(original_name)
                if mcp_tool is None:
                    continue
                params = mcp_tool.input_schema or {"type": "object", "properties": {}}
                defs.append(
                    ToolDefinition(
                        name=exposed_name,
                        description=mcp_tool.description or f"MCP tool {original_name}",
                        parameters=params,
                    )
                )
        return defs

    def input_models(self) -> list[type[BaseModel]]:
        return [spec.input_model for spec in self._specs.values()]

    async def execute(self, name: str, arguments: dict[str, Any]) -> AgentToolResult:
        started = time.perf_counter()
        spec = self._specs.get(name)
        if spec is None and name in self._mcp_tool_names and self.mcp_manager is not None:
            original_name = self._mcp_tool_names[name]
            try:
                mcp_resp = await self.mcp_manager.execute_tool(original_name, arguments)
                if mcp_resp.success:
                    raw_out = json.dumps(mcp_resp.result or {}, indent=2)
                    result = AgentToolResult(ok=True, output=self._redact(raw_out))
                else:
                    result = AgentToolResult(
                        ok=False,
                        output=self._redact(mcp_resp.error or "MCP tool execution failed."),
                    )
            except Exception as exc:
                result = AgentToolResult(
                    ok=False,
                    output=f"{type(exc).__name__}: {self._redact(str(exc))}",
                )
        elif spec is None:
            result = AgentToolResult(ok=False, output=f"Unknown tool: {name}")
        else:
            try:
                parsed = spec.input_model.model_validate(arguments)
                result = await spec.handler(parsed)
            except ValidationError as exc:
                issue = exc.errors()[0]
                result = AgentToolResult(
                    ok=False,
                    output=f"Invalid {name} arguments at {'.'.join(map(str, issue['loc']))}: {issue['msg']}",
                )
            except (
                OSError,
                ValueError,
                RuntimeError,
                subprocess.SubprocessError,
                json.JSONDecodeError,
            ) as exc:
                safe_error = self._redact(str(exc))
                logger.error(
                    "Agent tool failed name=%s error_type=%s", name, type(exc).__name__
                )
                result = AgentToolResult(
                    ok=False,
                    output=f"{type(exc).__name__}: {safe_error}",
                )

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        result_size = len(result.model_dump_json().encode("utf-8"))
        if spec is not None:
            result.metadata.setdefault("duration_ms", duration_ms)
            result.metadata.setdefault("result_size_bytes", result_size)
        logger.info(
            "Agent tool call name=%s args=%s duration_ms=%s result_size_bytes=%s ok=%s approval=%s",
            name,
            self._redact(self._argument_summary(arguments)),
            duration_ms,
            result_size,
            result.ok,
            result.requires_approval,
        )
        return result

    def _argument_summary(self, arguments: dict[str, Any]) -> str:
        summary: dict[str, Any] = {}
        for key, value in arguments.items():
            if key in {"path", "glob", "start_line", "end_line", "timeout"}:
                summary[key] = value
            elif key == "command":
                first_word = str(value).strip().split(maxsplit=1)
                summary[key] = first_word[0] if first_word else ""
            elif isinstance(value, str):
                summary[key] = f"<{len(value)} chars>"
            else:
                summary[key] = f"<{type(value).__name__}>"
        return json.dumps(summary, sort_keys=True)

    def summarize_arguments(self, arguments: dict[str, Any]) -> str:
        return self._redact(self._argument_summary(arguments))

    def _redact(self, text: str) -> str:
        for secret in self.sensitive_values:
            text = text.replace(secret, "***REDACTED***")
        return self.redactor.redact(text)

    def _truncate(self, text: str) -> tuple[str, int]:
        lines = text.splitlines()
        if len(lines) <= self.max_output_lines:
            return text, 0
        omitted = len(lines) - self.max_output_lines
        return "\n".join(
            lines[: self.max_output_lines]
        ) + f"\n[truncated {omitted} lines]", omitted

    def _resolve(self, path: str) -> Path:
        return self.paths.validate(path)

    async def _request_approval(self, action: str, reason: str) -> AgentToolResult:
        gate = SimpleNamespace(requires_approval=True)
        try:
            await self.approvals.check(gate)
        except PermissionError:
            return AgentToolResult(
                ok=False,
                requires_approval=True,
                output=f"Action requires approval: {reason}",
                metadata={"approval_action": action, "reason": reason},
            )
        raise RuntimeError(
            "Approval manager allowed an action marked as requiring approval."
        )

    async def _read_file(self, request: BaseModel) -> AgentToolResult:
        data = ReadFileInput.model_validate(request)
        path = self._resolve(data.path)
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {data.path}")
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        start = data.start_line or 1
        end = data.end_line or len(lines)
        if end < start:
            raise ValueError("end_line must be greater than or equal to start_line.")
        content = "\n".join(lines[start - 1 : end])
        content = self._redact(content)
        output, omitted = self._truncate(content)
        return AgentToolResult(
            ok=True,
            output=output,
            metadata={
                "path": path.relative_to(self.workspace).as_posix(),
                "start_line": start,
                "end_line": min(end, len(lines)),
                "total_lines": len(lines),
                "truncated_lines": omitted,
            },
        )

    async def _list_dir(self, request: BaseModel) -> AgentToolResult:
        data = ListDirInput.model_validate(request)
        path = self._resolve(data.path)
        if not path.is_dir():
            raise NotADirectoryError(f"Directory not found: {data.path}")
        entries = sorted(
            (
                f"{item.name}/" if item.is_dir() else item.name
                for item in path.iterdir()
            ),
            key=str.casefold,
        )
        output, omitted = self._truncate("\n".join(entries))
        return AgentToolResult(
            ok=True,
            output=output,
            metadata={
                "path": path.relative_to(self.workspace).as_posix()
                if path != self.workspace
                else ".",
                "entry_count": len(entries),
                "truncated_lines": omitted,
            },
        )

    async def _search_code(self, request: BaseModel) -> AgentToolResult:
        data = SearchCodeInput.model_validate(request)
        if data.glob:
            pattern = Path(data.glob)
            if (
                pattern.is_absolute()
                or pattern.drive
                or pattern.root
                or ".." in pattern.parts
            ):
                raise PermissionError("Search glob must stay within the workspace.")

        rg = shutil.which("rg")
        if rg:
            args = [rg, "--json", "--fixed-strings", "--line-number", "--no-messages"]
            if data.glob:
                args.extend(["--glob", data.glob])
            args.extend(
                [
                    "--glob",
                    "!.git/**",
                    "--glob",
                    "!node_modules/**",
                    "--glob",
                    "!.venv/**",
                ]
            )
            args.extend(["--", data.query, str(self.workspace)])
            completed = subprocess.run(
                args,
                cwd=self.workspace,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )
            if completed.returncode not in (0, 1):
                raise RuntimeError(completed.stderr.strip() or "ripgrep search failed.")
            matches = []
            match_count = 0
            for line in completed.stdout.splitlines():
                record = json.loads(line)
                if record.get("type") != "match":
                    continue
                match_count += 1
                data_record = record["data"]
                raw_path = data_record["path"].get("text")
                if raw_path is None:
                    raw_path = data_record["path"]["bytes"]
                path = Path(raw_path)
                try:
                    relative = path.resolve().relative_to(self.workspace).as_posix()
                except ValueError:
                    continue
                line_text = data_record["lines"].get("text", "").rstrip("\r\n")
                if len(matches) < MAX_SEARCH_RESULTS:
                    matches.append(
                        f"{relative}:{data_record['line_number']}:{self._redact(line_text)}"
                    )
        else:
            matches, match_count = self._search_python(data.query, data.glob)

        if match_count > len(matches):
            matches.append(
                f"[truncated {match_count - len(matches)} additional matches]"
            )
        output, omitted = self._truncate("\n".join(matches))
        return AgentToolResult(
            ok=True,
            output=output or "No matches found.",
            metadata={"match_count": match_count, "truncated_lines": omitted},
        )

    def _search_python(self, query: str, glob: str | None) -> tuple[list[str], int]:
        matches: list[str] = []
        match_count = 0
        ignored = {".git", "node_modules", ".venv", "venv", "__pycache__", ".next"}
        for path in self.workspace.rglob("*"):
            if not path.is_file() or any(
                part in ignored for part in path.relative_to(self.workspace).parts
            ):
                continue
            try:
                resolved = path.resolve()
                relative = resolved.relative_to(self.workspace).as_posix()
            except ValueError:
                continue
            if glob and not (
                fnmatch.fnmatch(relative, glob)
                or (glob.startswith("**/") and fnmatch.fnmatch(relative, glob[3:]))
            ):
                continue
            for line_number, line in enumerate(
                path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
            ):
                if query in line:
                    match_count += 1
                    if len(matches) < MAX_SEARCH_RESULTS:
                        matches.append(f"{relative}:{line_number}:{self._redact(line)}")
        return matches, match_count

    async def _edit_file(self, request: BaseModel) -> AgentToolResult:
        data = EditFileInput.model_validate(request)
        path = self._resolve(data.path)
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {data.path}")
        before = path.read_text(encoding="utf-8", errors="replace")
        occurrences = before.count(data.old_text)
        if occurrences != 1:
            raise ValueError(
                f"Exact replacement must match once; found {occurrences} matches in {data.path}."
            )
        after = before.replace(data.old_text, data.new_text, 1)
        if after == before:
            return AgentToolResult(
                ok=True,
                output=f"No changes needed in {data.path}.",
                metadata={
                    "path": path.relative_to(self.workspace).as_posix(),
                    "changed": False,
                },
            )
        if (
            len(data.old_text.encode("utf-8")) > MAX_OVERWRITE_BYTES
            or len(data.new_text.encode("utf-8")) > MAX_OVERWRITE_BYTES
            or (
                data.old_text == before
                and len(before.encode("utf-8")) > MAX_OVERWRITE_BYTES
            )
        ):
            return await self._request_approval(
                "edit_file", f"large overwrite of {data.path}"
            )

        relative = path.relative_to(self.workspace).as_posix()
        patch = LineDiffEngine.from_contents(
            before, after, relative, explanation="Agent tool edit"
        )
        self.writer.write(path, after)
        return AgentToolResult(
            ok=True,
            output=f"Updated {relative}.",
            metadata={
                "path": relative,
                "changed": True,
                "before": before,
                "after": after,
                "patch": patch.model_dump(mode="json"),
                "unified_diff": LineDiffEngine.generate_unified_diff(
                    before, after, relative
                ),
            },
        )

    async def _create_file(self, request: BaseModel) -> AgentToolResult:
        data = CreateFileInput.model_validate(request)
        path = self._resolve(data.path)
        if path.exists():
            raise FileExistsError(f"File already exists: {data.path}")
        content_size = len(data.content.encode("utf-8"))
        if content_size > MAX_OVERWRITE_BYTES:
            return await self._request_approval(
                "create_file", f"large file creation at {data.path}"
            )
        self.writer.write(path, data.content)
        relative = path.relative_to(self.workspace).as_posix()
        return AgentToolResult(
            ok=True,
            output=f"Created {relative}.",
            metadata={
                "path": relative,
                "changed": True,
                "before": "",
                "after": data.content,
                "patch": {
                    "file_path": relative,
                    "edit_type": "create",
                    "hunks": [],
                    "full_content": data.content,
                    "explanation": "Agent tool file creation",
                },
                "unified_diff": LineDiffEngine.generate_unified_diff(
                    "", data.content, relative
                ),
            },
        )

    async def _delete_file(self, request: BaseModel) -> AgentToolResult:
        data = DeleteFileInput.model_validate(request)
        path = self._resolve(data.path)
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {data.path}")
        if not self.allow_deletions:
            return await self._request_approval(
                "delete_file", f"deletion of {data.path}"
            )
        before = path.read_text(encoding="utf-8", errors="replace")
        relative = path.relative_to(self.workspace).as_posix()
        patch = {
            "file_path": relative,
            "edit_type": "delete",
            "hunks": [],
            "full_content": None,
            "explanation": "User explicitly requested deletion",
        }
        path.unlink()
        return AgentToolResult(
            ok=True,
            output=f"Deleted {relative}.",
            metadata={
                "path": relative,
                "changed": True,
                "before": before,
                "after": "",
                "patch": patch,
                "unified_diff": LineDiffEngine.generate_unified_diff(
                    before, "", relative
                ),
            },
        )

    async def _run_command(self, request: BaseModel) -> AgentToolResult:
        data = RunCommandInput.model_validate(request)
        if any(pattern.search(data.command) for pattern in _DANGEROUS_COMMANDS):
            return await self._request_approval(
                "run_command", "execution of a dangerous command"
            )
        self.command_validator.validate(data.command)
        result = await self.terminal_executor.execute(
            CommandRequest(
                command=data.command,
                working_directory=str(self.workspace),
                timeout=data.timeout,
            )
        )
        combined = "\n".join(
            part for part in (result.stdout, result.stderr) if part
        ).strip()
        output, omitted = self._truncate(self._redact(combined))
        status = (
            result.status.value
            if hasattr(result.status, "value")
            else str(result.status)
        )
        return AgentToolResult(
            ok=result.status == CommandStatus.SUCCESS,
            output=output or f"Command {status}.",
            metadata={
                "status": status,
                "exit_code": result.exit_code,
                "duration_seconds": result.duration,
                "truncated_lines": omitted,
            },
        )

    async def _run_tests(self, request: BaseModel) -> AgentToolResult:
        RunTestsInput.model_validate(request)
        suite = self.test_detector.detect(self.workspace)
        if suite == TestSuite.UNKNOWN:
            return AgentToolResult(
                ok=True,
                output="No supported test framework detected.",
                metadata={"suite": "unknown"},
            )
        executors = {
            TestSuite.PYTEST: self.test_executor.run_pytest,
            TestSuite.JEST: self.test_executor.run_jest,
            TestSuite.FLUTTER: self.test_executor.run_flutter,
        }
        result = await executors[suite](str(self.workspace))
        combined = "\n".join(
            part for part in (result.stdout, result.stderr) if part
        ).strip()
        output, omitted = self._truncate(self._redact(combined))
        return AgentToolResult(
            ok=result.exit_code == 0,
            output=output or f"{suite.value} exited with code {result.exit_code}.",
            metadata={
                "suite": suite.value,
                "exit_code": result.exit_code,
                "truncated_lines": omitted,
            },
        )
