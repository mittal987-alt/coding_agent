# Phase 3 Report

## Phase 3.5 status

The offline functional backend suite is green: `107 passed, 3 skipped, 200
deselected`, with zero failures and zero errors. The default pytest command
excludes the `performance` marker, matching the Phase 1 baseline convention;
those tests require a running service. See [TRIAGE.md](./TRIAGE.md) for the
per-test comparison and cleanup rationale. Final current and pre-Phase-2
JUnit/JSON reports are [current JUnit](./test-results-current-final.junit.xml),
[current JSON](./test-results-current-final.json),
[baseline JUnit](./test-results-pre-phase2-functional.junit.xml), and
[baseline JSON](./test-results-pre-phase2-functional.json).

Phase 3.5 is not fully complete. The live-provider checks could not run because
no supported provider key resolves to a non-empty value in the test process.
The marked test therefore skipped. The manual live runs are blocked, and the
legacy chat path and `USE_LEGACY_CHAT` flag remain in place until those runs
pass; Task 7's prerequisite has not been met.

## Contract summary

The chat request remains `messages`, `model`, and `temperature`, with additive
optional `project_id`, `mode` (`auto`, `ask`, or `code`), and
`approve_file_changes` fields. Existing `token`, `activity`, `done`, and
`error` SSE events remain available. The shared path adds optional planning,
tool, edit, test, and approval events. The `done` event still includes
`modified_files`, `rejected_files`, `pending_files`,
`changes_pending_approval`, and `phase`, alongside run metrics. See
[CHAT_CONTRACT.md](./CHAT_CONTRACT.md) for the exact field/event contract.

## Frontend changes

The Phase 3 frontend optionally selects Ask, Code, or Auto and displays plans,
tool calls/results, file edits, test results, and approvals in the existing
collapsed activity log. Pending edits/deletions continue through the diff and
apply/undo experience. No frontend redesign or additional Phase 3.5 UI change
was made.

## Loop design and guardrails

Code mode runs the shared `CoderLoop` against a temporary workspace copy. It
uses native provider tool calls when supported and the JSON action protocol
otherwise. The loop reads/searches on demand, applies exact edits, records
before/after patches, and runs detected tests after edits. Test failures are
fed back for bounded repair attempts. Ask mode streams an answer without
invoking workspace mutation tools.

The loop defaults to a 25-step cap, a 30,000-token budget, a 300-second
wall-clock deadline, and at most three failed test-fix attempts. Repeated
identical tool calls stop as stuck; old observations/history are trimmed while
preserving the system prompt and latest user message. Tool outputs are bounded,
with ranged reads available.

## Real-LLM runs

The marked test was invoked with `pytest tests/e2e/test_chat_agent_e2e.py -m
llm -q`; it skipped with "No supported provider API key is configured." The
provider key names are present in `backend/.env`, but the settings used by the
test resolve no non-empty supported key. No key values were printed or
recorded. `scripts/run_pipeline.py` currently supports only `--fake` and
explicitly raises that its live LLM harness is not configured, so no manual
live tasks were attempted through that script or the chat endpoint.

| Model | Requested task | Steps | Tool errors | Patch-apply failures | Tokens | Seconds | Result | First failure point |
|---|---|---:|---:|---:|---:|---:|---|---|
| N/A | Fix a failing test | N/A | N/A | N/A | N/A | N/A | Not run: no provider key | Before request: provider selection found no configured key |
| N/A | Add a small function with a test | N/A | N/A | N/A | N/A | N/A | Not run: no provider key | Before request: provider selection found no configured key |
| N/A | Rename a function across three files | N/A | N/A | N/A | N/A | N/A | Not run: no provider key | Before request: provider selection found no configured key |
| N/A | Answer a question without editing | N/A | N/A | N/A | N/A | N/A | Not run: no provider key | Before request: provider selection found no configured key |
| N/A | Resolve an ambiguous request | N/A | N/A | N/A | N/A | N/A | Not run: no provider key | Before request: provider selection found no configured key |

Live pass rate: **not measurable (0 of 0 manual runs executed)**. The marked
test also did not execute model requests. No real-model tool-call parsing,
edit-anchor, repeated-call, or context-control failure was observed or fixed
from live output.

## Test triage and fixes

The adapted pre-Phase-2 functional baseline reported 417 failures and 10
setup errors. Those consisted of stale route/API/model-contract tests,
test-isolation/fixture setup problems, and five invalid WorkflowRouter test
states that were already failing before Phase 2. The obsolete route suites
were removed; active project route tests now reflect the implemented
POST/GET/PATCH/DELETE contract. Test isolation now recreates the schema per
test, exposes the expected `session` fixture, and uses unique generated user
and project identities. The baseline WorkflowRouter fixtures now use valid
Pydantic state objects and completion flags. A pre-existing project UUID
lookup mismatch was corrected at the repository boundary.

The final default suite completed with **107 passed, 3 skipped, 0 failed, 0
errors, and 200 performance tests deselected**. No xfails were needed. Two
live-LLM tests skipped without a configured key; the third collection skip is
the optional `psutil` performance test. The contract and
offline chat e2e tests pass. Performance-marked tests remain opt-in because
they target a running service; run them explicitly with `pytest -m performance`
when that service is available.

## Security notes

- Tool paths are resolved against the workspace and checked for containment,
  including traversal and symlink escapes.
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
   controls rather than relying only on command validation.
2. Enforce project ownership and authorization consistently for chat runs,
   replay, approvals, apply, and undo.
3. Add approval persistence/audit history and bind approvals to a specific
   project, run, and patch.
4. Run the performance suite against its required live service and record its
   results separately from the offline functional suite.
5. Configure a supported provider key in the local environment, run the
   marked test and five manual scenarios, then remove the legacy path only if
   the live runs pass.
