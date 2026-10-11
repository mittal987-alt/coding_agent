# Phase 1 Backend Boot Report

Branch: `phase-1-boot`

## Outcome

The committed tree parses, passes the local import audit, imports `main`, starts
without a database or API keys, and serves the required endpoints. Pytest
collection completes with no collection errors. The test suite itself still
has substantial failures; application routes and pipeline behavior were not
expanded to address them.

The original baseline was recorded from an already-modified working tree.
Consequently, its successful compile result did not prove that the committed
tree parsed: a later clean-checkout compile found the broken indentation in
`app/utils/symbol_extractor.py`, which was then fixed in a follow-up commit.

## Before and after

| Check | Baseline | Committed tree after Phase 1 |
|---|---:|---:|
| `python -m compileall -q backend/app backend/main.py` | 0 errors | 0 errors |
| `pytest --collect-only -q` | 665 tests, 8 collection errors | 695 tests, 0 collection errors |
| `python scripts/check_imports.py` | Not present | 0 local import problems outside `_legacy/` |

The final clean-tree collection emitted a pre-existing Pydantic deprecation
warning for class-based configuration in `app/schema/project.py`. It did not
prevent collection.

The baseline logs are in `baseline_compile_errors.txt` and
`baseline_pytest_collect.txt`.

## Startup and dependency verification

- Installed `backend/requirements.txt` into the Python 3.12 virtual environment.
  Installation completed without unavailable pins; `pip check` reported no
  broken requirements.
- In a clean detached worktree, copied `backend/.env.example` to a temporary
  `.env`, blanked database/cache/vector URLs and API keys, and ran `python
  main.py`. Lifespan startup completed.
- `GET /health`, `GET /`, and `GET /docs` each returned HTTP 200 in that clean
  checkout.
- Confirmed `app.database.session` imports with an empty `DATABASE_URL` and
  exposes `engine`/`SessionLocal` as `None`; with a SQLite URL, both are
  initialized. A database is not required for startup or the three tested
  endpoints. Readiness checks still require a configured, reachable database.

## Changes by task

### Parse and indentation fixes

The following files were repaired so modules parse and intended definitions
are no longer nested at invalid levels:

- `app/events/dispatcher.py`
- `app/events/websocket.py`
- `app/graph/constants.py`
- `app/mcp/client/client.py`
- `app/parser/python/call_extractor.py`
- `app/parser/python/extractor.py`
- `app/repositories/audit_repository.py`
- `app/repositories/chat_repository.py`
- `app/repositories/user.py`
- `app/sandbox/monitoring/manager.py`
- `app/services/health_service.py`
- `app/services/memory_service.py`
- `app/services/model_service.py`
- `app/tools/terminal/models.py`
- `app/utils/symbol_extractor.py`

`app/utils/symbol_extractor.py` contained duplicate class definitions,
mis-indented methods, and an unreachable parser demo. Its committed repair
consolidates the extractor into one parseable class and restores the existing
tree-walk extraction responsibilities. This is the one repair that goes
beyond whitespace-only edits; the committed source could not compile as-is.

### Imported empty modules and placeholders

- Added `app/prompts/tester.py` with the required JSON-only output contract.
- Added `app/api/schemas/base_schema.py` as a minimal Pydantic base with
  `from_attributes=True`.
- Deleted the following verified-unimported empty modules:
  - `app/events/subscribers.py`
  - `app/git/commit_message.py`
  - `app/git/diff.py`
  - `app/mcp/registry/health.py`
  - `app/mcp/transport/models.py`
  - `app/memory/summarizer.py`
  - `app/memory/vector_store.py`
  - `app/response/formatter.py`
  - `app/response/markdown.py`
  - `app/review/validator.py`
  - `app/terminal/policies.py`
  - `app/testing/parser.py`
  - `app/tools/filesystem.py`
  - `app/tools/tool_executor/tool.py`
- Kept empty package `__init__.py` files.
- Added importable MCP authentication provider placeholders in
  `app/mcp/authentication/providers.py`; authentication still raises
  `NotImplementedError`.
- Added an abstract `FAISSVectorStore` placeholder in
  `app/memory/vector/faiss_store.py`; it is not a working vector store.

### Import fixes

- Added `scripts/check_imports.py`, which parses application files with `ast`
  and checks local module and imported-name references while excluding
  `_legacy/`.
- Corrected service settings imports in
  `app/services/agent_service.py`, `audit_service.py`, `auth_service.py`,
  `base.py`, `chat_service.py`, `event_service.py`, `health_service.py`,
  `memory_service.py`, `model_service.py`, `tool_service.py`, and
  `workspace_service.py`; added `app/core/exceptions.py` with the referenced
  service exceptions.
- Fixed local imports/exports in:
  `app/api/schemas/project.py`, `app/embeddings/faiss_store.py`
  (renamed from `Faiss_store.py`), `app/memory/decision/__init__.py`,
  `app/memory/models.py`, `app/parser/python/usage.py`,
  `app/planning/decomposition/__init__.py`,
  `app/planning/decomposition/optimizer.py`,
  `app/planning/decomposition/validator.py`,
  `app/repositories/event_repository.py`, `app/sandbox/agents/terminal_agents.py`,
  `app/sandbox/workflow/execution_node.py`, `app/schema/parser.py`,
  `app/tools/browser/tool.py`, `app/tools/github/tool.py`, and
  `app/utils/symbol_extractor.py`.
- Added `MemoryEntry` for the existing agent import. Replaced the missing
  `ProjectVisibility` import with the schema's supported `"private"`/`"public"`
  values, used the existing decision-storage implementation, and corrected
  decomposition graph imports.
- The session module already handled an unset database URL; verification
  confirmed both unset and configured imports work.

### Test collection

- Added `backend/pytest.ini` to collect `tests` and `app/tests`, avoid recursive
  discovery under `storage/`, use importlib mode for same-named test modules,
  and register the performance/benchmark/stress/soak markers.
- Repaired indentation in `tests/integrations/test_project_flow.py` so its
  test functions are collectable at module scope.
- `tests/performance/test_memory_performance.py` now uses
  `pytest.importorskip` when optional `psutil` is unavailable.
- `tests/performance/test_database_performance.py` ended mid-query inside
  `test_transaction_latency`; removed that incomplete test definition so the
  rest of the module can be parsed and collected. Its unfinished body could
  not be restored without inventing test behavior.

### CI

Added compile and import-audit steps before pytest in
`deployment/github-actions/ci.yml`.

## Pytest results and remaining failures

The committed tree collected 695 tests with zero collection errors. The
baseline had eight collection errors: four from nested repositories in
`storage/`, one malformed integration module, one unterminated performance
test, one missing optional `psutil` import, and one duplicate test-module
name.

A completed `pytest -m "not performance" -q` run against the working tree
reported **411 failed, 76 passed, 1 skipped, 200 deselected, and 10 errors**.
The run used a temporary SQLite database and blank API-key variables. The
major failure groups were unimplemented API routes returning 404, existing
SQLite fixture/schema integrity errors, and workflow-routing assertions.
These are feature/test behavior issues, not collection or import blockers, and
were left for later phases. This run included pre-existing uncommitted edits
and the untracked Gemini-provider test, so these counts are diagnostic rather
than clean-commit test results. The 200 performance tests were deselected
because they target external services or perform load/database work.

A separate clean-checkout execution attempt was stopped after it stalled at
72% for more than five minutes with `E` progress markers; it did not produce a
summary and is not counted above. Clean-checkout compile, import, server, and
collection checks all completed successfully.

## Remaining implementation gaps (not fixed in Phase 1)

- `bootstrap/providers.py` leaves `register_memory`, `register_workspace`,
  `register_tools`, and `register_agents` as TODO `pass` functions. The
  `ServiceContainer` path therefore does not register those services.
- `BaseAgent` is typed for LangChain `BaseChatModel`, while bootstrap supplies
  the project's `LLMManager`; its chat API and return type do not match the
  interface used by `traced_llm_call`. The end-to-end agent/LLM pipeline remains
  unwired.
- `MemoryAgent` calls `MemoryManager.add()` and reads `.entries`, but the
  current `MemoryManager` exposes a different async create/update/retrieve
  interface. The import now works; memory-agent execution does not.
- The MCP authentication providers and FAISS vector store are placeholders,
  not implemented features.
- Readiness depends on a database connection. With no database configured,
  readiness remains unavailable even though the app starts and liveness/root
  routes work.
- Static import auditing establishes local import paths and names only; it
  does not validate these runtime contracts or feature behavior.

## Commits

- `710a134` — record Phase 1 baselines
- `2aaf106` — resolve imported empty modules
- `dfb4bd3` — repair syntax and indentation
- `38cf287` — resolve backend imports
- `12b01cd` — make pytest collection clean
- `e4be75a` — add backend CI checks
- `f850b49` — follow-up symbol-extractor parse repair found by clean-checkout validation

No separate startup code change was required after the committed tree passed
the boot and endpoint checks. The report is committed separately.

## Worktree status and skipped changes

The worktree was already dirty before Phase 1 work. Those changes were not
reverted or staged because they were outside this phase or could not be safely
separated from unrelated edits. Therefore the requested clean `git status`
condition is **not met**. The remaining changes are:

- `backend/_legacy/api_routes/projects.py`
- `backend/alembic/env.py`
- `backend/app/api/v1/health.py`
- `backend/app/coding/config/tools.py` (the committed version still emits
  import-time config debug output; the existing unstaged edit removes it)
- `backend/app/llm/providers/gemini.py`
- `backend/app/models/project.py`
- `backend/main.py`
- `deployment/compose/docker-compose.dev.yml`
- `deployment/compose/docker-compose.monitoring.yml`
- `deployment/compose/docker-compose.prod.yml`
- `deployment/compose/docker-compose.yml`
- `frontend/app/page.tsx`
- `frontend/app/projects/[id]/components/CodeBlock.tsx`
- Untracked `backend/tests/unit/test_gemini_provider.py`

The current tracked generated-data check found no tracked `.env` secrets,
`__pycache__`, `.pyc`, or storage project content; only the expected
`.env.example` files and `backend/storage/projects/.gitkeep` are present.
