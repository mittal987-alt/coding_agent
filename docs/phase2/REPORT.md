# Phase 2 Pipeline Report

## Outcome

The offline fake-model workflow completes against the sample repository. It fixes
`calculator.add`, runs the sample pytest suite successfully, creates a Git commit,
stores the workflow memory result, and produces a final response. The CLI runs the
fake workflow in a temporary copy of the supplied repository so the example does
not modify the checked-in fixture.

The API stream was exercised through `POST /api/v1/stream/start` and its returned
SSE URL. The stream emits `node_started`, `node_completed`, and `workflow_done`;
the HITL test verifies pause/resume at both terminal and Git.

## Audit findings: problems A-G

| Problem | Result | Evidence and change |
|---|---|---|
| A — LangChain LLM and dependency registration | Confirmed. `stream.py` requested an unresolved `llm`, while the provider setup creates an `LLMManager`, not a LangChain chat model. Added `LLMManagerChatModel`, registered `llm_chat`, and updated the stream to resolve it. |
| B — Repository, retriever, and memory shapes | Confirmed, with additional unfinished support code. Workflow construction passed a second argument to `RepositoryAgent`, the repository was never built into state, and the memory agent used methods absent from `MemoryManager`. Added a minimal Python AST/file index, per-run hybrid retriever with keyword-only fallback, repository index injection, and async memory storage through `MemoryManager`. |
| C — Model JSON parsing | Confirmed. Terminal/tester/evaluator/coder parsing failed on common fenced or prose-wrapped JSON. Added `parse_json_response` and bounded prompt retries, and adopted it in those agents. |
| D — No detected test framework | Confirmed. The tester marked an unsupported/no-test project as failed. It now records `"No tests detected"`, sets a warning, and treats the absence of a detected suite as non-failing. For supported runners, the process exit code—not model interpretation—determines pass/fail, and raw runner output is retained. |
| E — Empty output completion checks | Confirmed. The router used output truthiness. Added explicit terminal/test completion flags and routed using those flags, so empty output is still a completed run. |
| F — Router state mutation | Confirmed. The router reset test state during route selection. The router is now read-only; the evaluator resets execution/test completion when it elects to retry. |
| G — Applying coder changes | Confirmed. Edits were only stored in state. Added full-file edit application with resolved-path containment checks; failed applications are reported in state and route back to coding. |

Two additional blockers were found by execution and fixed: graph node lambdas
returned un-awaited coroutines to LangGraph, and the planner's JSON example used
unescaped braces in a `.format()` template, causing repeated planner failures.

## Fake run trace

Successful run node order:

`supervisor -> planner -> repository -> retriever -> coder -> reviewer -> terminal -> tester -> git -> memory -> responder`

The evaluator is routed on test failures, not on the successful path. The retry
scenario verifies this order around the correction:

`... -> terminal -> tester -> evaluator -> coder -> reviewer -> terminal -> tester -> ...`

The fake run completed with `tests_passed=true`, pytest reporting `1 passed`, a
non-empty commit result, and a JSON final response. The `--trace` run wrote one
repository-index-excluded JSON snapshot per node below
`backend/tests/fixtures/sample_repo/.pipeline_traces/`.

## Workspace mapping and fallbacks

- A CLI-provided `--repo` path is passed directly to the workflow. With `--fake`,
  the CLI copies it to a temporary directory and initializes a temporary Git
  repository there, preserving the input fixture.
- API `workspace_id` maps to the existing
  `backend/storage/projects/<workspace_id>/repository` location through
  `StorageManager.repository_path()`.
- The currently unfinished index builder was replaced with the minimum local
  Python-file/AST index needed by this workflow. Unsupported Python files are
  skipped if they do not parse; indexing currently does not cover other
  languages.
- No vector database or embeddings service is required for this phase. Retrieval
  falls back to in-memory lexical matching. The registered memory manager uses an
  in-memory store and deterministic local hash embeddings; memory retrieval is
  empty and storage is not durable across process restarts.
- `apply_edits` handles complete-file `FileEdit` payloads, matching the actual
  state model. It does not apply `StructuredPatch` hunks.

## Validation

- `python scripts/run_pipeline.py --repo backend/tests/fixtures/sample_repo --request "fix the failing test" --fake --trace`: completed, tests passed, commit created, response produced, and per-node trace files written.
- `python -m compileall -q app main.py` from `backend/`: passed with no output.
- Focused integration and unit tests: **17 passed, 1 skipped**.
- Direct runtime check for a workspace with no detected test framework: returned
  `"No tests detected"`, `tests_passed=true`, `test_warning=true`, and
  `tests_done=true`.
- The skipped test is the `@pytest.mark.llm` real-provider workflow test. No live
  LLM API key was configured, so no real-model result, token usage, or cost is
  available.
- Pylance reported no problems in the changed Python implementation files.

## Remaining work for Phase 3+

- The chat endpoint was intentionally not changed or wired to this pipeline.
- The index is Python-only and the graph-index methods currently return no
  relationships. Qdrant/vector search and production embedding setup remain
  unimplemented; the current retrieval fallback is lexical only.
- Memory writes are process-local, and memory search returns no results.
- Terminal and Git commands still execute through the existing host shell
  executor. A production sandbox and stronger command policy are outside this
  phase.
- The API stream currently proves event delivery and HITL resumption, but the
  stream adapter observes LangGraph node updates before publishing its
  `node_started` event; improving event timing is a follow-up.
- Real-model behavior and provider-specific output compatibility remain
  unverified without configured credentials.
