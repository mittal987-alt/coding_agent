from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field, ValidationError

from app.agent_tools import AgentToolResult, AgentToolset
from app.agents.json_utils import parse_json_response
from app.llm.exceptions import ContextWindowExceededError
from app.llm.langchain_adapter import LLMManagerChatModel
from app.llm.manager import LLMManager
from app.llm.provider import ChatMessage, MessageRole
from app.llm.router import RouteRequest, TaskType
from app.sandbox.security.secrets import SecretRedactor

logger = logging.getLogger(__name__)

MAX_STEPS = 25
MAX_FIX_ATTEMPTS = 3
DEFAULT_TOKEN_BUDGET = 30_000
DEFAULT_WALL_CLOCK_TIMEOUT = 300.0
MAX_TREE_ENTRIES = 250
MAX_OBSERVATIONS = 8
MAX_OBSERVATION_CHARS = 1_500

_NATIVE_TOOL_PROVIDERS = {
    "anthropic",
    "gemini",
    "mistral",
    "openai",
    "openrouter",
}
_IGNORED_DIRECTORIES = {
    ".git",
    ".next",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}
_LARGE_REQUEST = re.compile(
    r"\b(refactor|redesign|end.to.end|across the (?:whole )?repo|"
    r"multiple files|several files|architecture|from scratch|"
    r"(?:[4-9]|\d{2,}) files)\b",
    re.IGNORECASE,
)

EventCallback = Callable[[dict[str, Any]], Awaitable[None]]
LoopStatus = Literal[
    "completed",
    "approval_required",
    "step_limit",
    "token_budget",
    "timeout",
    "stuck",
    "fix_attempt_limit",
]


class FallbackToolAction(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class FallbackTurn(BaseModel):
    action: FallbackToolAction | None = None
    final: str | None = None
    plan: str | None = None


class CoderLoopResult(BaseModel):
    status: LoopStatus
    final_answer: str
    steps: int
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    files_changed: list[str] = Field(default_factory=list)
    patches: list[dict[str, Any]] = Field(default_factory=list)
    file_changes: list[dict[str, Any]] = Field(default_factory=list)
    test_result: dict[str, Any] | None = None
    tokens_used: int = 0
    elapsed_seconds: float = 0.0
    plan: str | None = None


class CoderLoop:
    """Iterative, tool-using coder backed by the shared LLM manager."""

    def __init__(
        self,
        manager: LLMManager,
        *,
        max_steps: int = MAX_STEPS,
        max_fix_attempts: int = MAX_FIX_ATTEMPTS,
        token_budget: int = DEFAULT_TOKEN_BUDGET,
        wall_clock_timeout: float = DEFAULT_WALL_CLOCK_TIMEOUT,
        max_output_tokens: int = 2_048,
    ) -> None:
        if max_steps < 1 or max_fix_attempts < 1 or token_budget < 1:
            raise ValueError("Loop limits must be positive.")
        if wall_clock_timeout <= 0:
            raise ValueError("wall_clock_timeout must be positive.")
        self.manager = manager
        self.max_steps = max_steps
        self.max_fix_attempts = max_fix_attempts
        self.token_budget = token_budget
        self.wall_clock_timeout = wall_clock_timeout
        self.max_output_tokens = max_output_tokens
        self.redactor = SecretRedactor()

    async def run(
        self,
        *,
        workspace: Path | str,
        messages: list[ChatMessage],
        model: str,
        toolset: AgentToolset,
        retrieval_context: str = "",
        temperature: float = 0.2,
        sensitive_values: list[str] | None = None,
        on_event: EventCallback | None = None,
    ) -> CoderLoopResult:
        started = time.perf_counter()
        deadline = started + self.wall_clock_timeout
        self.sensitive_values = [value for value in (sensitive_values or []) if value]
        original_messages = self._redact_messages(messages)
        latest_user_index = next(
            (
                index
                for index in range(len(original_messages) - 1, -1, -1)
                if original_messages[index].role == MessageRole.USER
            ),
            None,
        )
        if latest_user_index is None:
            raise ValueError("Coder loop requires a user message.")

        latest_user = original_messages[latest_user_index]
        history = [
            message
            for index, message in enumerate(original_messages)
            if message.role != MessageRole.SYSTEM and index != latest_user_index
        ]
        incoming_system = "\n\n".join(
            message.content
            for message in original_messages
            if message.role == MessageRole.SYSTEM and message.content
        )
        system_message = ChatMessage(
            role=MessageRole.SYSTEM,
            content=self._build_system_prompt(
                workspace=Path(workspace).resolve(),
                incoming_system=incoming_system,
                retrieval_context=retrieval_context,
            ),
        )
        observations: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        patches: list[dict[str, Any]] = []
        file_changes: list[dict[str, Any]] = []
        files_changed: list[str] = []
        repeated_calls: Counter[str] = Counter()
        tokens_used = 0
        steps = 0
        fix_attempts = 0
        plan: str | None = None
        test_result: dict[str, Any] | None = None
        needs_plan = self._looks_large(latest_user.content)
        force_final = False
        status: LoopStatus = "completed"
        final_answer = ""

        provider = await self.manager.router.route(
            RouteRequest(task=TaskType.CODING, model=model)
        )
        supports_native_tools = provider.provider_name.lower() in _NATIVE_TOOL_PROVIDERS

        try:
            while steps < self.max_steps:
                if time.perf_counter() >= deadline:
                    status = "timeout"
                    final_answer = self._stuck_message("wall-clock timeout", tool_calls)
                    break

                while True:
                    loop_messages = self._compose_messages(
                        system_message, history, latest_user, observations
                    )
                    prompt_tokens = self.manager.tokenizer.count_messages(loop_messages)
                    if (
                        prompt_tokens <= self.manager.tokenizer.model.context_window
                        and tokens_used + prompt_tokens <= self.token_budget
                    ):
                        break
                    if observations:
                        observations.pop(0)
                    elif history:
                        history.pop(0)
                    else:
                        status = "token_budget"
                        final_answer = self._stuck_message("token budget", tool_calls)
                        break
                if status == "token_budget":
                    break

                steps += 1
                remaining = max(0.01, deadline - time.perf_counter())
                response = await asyncio.wait_for(
                    self._invoke_model(
                        loop_messages,
                        model=model,
                        temperature=temperature,
                        toolset=toolset,
                        native_tools=supports_native_tools and not force_final,
                        force_final=force_final,
                    ),
                    timeout=remaining,
                )
                content, calls, response_tokens = response
                tokens_used += response_tokens or (
                    prompt_tokens
                    + self.manager.tokenizer.count_text(content)
                    + sum(
                        self.manager.tokenizer.count_text(
                            json.dumps(call["arguments"], sort_keys=True)
                        )
                        for call in calls
                    )
                )
                content = self._redact(content)

                fallback_turn: FallbackTurn | None = None
                if not supports_native_tools:
                    fallback_turn = self._parse_fallback_turn(content)
                    if fallback_turn is None:
                        final_answer = content.strip()
                        if final_answer:
                            status = "stuck" if force_final else "completed"
                            break
                        observations.append(
                            "The response was not valid JSON for the required action protocol. "
                            "Return a final answer or a valid action object."
                        )
                        continue
                response_plan = plan or (
                    fallback_turn.plan
                    if fallback_turn is not None
                    else self._extract_plan(content)
                )
                if needs_plan and not plan:
                    plan = response_plan or (
                        content.strip()
                        if fallback_turn is None
                        else (
                            "Inspect the relevant files, make the smallest coherent changes, "
                            "and run the available tests."
                        )
                    )
                    await self._emit(on_event, "plan", {"plan": self._redact(plan)})
                    observations.append(
                        f"Plan to follow:\n{self._redact(plan)}\nProceed with the implementation."
                    )
                    needs_plan = False
                    if calls or (fallback_turn and fallback_turn.action):
                        continue
                elif response_plan and not plan:
                    plan = response_plan
                    await self._emit(on_event, "plan", {"plan": self._redact(plan)})
                    observations.append(f"Plan to follow:\n{self._redact(plan)}")

                if force_final:
                    final_answer = (
                        fallback_turn.final.strip()
                        if fallback_turn and fallback_turn.final
                        else content.strip()
                    )
                    if calls or (fallback_turn and fallback_turn.action):
                        status = "stuck"
                        final_answer = self._stuck_message(
                            "the model continued requesting tools after a repeated-call warning",
                            tool_calls,
                        )
                    else:
                        status = "stuck"
                    break

                if fallback_turn is not None:
                    calls = (
                        [
                            {
                                "id": f"fallback-{steps}",
                                "name": fallback_turn.action.name,
                                "arguments": fallback_turn.action.arguments,
                            }
                        ]
                        if fallback_turn.action
                        else []
                    )
                    if fallback_turn.final and not calls and not fallback_turn.plan:
                        final_answer = fallback_turn.final.strip()
                        status = "completed"
                        break
                    if fallback_turn.plan and not calls and not fallback_turn.final:
                        observations.append(
                            f"Plan to follow:\n{self._redact(fallback_turn.plan)}\n"
                            "Now inspect the project and implement it with the tools."
                        )
                        continue

                if not calls:
                    final_answer = content.strip()
                    if fallback_turn and fallback_turn.final:
                        final_answer = fallback_turn.final.strip()
                    if final_answer:
                        status = "completed"
                        break
                    observations.append(
                        "No final answer or tool action was returned. Continue or provide a final answer."
                    )
                    continue

                changed_this_turn: list[str] = []
                should_finalize = False
                tests_run_this_turn = False
                for call in calls:
                    fingerprint = self._fingerprint(call["name"], call["arguments"])
                    repeated_calls[fingerprint] += 1
                    if repeated_calls[fingerprint] > 1:
                        observations.append(
                            f"Repeated identical call detected for {call['name']}. "
                            "Do not repeat it; explain the result or choose a different action."
                        )
                        force_final = True
                        should_finalize = True
                        break

                    summary = toolset.summarize_arguments(call["arguments"])
                    record = {
                        "name": call["name"],
                        "args_summary": summary,
                        "step": steps,
                    }
                    tool_calls.append(record)
                    await self._emit(
                        on_event,
                        "tool_call",
                        {"name": call["name"], "args_summary": summary},
                    )
                    remaining = max(0.01, deadline - time.perf_counter())
                    try:
                        result = await asyncio.wait_for(
                            toolset.execute(call["name"], call["arguments"]),
                            timeout=remaining,
                        )
                    except asyncio.TimeoutError:
                        status = "timeout"
                        final_answer = self._stuck_message(
                            "wall-clock timeout during a tool call", tool_calls
                        )
                        should_finalize = True
                        break

                    if result.metadata.get("changed"):
                        path = str(result.metadata.get("path", ""))
                        if path and path not in files_changed:
                            files_changed.append(path)
                        patch = result.metadata.get("patch")
                        if isinstance(patch, dict):
                            patches.append(patch)
                            file_changes.append(
                                {
                                    "path": path,
                                    "before": result.metadata.get("before", ""),
                                    "after": result.metadata.get("after", ""),
                                    "patch": patch,
                                }
                            )
                            await self._emit(
                                on_event,
                                "file_edit",
                                {"path": path, "patch": patch},
                            )
                        if path:
                            changed_this_turn.append(path)

                    tool_calls[-1]["ok"] = result.ok
                    tool_calls[-1]["result_size_bytes"] = result.metadata.get(
                        "result_size_bytes", len(result.output.encode("utf-8"))
                    )
                    summary_text = self._short_summary(result.output)
                    await self._emit(
                        on_event,
                        "tool_result",
                        {
                            "name": call["name"],
                            "ok": result.ok,
                            "summary": self._redact(summary_text),
                        },
                    )
                    if result.requires_approval:
                        status = "approval_required"
                        await self._emit(
                            on_event,
                            "approval_required",
                            {
                                "action": {
                                    "tool": call["name"],
                                    "arguments": call["arguments"],
                                },
                                "reason": result.metadata.get("reason", result.output),
                            },
                        )
                        final_answer = result.output
                        should_finalize = True
                        break

                    observations.append(
                        f"Tool {call['name']} ({'succeeded' if result.ok else 'failed'}): "
                        f"{self._redact_tool_output(result)}"
                    )
                    if call["name"] == "run_tests":
                        tests_run_this_turn = True
                        test_result = self._test_result_summary(result)
                        if test_result["suite"] != "unknown":
                            await self._emit(on_event, "test_result", test_result)
                            if not result.ok:
                                fix_attempts += 1
                                if fix_attempts >= self.max_fix_attempts:
                                    status = "fix_attempt_limit"
                                    final_answer = self._stuck_message(
                                        f"test failures persisted after {fix_attempts} fix attempts",
                                        tool_calls,
                                    )
                                    should_finalize = True
                                    break

                if should_finalize:
                    if status == "completed":
                        status = "stuck"
                    if force_final:
                        continue
                    break

                if changed_this_turn and not tests_run_this_turn:
                    test_result = await self._run_tests(toolset, on_event, deadline)
                    if test_result is not None:
                        observations.append(
                            "Automatic test run: "
                            + ("passed" if test_result["passed"] else "failed")
                            + f". {test_result['summary']}"
                        )
                        if not test_result["passed"]:
                            fix_attempts += 1
                        if (
                            fix_attempts >= self.max_fix_attempts
                            and not test_result["passed"]
                        ):
                            status = "fix_attempt_limit"
                            final_answer = self._stuck_message(
                                f"test failures persisted after {fix_attempts} fix attempts",
                                tool_calls,
                            )
                            break

        except asyncio.TimeoutError:
            status = "timeout"
            final_answer = self._stuck_message("wall-clock timeout", tool_calls)
        except ContextWindowExceededError:
            status = "token_budget"
            final_answer = self._stuck_message("context window limit", tool_calls)

        if not final_answer:
            if status == "completed" and steps >= self.max_steps:
                status = "step_limit"
            final_answer = self._stuck_message(
                f"{status.replace('_', ' ')} after {steps} model steps", tool_calls
            )
        return CoderLoopResult(
            status=status,
            final_answer=self._redact(final_answer),
            steps=steps,
            tool_calls=tool_calls,
            files_changed=files_changed,
            patches=patches,
            file_changes=file_changes,
            test_result=test_result,
            tokens_used=tokens_used,
            elapsed_seconds=round(time.perf_counter() - started, 3),
            plan=self._redact(plan) if plan else None,
        )

    async def _invoke_model(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float,
        toolset: AgentToolset,
        native_tools: bool,
        force_final: bool,
    ) -> tuple[str, list[dict[str, Any]], int]:
        if native_tools:
            adapter = LLMManagerChatModel(self.manager, model_name=model)
            runnable = adapter.bind_tools(
                toolset.definitions(),
                temperature=temperature,
                max_tokens=self.max_output_tokens,
            )
            result = await runnable.ainvoke(self._to_langchain_messages(messages))
            if not isinstance(result, AIMessage):
                raise TypeError(
                    "LangChain tool adapter returned a non-assistant message."
                )
            usage = result.usage_metadata or {}
            calls = [
                {
                    "id": call.get("id") or f"tool-{index}",
                    "name": call["name"],
                    "arguments": call["args"],
                }
                for index, call in enumerate(result.tool_calls)
            ]
            return (
                self._content_text(result.content),
                calls,
                int(usage.get("total_tokens", 0)),
            )

        system = messages[0]
        prompt_suffix = (
            "Return only a JSON object. For a tool action use "
            '{"action":{"name":"tool_name","arguments":{...}}}. '
            'For a final response use {"final":"..."}; for a plan-only response use '
            '{"plan":"..."} and do not include an action. Never return a complete file '
            "unless using create_file or edit_file."
        )
        if force_final:
            prompt_suffix += " Do not call any tools; provide the final response now."
        protocol_messages = [
            ChatMessage(
                role=MessageRole.SYSTEM,
                content=f"{system.content}\n\n{prompt_suffix}",
            ),
            *messages[1:],
        ]
        response = await self.manager.chat(
            task=TaskType.CODING,
            messages=protocol_messages,
            model=model,
            temperature=temperature,
            max_tokens=self.max_output_tokens,
            tools=[],
            use_cache=False,
        )
        return (
            response.message.content or "",
            [],
            response.usage.total_tokens,
        )

    async def _run_tests(
        self,
        toolset: AgentToolset,
        on_event: EventCallback | None,
        deadline: float,
    ) -> dict[str, Any] | None:
        result = await asyncio.wait_for(
            toolset.execute("run_tests", {}),
            timeout=max(0.01, deadline - time.perf_counter()),
        )
        if result.metadata.get("suite") == "unknown":
            return None
        summary = self._test_result_summary(result)
        await self._emit(on_event, "test_result", summary)
        return summary

    def _build_system_prompt(
        self,
        *,
        workspace: Path,
        incoming_system: str,
        retrieval_context: str,
    ) -> str:
        tree = self._repository_tree(workspace)
        content = (
            "You are an experienced software engineer working in this project. "
            "Inspect files with tools before editing, use exact edits, run tests after "
            "changes, and report what you verified. Do not claim changes that were not made."
        )
        if incoming_system:
            content += f"\n\nAdditional instructions:\n{incoming_system}"
        content += (
            f"\n\nRepository tree (depth limited):\n{tree or '(empty workspace)'}"
        )
        content += (
            "\n\nFor broad tasks that may touch several files, make the first response "
            "a short plan only. Do not call edit or create tools until after that plan "
            "has been sent."
        )
        if retrieval_context:
            content += "\n\nRetrieved context:\n" + retrieval_context[:12_000]
        return self._redact(content)

    def _repository_tree(self, workspace: Path) -> str:
        entries: list[str] = []
        for current, directories, files in os.walk(workspace):
            current_path = Path(current)
            depth = len(current_path.relative_to(workspace).parts)
            directories[:] = sorted(
                name for name in directories if name not in _IGNORED_DIRECTORIES
            )
            if depth >= 3:
                directories.clear()
            for name in sorted(directories):
                relative = (current_path / name).relative_to(workspace).as_posix()
                entries.append(relative + "/")
            for name in sorted(files):
                relative = (current_path / name).relative_to(workspace).as_posix()
                entries.append(relative)
            if len(entries) >= MAX_TREE_ENTRIES:
                entries = entries[:MAX_TREE_ENTRIES]
                entries.append("[tree truncated]")
                break
        return "\n".join(entries)

    def _redact_messages(self, messages: list[ChatMessage]) -> list[ChatMessage]:
        return [
            message.model_copy(update={"content": self._redact(message.content)})
            for message in messages
        ]

    def _redact(self, text: str) -> str:
        for secret in self.sensitive_values:
            text = text.replace(secret, "***REDACTED***")
        return self.redactor.redact(text)

    def _compose_messages(
        self,
        system: ChatMessage,
        history: list[ChatMessage],
        latest_user: ChatMessage,
        observations: list[str],
    ) -> list[ChatMessage]:
        kept_history = history[-6:]
        kept_observations = observations[-MAX_OBSERVATIONS:]
        result = [system, *kept_history, latest_user]
        result.extend(
            ChatMessage(
                role=MessageRole.USER,
                content=f"Tool observation:\n{self._truncate_observation(self._redact(item))}",
            )
            for item in kept_observations
        )
        return result

    def _parse_fallback_turn(self, text: str) -> FallbackTurn | None:
        try:
            data = parse_json_response(text)
        except ValueError:
            return None
        try:
            turn = FallbackTurn.model_validate(data)
        except ValidationError:
            return None
        if not turn.action and not turn.final and not turn.plan:
            return None
        return turn

    @staticmethod
    def _extract_plan(text: str) -> str | None:
        match = re.match(
            r"^\s*(?:implementation\s+)?plan\s*:\s*(.+)",
            text,
            re.IGNORECASE | re.DOTALL,
        )
        return match.group(1).strip() if match else None

    @staticmethod
    def _looks_large(request: str) -> bool:
        return bool(_LARGE_REQUEST.search(request))

    @staticmethod
    def _fingerprint(name: str, arguments: dict[str, Any]) -> str:
        return json.dumps(
            {"name": name, "arguments": arguments},
            sort_keys=True,
            separators=(",", ":"),
        )

    @staticmethod
    def _content_text(content: Any) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(
                str(block.get("text", ""))
                for block in content
                if isinstance(block, dict)
            )
        return str(content)

    @staticmethod
    def _to_langchain_messages(messages: list[ChatMessage]) -> list[BaseMessage]:
        converted: list[BaseMessage] = []
        for message in messages:
            if message.role == MessageRole.SYSTEM:
                converted.append(SystemMessage(content=message.content))
            else:
                converted.append(HumanMessage(content=message.content))
        return converted

    @staticmethod
    def _short_summary(text: str, limit: int = 400) -> str:
        compact = " ".join(text.split())
        return compact if len(compact) <= limit else compact[: limit - 3] + "..."

    def _redact_tool_output(self, result: AgentToolResult) -> str:
        text = self._redact(result.output)
        if result.metadata.get("changed"):
            return text
        return self._truncate_observation(text)

    def _truncate_observation(self, text: str) -> str:
        if len(text) <= MAX_OBSERVATION_CHARS:
            return text
        lines = text.splitlines()
        kept: list[str] = []
        used = 0
        for line in lines:
            line_size = len(line) + (1 if kept else 0)
            if used + line_size > MAX_OBSERVATION_CHARS:
                break
            kept.append(line)
            used += line_size
        omitted_lines = len(lines) - len(kept)
        if omitted_lines:
            return "\n".join(kept) + f"\n[truncated {omitted_lines} lines]"
        return text[:MAX_OBSERVATION_CHARS] + (
            f"\n[truncated {len(text) - MAX_OBSERVATION_CHARS} characters]"
        )

    @staticmethod
    def _test_result_summary(result: AgentToolResult) -> dict[str, Any]:
        return {
            "passed": result.ok,
            "summary": CoderLoop._short_summary(result.output),
            "suite": result.metadata.get("suite", "unknown"),
        }

    @staticmethod
    async def _emit(
        callback: EventCallback | None,
        event_type: str,
        fields: dict[str, Any],
    ) -> None:
        if callback is not None:
            await callback({"type": event_type, **fields})

    @staticmethod
    def _stuck_message(reason: str, calls: list[dict[str, Any]]) -> str:
        tried = ", ".join(
            f"{call['name']}({call.get('args_summary', '{}')})" for call in calls[-8:]
        )
        detail = f" Tools tried: {tried}." if tried else ""
        return f"I am stuck: stopped due to {reason}.{detail}"
