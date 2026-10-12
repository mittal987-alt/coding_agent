# Phase 3 Report

## Contract summary

The chat request remains `messages`, `model`, and `temperature`, with the
additive optional `project_id`, `mode` (`auto`, `ask`, or `code`), and
`approve_file_changes` fields. The existing `token`, `activity`, `done`, and
`error` SSE events remain available. The shared path adds `mode`, planning,
tool, edit, test, and approval events; the existing UI can ignore events it
does not render.

The `done` event continues to include `modified_files`, `rejected_files`,
`pending_files`, `changes_pending_approval`, and `phase`; it also reports the
run ID and coding-run metrics. File changes are returned as pending content
and deletions are explicitly marked until the user approves them through the
existing apply endpoint. See [CHAT_CONTRACT.md](./CHAT_CONTRACT.md) for the
field-by-field and event-by-event contract.

## Frontend changes

The project chat UI now optionally selects Ask, Code, or Auto and displays
plan, tool-call/result, file-edit, test, and approval activity in the existing
collapsed activity log. Pending edits and deletions continue through the
existing diff and apply/undo experience. No broader UI redesign was made.

## Loop design and guardrails

Code mode runs the shared `CoderLoop` against a temporary workspace copy. It
uses native provider tool calls when supported and the JSON action protocol
otherwise. The loop reads and searches on demand, applies exact file edits,
records before/after patches, and runs detected tests after edits. Test
failures are fed back for bounded repair attempts. Ask mode streams an answer
without invoking workspace mutation tools.

The loop defaults to a 25-step cap, a 30,000-token budget, a 300-second
wall-clock deadline, and at most three failed test-fix attempts. Repeated
identical tool calls stop as stuck; old observations/history are trimmed while
preserving the system prompt and latest user message. Tool outputs are
bounded, with ranged reads available.

## Real-LLM run

No supported provider API key was configured in this environment, so the
marked real-LLM test skipped. No live run metrics are available.

| Model | Task | Steps | Tokens | Seconds | Result |
|---|---|---:|---:|---:|---|
| Not configured | Fix the failing addition test in `tests/fixtures/sample_repo` | N/A | N/A | N/A | Skipped: no provider key |

The offline fake-LLM HTTP scenario did exercise a failed first test run, a
repair edit, a passing second run, and a pending diff response.

## Validation and remaining issues

Focused Phase 3 acceptance/regression command:

```text
pytest tests/e2e/test_chat_agent_e2e.py tests/contract/test_chat_stream_contract.py
       tests/unit/test_coder_loop.py tests/unit/test_agent_tools.py
       tests/unit/test_langchain_adapter.py -q
31 passed, 1 skipped
```

The broader backend unit, contract, e2e, and integration run is not green.
Without the unrelated untracked `tests/unit/test_gemini_provider.py`, which
currently has a syntax error during collection, the run reports 86 failed,
74 passed, 2 skipped, and 10 errors. Observed failures include API tests
expecting routes that return 404/405 in this checkout and database fixture
collisions from repeated test-user values. Because the phase requires all
tests to pass before legacy removal, `USE_LEGACY_CHAT` and the legacy
implementation remain available; the shared path remains the default.

The real-LLM path has not been timed. Local test execution and repository
inspection are synchronous work within the request stream, and large
repositories or long test suites may therefore feel slow. Provider latency
and test command duration remain to be measured with a configured key.

## Security notes

- All agent paths are resolved against the workspace and checked for
  containment, including traversal and symlink escapes.
- Tool results and model-visible context are secret-redacted and bounded.
- Dangerous shell commands and unauthorized deletions stop for approval
  instead of executing. User-approved deletions still require explicit
  approval when applying the pending UI diff.
- Coding currently operates in a temporary copy and does not modify the
  project repository until the user applies pending changes.
- The command executor is validated but is not a hardened OS-level sandbox.
  Treat generated commands as untrusted until Phase 4 isolation is available.

## Recommended Phase 4 work

1. Run commands and tests in an OS/container sandbox with resource and network
   controls, rather than relying only on command validation.
2. Enforce project ownership and authorization consistently for chat runs,
   replay, approvals, apply, and undo.
3. Add approval persistence/audit history and bind approvals to a specific
   project, run, and patch.
4. Repair the broader test-suite collection and database-isolation problems,
   then rerun all tests before removing the legacy rollback path.
5. Run and record the marked live-provider benchmark once a test credential is
   available; capture model, steps, tokens, latency, and outcome.
