# Phase 3 Chat Contract

This document records the existing chat and workflow contracts before replacing
the chat implementation. The chat stream and the LangGraph workflow stream are
separate endpoints and use separate event protocols.

## Chat HTTP requests

The chat router is mounted at `/api/v1/projects/{project_id}/chat`.

`POST /` and `POST /stream` accept the same `ChatRequestPayload`:

| Field | Type | Default | Use in the current implementation |
|---|---|---|---|
| `messages` | `list[dict]` | required | Conversation, each entry conventionally has `role`, `content`, and optionally `images`. |
| `model` | `str` | `"gpt-4o-mini"` | Model selected by the UI. The stream endpoint also accepts omitted/falsey values and substitutes `settings.DEFAULT_LLM`; `gemini-2.5-flash` is rewritten to `gemini-3.6-flash`. |
| `temperature` | `float` | `0.2` | Passed to cloud providers; the Ollama request currently does not include it. |
| `mode` | `"auto" \| "ask" \| "code"` | `"auto"` | Phase 3 stream routing. `"ask"` never edits files, `"code"` runs the tool loop, and `"auto"` classifies the latest user message. Ignored by the rollback-only legacy implementation. |
| `project_id` | `str \| None` | `None` | Project context, saved credentials, workspace writes, and pending file previews. It is supplied in the body by the current UI as well as represented in the URL. |
| `require_plan` | `bool` | `False` | Accepted by the schema; the current chat stream does not use it. |
| `approved_plan` | `str \| None` | `None` | Accepted by the schema; the current chat stream does not use it. |
| `approve_file_changes` | `bool` | `False` | If true, parsed file output is written immediately; otherwise it is returned as pending file data. |

The stream normalizes each message to `role` and `content`: missing roles
default to `user`; list-valued content is reduced to its text parts; empty
assistant messages and leading assistant turns are removed. `images` are not
sent to providers. The endpoint prepends a system message containing
`CODING_SYSTEM_PROMPT` and, when a project ID is present, the project context.

The non-stream `POST /` endpoint returns `success`, `message`,
`modified_files`, `rejected_files`, and `changes_pending_approval`. It routes
through the existing `LLMManager`/`LLMRouter`; this document's event contract
below describes `POST /stream`.

## Chat stream events

`POST /api/v1/projects/{project_id}/chat/stream` returns
`text/event-stream`. Each event is a JSON object in a `data: <json>\n\n` SSE
frame (there is no named SSE `event:` line). Existing consumers dispatch on
the JSON object's `type`.

| `type` | Fields | When emitted |
|---|---|---|
| `activity` | `step: string` | Initially `"Connecting to AI…"`; also used for local Ollama cloud-fallback status. |
| `token` | `content: string` | For every non-empty provider text delta. |
| `error` | `message: string` | Missing provider key, unsupported model, provider HTTP failure, Ollama connection/fallback failure, or another exception. |
| `done` | `modified_files: string[]`, `rejected_files: object[]`, `pending_files: object[]`, `changes_pending_approval: bool`, `phase: "execute"` | Once after generation and optional file-write processing. |

`pending_files` entries have `path`, `content`, optional `delete`,
`original_content`, `added_lines`, and `removed_lines`. When
`approve_file_changes` is false, a
valid model file proposal is described here and `changes_pending_approval` is
true; `modified_files` is empty. When immediate approval is true, the stream
may instead report successful paths in `modified_files` and rejected entries
in `rejected_files`. The endpoint currently does not emit a separate
`[DONE]` frame.

The shared-manager Phase 3 path adds optional event types and optional `done`
fields; existing `activity`, `token`, `error`, and `done` fields remain
available. It emits `mode {mode: "ask" | "code"}` after provider validation.
Coder-loop runs may additionally emit:

| `type` | Fields | Meaning |
|---|---|---|
| `plan` | `plan: string` | Short plan, emitted before edits when the request is large or the model proposes a plan. |
| `tool_call` | `name: string`, `args_summary: string` | Tool call with a redacted, compact argument summary. |
| `tool_result` | `name: string`, `ok: bool`, `summary: string` | Tool outcome with bounded output summary. |
| `file_edit` | `path: string`, `patch: object` | Edit recorded in the temporary workspace; full pending contents are returned in `done.pending_files`. |
| `test_result` | `passed: bool`, `summary: string`, `suite: string` | Test run from the temporary workspace. |
| `approval_required` | `node_id`, `node_name`, `action`, `reason` | HITL-shaped approval notice; the loop stops without executing the gated action. |

For shared-manager code requests, the backend copies the repository to a
temporary workspace, runs the tool loop and tests there, and returns the final
file states as pending changes. The project working copy is unchanged until the
user applies those pending changes. The extended `done` may include loop
`status`, `steps`, `tokens_used`, `elapsed_seconds`, and `test_result`.

Provider selection in this legacy stream is by model-name conditionals:
Mistral, OpenAI, Anthropic/Claude, Gemini, then local Ollama-like names. Cloud
keys are loaded from `config/api_keys.json`, project `*_API_KEY` environment
variables, application settings, then process environment. If local Ollama is
offline, the current fallback tries Mistral when that key exists, otherwise
OpenAI when that key exists; a Gemini key is read but is not used by this
fallback. The existing friendly missing-key, disabled-local-model, unsupported
model, and cloud-fallback messages are user-visible behavior to preserve.

## Model file output and write behavior

For code-generation requests the legacy system prompt asks the model to put a
JSON block at the end of its response, with a `files` array of `{path,
content}` entries. `_extract_json_from_text` accepts a whole-response JSON
object/array, a fenced JSON/code block, or the first decodable JSON object or
array embedded in text. A dictionary's `files` member or a top-level array is
treated as file proposals.

For an existing file, `_smart_merge_code` preserves a header when the model
appears to have returned a partial fragment (for example, omitted imports or
an abrupt leading fragment); otherwise the returned content is treated as a
full replacement. `_write_project_files` limits a response to 20 files and
1 MB per file, resolves each path beneath the project repository, builds a
line patch, applies the edit, and saves the original as a `.bak` file. Existing
content removal is rejected unless `_request_allows_deletions` finds
`remove`, `delete`, `drop`, or `eliminate` in a user message. Rejected paths
include a reason.

The existing UI sends `approve_file_changes: false`. It keeps the proposed
contents as pending changes until the user selects files and calls
`POST /api/v1/projects/{project_id}/chat/apply` with `{files: [{path,
content}]}`. The UI now also sends `allow_deletions: true` only when the
selected pending changes include a deletion, which corresponds to an explicit
user click on Apply. The endpoint writes them, returns `modified_files`,
`rejected_files`, and `undo_available`; the UI then runs project tests. Undo
uses `POST /api/v1/projects/{project_id}/chat/undo` with `{paths: [...]}` and
restores the `.bak` copies. The chat stream also supports immediate writes
when `approve_file_changes` is true.

## Diff and patch endpoints

`DiffViewer` reads the working copy from
`GET /api/v1/projects/{project_id}/files/content?path=...` and the committed
version from `GET /api/v1/projects/{project_id}/git/file?path=...`. If no
committed version exists it displays a new-file diff. Accepting a viewer with
a `patch` prop posts `{workspace_root, patch, create_backup: true}` to
`POST /api/v1/patches/apply`; without that prop the viewer assumes the content
is already on disk and only updates the editor model. Rejecting an existing
file optionally logs the decision through `POST /api/v1/patches/reject`, then
restores the file through `POST /api/v1/projects/{project_id}/git/revert-file`.
The viewer cannot reject/revert a new file.

The patch apply request uses a `StructuredPatch` with `file_path`, `edit_type`,
`hunks` (each with `start_line`, `end_line`, `target_content`, and
`replacement_content`), optional `full_content`, and `explanation`. Apply
resolves the file under `workspace_root`, optionally creates a `.bak`, applies
the patch with `LineDiffEngine`, and returns success, path, edit type, hunk
count, backup path, and a unified diff. Reject accepts optional `patch_id` and
`reason`; it is a logging/no-op endpoint and does not revert disk state.
Although the module header mentions a patch retrieval route, the current
router defines only apply and reject.

## HITL and workflow SSE

The independent `GET /api/v1/stream/{workflow_id}` stream uses named SSE
events. It emits `connected {workflow_id, ts}`, `heartbeat {ts}`,
`node_started {node_id, node_name, role}`,
`node_completed {node_id, details?}`, `node_failed {node_id, error}`,
`hitl_interrupt {node_id, node_name}`, and
`workflow_done {response?}`. These are the SSE event names; the JSON `data`
payload does not include a `type` field because the server removes it before
formatting the named event. `workflowStream` listens for the named events but
its handler switches on `event.type` after parsing only `data`, so the current
frontend does not translate those names back into payload types and does not
update node state from these messages. If a payload does contain an unknown
JSON event type, its switch falls through without changing state.

`GET /api/v1/hitl/pending` lists checkpointed approvals.
`POST /api/v1/hitl/{workflow_id}/approve` accepts optional `comment`, marks
the checkpoint approved, and resumes it. The corresponding reject endpoint
accepts `reason`, marks it rejected, and archives it. `GET
/api/v1/hitl/{workflow_id}/status` returns the checkpoint status and pending
action. The existing chat stream does not currently use this HITL event flow.

## Frontend consumers

The project chat page posts `messages`, `model` (project model or
`gemini-3.6-flash`), `temperature: 0.2`, `project_id`, and the selected
`mode` (`auto`, `ask`, or `code`). It appends `token`
content, displays `activity.step`, and on `done` uses `modified_files` and
`pending_files` to refresh files and present accept/undo UI. It appends
`error.message` to the assistant response. New activity, plan, tool, edit,
test, and approval events are appended as collapsed `AgentActivityLog`
entries. Unknown event types are ignored. The inline editor uses the same
endpoint and continues to consume `token` events.

`AgentActivityLog` currently accepts a list of display strings. The
`workflowStream` service and `GraphVisualizer` consume the separate named
workflow events above. `lib/api.ts` supplies the REST base URL used by these
consumers. New chat events must therefore be optional/additive and unknown
types must remain harmless.

## Compatibility and security requirements

Phase 3 must retain the deletion guard, project context building, project and
environment provider-key lookup, local-to-cloud fallback behavior, and the
friendly provider errors described above. Provider keys must not be logged
and must be redacted from errors.

The repository has a `SecretRedactor` that masks `sk-...` and AWS access-key
patterns, but the current chat path does not call it when constructing model
messages or errors. Redaction is therefore a required security behavior for
the new path, not a behavior verified in the current legacy contract. The
legacy project context currently includes a sorted file tree and up to 15
selected existing files (under 50 KB each), or up to 10 default source files
when no relevant file matches; it skips common generated/dependency folders
and extracts text from selected PDFs/images.
