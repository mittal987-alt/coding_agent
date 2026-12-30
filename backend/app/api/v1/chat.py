from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
import asyncio
import logging
import shutil
import tempfile
import time
from typing import Any, List, Literal, Optional
from pydantic import BaseModel
from pathlib import Path
from sqlalchemy.orm import Session
import json
import re
import os
import difflib

from app.bootstrap.container import container
from app.agent_tools import AgentToolset
from app.agents.coder_loop import CoderLoop
from app.mcp.project_config import connect_project_mcp_servers
from app.core.security import get_current_user
from app.database.session import get_db
from app.models.chat_run import ChatRun
from app.llm.manager import LLMManager
from app.llm.provider import ChatMessage, MessageRole, ChatRequest, StreamChunk
from app.llm.registry import LLMRegistry
from app.llm.router import LLMRouter, TaskType, RouteRequest
from app.llm.exceptions import ModelNotFoundError, ProviderConnectionError
from app.llm.providers import (
    AnthropicProvider,
    GeminiProvider,
    MistralProvider,
    OpenAIProvider,
    OpenRouterProvider,
)
from app.tools.filesystem.writer import FileWriter
from app.services.document_ingestion import (
    IMAGE_EXTENSIONS,
    PDF_EXTENSIONS,
    extract_document_text,
)
from app.coding.diff_engine import LineDiffEngine
from app.utils.storage_manager import StorageManager
from app.coding.config.settings import settings as _app_settings
from app.sandbox.security.secrets import SecretRedactor

router = APIRouter(dependencies=[Depends(get_current_user)])
logger = logging.getLogger(__name__)
storage = StorageManager()
file_writer = FileWriter()
MAX_AGENT_FILES = 20
MAX_AGENT_FILE_BYTES = 1_000_000
_PROVIDER_SETTINGS_KEYS = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "mistral": "MISTRAL_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}
_PROVIDER_BUILDERS = {
    "openai": lambda key: OpenAIProvider(api_key=key, model="gpt-4o"),
    "anthropic": lambda key: AnthropicProvider(api_key=key),
    "gemini": lambda key: GeminiProvider(api_key=key),
    "mistral": lambda key: MistralProvider(api_key=key),
    "openrouter": lambda key: OpenRouterProvider(api_key=key),
}
_MODEL_PROVIDER_PREFIXES = {
    "openai": ("gpt-",),
    "anthropic": ("claude-",),
    "gemini": ("gemini-",),
    "mistral": ("mistral-", "codestral-"),
    "openrouter": ("openrouter/",),
}
_STREAM_COMPLETE = object()

CODING_SYSTEM_PROMPT = """You are an expert AI coding assistant embedded in a developer workspace.

Answer the user's questions in a clear, helpful manner using standard Markdown. 

When the user asks you to create, modify, or generate code files, you MUST include a JSON block at the VERY END of your response containing the file modifications. Use this exact format:
```json
{
  "files": [
    {
      "path": "relative/path/to/file.py",
      "content": "full complete file content here"
    }
  ]
}
```

CRITICAL RULES FOR FILE MODIFICATIONS & PRESERVING EXISTING CODE:
- When modifying an EXISTING file (provided in the workspace context):
  1. Read the provided file's existing source code in the context carefully.
  2. Your output `content` MUST BE THE FULL, ENTIRE FILE from top to bottom.
  3. You MUST PRESERVE ALL existing code, imports, exports, state, hooks, functions, components, types, and styles.
  4. Merge your new feature additions seamlessly into the existing code at the proper locations.
  5. Remove ONLY the specific lines that need to be removed or replaced.
  6. NEVER output truncated files, partial code snippets (e.g., starting mid-function or starting at line 25), or placeholder comments like "// rest of existing code...".
  7. Your output will REPLACE the existing file on disk. Omitting existing code will DESTROY the user's file. Always output 100% complete files!
    8. Do not remove existing code unless the user's request explicitly asks you to remove, delete, drop, or eliminate it.
- File paths must be relative (e.g. "app/(app)/ads/page.tsx", "src/utils.py"). Never use absolute paths.
- If no files need to be modified or written, answer normally in Markdown and do not include the JSON block.
"""


class ChatRequestPayload(BaseModel):
    messages: List[dict]
    model: str = "gpt-4o-mini"
    temperature: float = 0.2
    mode: Literal["auto", "ask", "code"] = "auto"
    project_id: Optional[str] = None
    require_plan: bool = False
    approved_plan: Optional[str] = None
    approve_file_changes: bool = False


class ApplyFilesPayload(BaseModel):
    files: List[dict]
    allow_deletions: bool = False


class UndoFilesPayload(BaseModel):
    paths: List[str]


def _persist_chat_run(
    db: Session | None,
    *,
    project_id: str | None,
    model: str,
    mode: str,
    status: str,
    messages: list[ChatMessage],
    assistant_response: str,
    tool_calls: list[dict] | None = None,
    files_changed: list[str] | None = None,
    patches: list[dict] | None = None,
    test_result: dict | None = None,
    tokens_used: int = 0,
    elapsed_seconds: float = 0.0,
) -> str | None:
    if db is None:
        return None
    run = ChatRun(
        project_id=project_id,
        model_name=model,
        mode=mode,
        status=status,
        messages=[
            {"role": message.role.value, "content": message.content}
            for message in messages
        ],
        assistant_response=assistant_response,
        tool_calls=tool_calls or [],
        files_changed=files_changed or [],
        patches=patches or [],
        test_result=test_result,
        tokens_used=tokens_used,
        elapsed_seconds=elapsed_seconds,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run.id


def _chat_run_payload(run: ChatRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "project_id": str(run.project_id) if run.project_id else None,
        "model": run.model_name,
        "mode": run.mode,
        "status": run.status,
        "messages": run.messages,
        "assistant_response": run.assistant_response,
        "tool_calls": run.tool_calls,
        "files_changed": run.files_changed,
        "patches": run.patches,
        "test_result": run.test_result,
        "tokens_used": run.tokens_used,
        "elapsed_seconds": run.elapsed_seconds,
        "cost": run.cost,
        "created_at": run.created_at.isoformat(),
    }


def _pending_file_details(project_id: str, files: list) -> list[dict]:
    """Attach the current content and diff statistics to proposed files."""
    repo_path = storage.repository_path(project_id).resolve()
    details = []
    for file_def in files:
        if not isinstance(file_def, dict) or not isinstance(file_def.get("content"), str):
            continue
        path = str(file_def.get("path", "")).strip().lstrip("/")
        is_delete = file_def.get("delete") is True
        target = (repo_path / path).resolve()
        try:
            target.relative_to(repo_path)
        except ValueError:
            continue
        original = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
        added = removed = 0
        for tag, start, end, new_start, new_end in difflib.SequenceMatcher(
            a=original.splitlines(), b=file_def["content"].splitlines()
        ).get_opcodes():
            if tag in ("replace", "insert"):
                added += new_end - new_start
            if tag in ("replace", "delete"):
                removed += end - start
        details.append({
            "path": path,
            "content": file_def["content"],
            "delete": is_delete,
            "original_content": original,
            "added_lines": added,
            "removed_lines": removed,
        })
    return details


def _extract_json_from_text(text: str) -> Any | None:
    """Extract the first valid JSON object or array from an LLM response."""
    candidates = [text.strip()]
    candidates.extend(re.findall(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE))
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character not in "[{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
            return value
        except json.JSONDecodeError:
            continue
    return None


def _smart_merge_code(existing_content: str, new_content: str) -> str:
    """
    Intelligently merge new LLM code output into existing file content if the LLM outputted
    a partial snippet or truncated fragment.
    """
    if not existing_content.strip():
        return new_content

    existing_lines = existing_content.splitlines(keepends=True)
    new_lines = new_content.splitlines(keepends=True)

    # Check for header/import loss or abrupt starting fragments
    existing_imports = [line for line in existing_lines if line.strip().startswith(("import ", "'use client'", '"use client"', "from ", "type ", "interface "))]
    new_imports = [line for line in new_lines if line.strip().startswith(("import ", "'use client'", '"use client"', "from "))]

    has_header_loss = bool(existing_imports) and not bool(new_imports)
    starts_abruptly = new_lines and (
        new_lines[0].strip().startswith("},") or
        new_lines[0].strip().startswith("];") or
        new_lines[0].strip().startswith("return") or
        new_lines[0].strip().startswith("<") or
        (new_lines[0].strip().startswith("export default function") and len(new_lines) > 1 and new_lines[1].strip().startswith("},"))
    )

    if has_header_loss or starts_abruptly:
        # Find header lines in existing_content before the main export/function
        header_lines = []
        for line in existing_lines:
            header_lines.append(line)
            if "export default" in line or "export function" in line or "export const" in line:
                break
        
        abrupt_match = None
        if new_lines:
            first_non_empty = next((l.strip() for l in new_lines if l.strip()), "")
            for idx, ex_line in enumerate(existing_lines):
                if first_non_empty and first_non_empty in ex_line:
                    abrupt_match = idx
                    break
        
        if abrupt_match is not None and abrupt_match > 0:
            return "".join(existing_lines[:abrupt_match]) + new_content
        else:
            missing_header = "".join([l for l in header_lines if l not in new_content])
            return missing_header + "\n" + new_content

    return new_content


def _request_allows_deletions(messages: list) -> bool:
    """Allow destructive edits only when the user explicitly requests them."""
    user_text = " ".join(
        message.get("content", "")
        for message in messages
        if message.get("role") == "user" and isinstance(message.get("content"), str)
    ).lower()
    return bool(re.search(r"\b(remove|delete|drop|eliminate)\b", user_text))


def _patch_removes_content(original_content: str, modified_content: str) -> bool:
    """Return True when a diff contains a deletion opcode."""
    return any(
        tag == "delete"
        for tag, *_ in difflib.SequenceMatcher(
            a=original_content.splitlines(),
            b=modified_content.splitlines(),
        ).get_opcodes()
    )


def _build_project_context(project_id: str, messages: list) -> str:
    """Build repository file tree and inject full content of relevant existing files into prompt context."""
    repo_path = storage.repository_path(project_id)
    if not repo_path.exists():
        return ""

    tree = []
    file_map: dict[str, Path] = {}
    
    for root, _, files in os.walk(repo_path):
        if any(x in root for x in [".git", "node_modules", ".venv", "__pycache__", ".next", "dist", "build"]):
            continue
        rel_root = os.path.relpath(root, repo_path)
        if rel_root == ".":
            rel_root = ""
        for file in files:
            rel_p = os.path.join(rel_root, file).replace("\\", "/").lstrip("/")
            tree.append(rel_p)
            file_map[rel_p] = Path(root) / file

    if not tree:
        return ""

    user_prompt_text = " ".join([
        m.get("content", "") if isinstance(m.get("content"), str) else ""
        for m in messages if m.get("role") == "user"
    ]).lower()
    document_requested = any(
        keyword in user_prompt_text
        for keyword in ["pdf", "image", "photo", "picture", "document", "ocr"]
    )

    relevant_files: list[str] = []
    for rel_p in tree:
        p_lower = rel_p.lower()
        basename = os.path.basename(p_lower)
        name_no_ext = os.path.splitext(basename)[0]

        if rel_p in user_prompt_text or basename in user_prompt_text:
            relevant_files.append(rel_p)
        elif any(kw in user_prompt_text for kw in [name_no_ext, "filter", "ad", "page", "card", "grid", "route", "search"]) and len(name_no_ext) > 2:
            if p_lower.endswith((".tsx", ".ts", ".jsx", ".js", ".py", ".html", ".css", ".json")):
                relevant_files.append(rel_p)
        elif document_requested and Path(p_lower).suffix in PDF_EXTENSIONS | IMAGE_EXTENSIONS:
            relevant_files.append(rel_p)

    selected_files = list(dict.fromkeys(relevant_files))[:15]

    if not selected_files:
        for rel_p in tree:
            if rel_p.endswith((".tsx", ".ts", ".jsx", ".js", ".py")) and ("app/" in rel_p or "components/" in rel_p or "src/" in rel_p):
                selected_files.append(rel_p)
                if len(selected_files) >= 10:
                    break

    context_parts = [f"Current Project Files in Workspace:\n" + "\n".join(sorted(tree))]

    if selected_files:
        context_parts.append("\nEXISTING SOURCE CODE OF RELEVANT WORKSPACE FILES (Use this code to merge changes fully and preserve all existing functionality):")
        for rel_p in selected_files:
            file_path = file_map.get(rel_p)
            if file_path and file_path.exists():
                try:
                    size = file_path.stat().st_size
                    if size < 50000:
                        suffix = file_path.suffix.lower()
                        if suffix in PDF_EXTENSIONS | IMAGE_EXTENSIONS:
                            content = extract_document_text(file_path) or "No content could be extracted."
                        else:
                            content = file_path.read_text(encoding="utf-8", errors="replace")
                        context_parts.append(f"\n--- FILE: {rel_p} ---\n{content}\n--- END FILE ---")
                except Exception:
                    pass

    return "\n".join(context_parts)


def _write_project_files(
    project_id: str,
    files: list,
    *,
    allow_deletions: bool = False,
) -> dict[str, list]:
    """Write approved files and return both successful and rejected paths."""
    repo_path = storage.repository_path(project_id)
    written = []
    rejected = []
    if len(files) > MAX_AGENT_FILES:
        return {
            "written": [],
            "rejected": [{"path": "", "reason": f"Agent proposed {len(files)} files; the limit is {MAX_AGENT_FILES}."}],
        }
    for file_def in files:
        if not isinstance(file_def, dict):
            rejected.append({"path": "", "reason": "Invalid file entry."})
            continue
        rel_path = str(file_def.get("path", "")).strip().lstrip("/")
        content = file_def.get("content")
        if not rel_path or not isinstance(content, str):
            rejected.append({"path": rel_path, "reason": "A relative path and string content are required."})
            continue
        deleting = file_def.get("delete") is True
        if len(content.encode("utf-8")) > MAX_AGENT_FILE_BYTES:
            rejected.append({"path": rel_path, "reason": "File exceeds the 1 MB agent change limit."})
            continue
        target = (repo_path / rel_path).resolve()
        try:
            target.relative_to(repo_path.resolve())
        except ValueError:
            rejected.append({"path": rel_path, "reason": "Path is outside the project repository."})
            continue

        if deleting:
            if not allow_deletions:
                rejected.append({"path": rel_path, "reason": "File deletion requires explicit approval."})
                continue
            if not target.is_file():
                rejected.append({"path": rel_path, "reason": "File to delete was not found."})
                continue
            try:
                existing_content = target.read_text(encoding="utf-8", errors="replace")
                backup = target.with_suffix(target.suffix + ".bak")
                backup.write_text(existing_content, encoding="utf-8")
                target.unlink()
                written.append(rel_path)
            except Exception as exc:
                rejected.append({"path": rel_path, "reason": f"Could not delete file: {exc}"})
            continue

        if target.exists():
            try:
                existing_content = target.read_text(encoding="utf-8", errors="replace")
                merged_content = _smart_merge_code(existing_content, content)
                patch = LineDiffEngine.from_contents(
                    existing_content,
                    merged_content,
                    rel_path,
                    explanation="Validated chat edit",
                )
                if not allow_deletions and _patch_removes_content(existing_content, content):
                    rejected.append({"path": rel_path, "reason": "This edit removes existing content."})
                    continue
                content = LineDiffEngine.apply_patch(existing_content, patch)
                backup = target.with_suffix(target.suffix + ".bak")
                backup.write_text(existing_content, encoding="utf-8")
            except Exception as exc:
                rejected.append({"path": rel_path, "reason": f"Could not apply edit: {exc}"})
                continue

        try:
            file_writer.write(target, content)
            written.append(rel_path)
        except Exception as exc:
            rejected.append({"path": rel_path, "reason": f"Could not write file: {exc}"})
    return {"written": written, "rejected": rejected}


def _load_project_api_keys(project_id: str) -> dict:
    """Load project API keys and environment variables by provider name."""
    # Keys are stored at storage/projects/{id}/config/api_keys.json
    keys_file = storage.project_path(project_id) / "config" / "api_keys.json"
    result = {}
    if keys_file.exists():
        try:
            raw = json.loads(keys_file.read_text())
            for entry in raw:
                provider = entry.get("provider", "").lower()
                value = entry.get("key_value", "")
                if provider and value:
                    result[provider] = value
        except Exception:
            pass

    # Project Environment variables are also valid runtime credentials.
    # Read them from the project record so the Environment settings tab works
    # for providers that are selected in the chat model picker.
    try:
        from app.database.session import SessionLocal
        from app.models.project import Project

        with SessionLocal() as db:
            project = db.query(Project).filter(Project.id == project_id).first()
            for name, value in (project.env_vars or {}).items() if project else {}.items():
                if name.endswith("_API_KEY") and value:
                    result.setdefault(name.removesuffix("_API_KEY").lower(), value)
    except Exception:
        pass

    return result


def _get_api_key(keys: dict, provider: str, settings_attr: str) -> str:
    """Get API key from project keys, then settings object (.env), then os.environ."""
    # 1. Check project-level saved API keys
    for k, v in keys.items():
        if provider in k:
            return v
    # 2. Fall back to .env / environment via Settings object
    val = getattr(_app_settings, settings_attr, None)
    if val:
        return val
    # 3. Final fallback to raw os.environ (in case loaded externally)
    return os.getenv(settings_attr, "")


@router.post("/")
async def chat_endpoint(payload: ChatRequestPayload):
    if not container.llm_manager:
        raise HTTPException(status_code=500, detail="LLM Manager is not initialized")

    system_prompt = CODING_SYSTEM_PROMPT
    if payload.project_id:
        proj_ctx = _build_project_context(payload.project_id, payload.messages)
        if proj_ctx:
            system_prompt += "\n\n" + proj_ctx

    # Build message list with coding system prompt prepended
    all_messages: List[ChatMessage] = [
        ChatMessage(role=MessageRole("system"), content=system_prompt)
    ]
    for msg in payload.messages:
        role = msg.get("role", "user")
        if role not in ["user", "assistant", "system"]:
            role = "user"
        all_messages.append(ChatMessage(
            role=MessageRole(role),
            content=msg.get("content", "")
        ))

    try:
        llm = await container.llm_router.route(RouteRequest(
            task=TaskType.CODING,
            model=payload.model,
        ))

        tokenizer = container.llm_manager.tokenizer
        prepared = tokenizer.prepare_messages(all_messages)

        request = ChatRequest(
            model=llm.model,
            messages=prepared,
            temperature=payload.temperature,
            stream=False,
        )

        response = await llm.complete(request)
        raw_text = response.message.content

        # Try to parse structured JSON from the LLM output
        parsed = _extract_json_from_text(raw_text)

        if parsed and isinstance(parsed, dict):
            message = parsed.get("message", raw_text)
            files_to_write = parsed.get("files", [])
        elif parsed and isinstance(parsed, list):
            message = raw_text
            files_to_write = parsed
        else:
            # Fallback: treat entire output as the message with no file writes
            message = raw_text
            files_to_write = []

        # Write files to disk if a project_id is provided
        modified_files: List[str] = []
        rejected_files: list[dict] = []
        if payload.project_id and files_to_write and payload.approve_file_changes:
            write_result = _write_project_files(
                payload.project_id,
                files_to_write,
                allow_deletions=_request_allows_deletions(payload.messages),
            )
            modified_files = write_result["written"]
            rejected_files = write_result["rejected"]

        return {
            "success": True,
            "message": message,
            "modified_files": modified_files,
            "rejected_files": rejected_files,
            "changes_pending_approval": bool(
                payload.project_id and files_to_write and not payload.approve_file_changes
            ),
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/apply")
async def apply_chat_files(project_id: str, payload: ApplyFilesPayload):
    """Apply file changes after explicit user approval in the workspace UI."""
    result = _write_project_files(
        project_id,
        payload.files,
        allow_deletions=payload.allow_deletions,
    )
    return {
        "success": True,
        "modified_files": result["written"],
        "rejected_files": result["rejected"],
        "undo_available": bool(result["written"]),
    }


@router.get("/runs/{run_id}")
async def get_chat_run(project_id: str, run_id: str, db: Session = Depends(get_db)):
    """Retrieve a persisted project chat run for replay."""
    run = (
        db.query(ChatRun)
        .filter(ChatRun.id == run_id, ChatRun.project_id == project_id)
        .first()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Chat run not found.")
    return _chat_run_payload(run)


@router.post("/undo")
async def undo_chat_files(project_id: str, payload: UndoFilesPayload):
    """Restore the backups created by the most recent approved agent edit."""
    repo_path = storage.repository_path(project_id).resolve()
    restored = []
    rejected = []
    for raw_path in payload.paths:
        path = str(raw_path).strip().lstrip("/")
        target = (repo_path / path).resolve()
        try:
            target.relative_to(repo_path)
        except ValueError:
            rejected.append({"path": path, "reason": "Path is outside the project repository."})
            continue
        backup = target.with_suffix(target.suffix + ".bak")
        if not backup.is_file():
            rejected.append({"path": path, "reason": "No backup is available for this file."})
            continue
        try:
            target.write_text(backup.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
            restored.append(path)
        except Exception as exc:
            rejected.append({"path": path, "reason": f"Could not restore file: {exc}"})
    return {"success": True, "restored_files": restored, "rejected_files": rejected}


def _model_provider_hint(model: str) -> str | None:
    lowered = model.lower()
    if "/" not in lowered:
        for provider, prefixes in _MODEL_PROVIDER_PREFIXES.items():
            if lowered.startswith(prefixes):
                return provider
    if lowered.startswith(("ollama/", "ollama:")) or (
        "/" not in lowered
        and (
            lowered.startswith(("qwen", "llama", "deepseek", "codellama"))
            or ":" in model
        )
    ):
        return "ollama"
    return None


def _project_api_key(project_keys: dict[str, str], provider: str) -> str:
    return next(
        (value for name, value in project_keys.items() if provider in name and value),
        "",
    )


def _project_llm_manager(project_keys: dict[str, str]) -> LLMManager | None:
    base_manager = container.llm_manager
    if base_manager is None:
        return None

    registry = LLMRegistry()
    existing_providers = base_manager.registry.providers()
    existing_provider_names = set(existing_providers)
    changed = False

    for provider_name in existing_providers:
        provider_key = _project_api_key(project_keys, provider_name)
        builder = _PROVIDER_BUILDERS.get(provider_name)
        if provider_key and builder:
            registry.register(builder(provider_key))
            changed = True
        else:
            registry.register(base_manager.registry.get(provider_name))

    for provider_name, builder in _PROVIDER_BUILDERS.items():
        if provider_name in existing_provider_names:
            continue
        provider_key = _get_api_key(
            project_keys,
            provider_name,
            _PROVIDER_SETTINGS_KEYS[provider_name],
        )
        if provider_key:
            registry.register(builder(provider_key))
            changed = True

    if not changed:
        return base_manager

    return LLMManager(
        registry=registry,
        router=LLMRouter(registry=registry),
        tokenizer=base_manager.tokenizer,
        prompt_builder=base_manager.prompt_builder,
        cache=base_manager.cache,
    )


def _missing_provider_key_message(provider: str) -> str:
    messages = {
        "mistral": "No Mistral API key found. Please add it in project Settings → API Keys.",
        "openai": "No OpenAI API key found. Please add it in project Settings → API Keys.",
        "anthropic": "No Anthropic API key found. Please add it in project Settings → API Keys.",
        "gemini": "No Gemini API key found. Add GEMINI_API_KEY in project Settings → API Keys or Environment.",
        "openrouter": "No OpenRouter API key found. Please add it in project Settings → API Keys.",
    }
    return messages.get(
        provider,
        "Could not connect to the selected cloud model. Check the provider API key and selected cloud model in Project Settings.",
    )


def _redact_provider_error(message: str, project_keys: dict[str, str]) -> str:
    known_keys = list(project_keys.values())
    known_keys.extend(
        _get_api_key(project_keys, provider, setting_key)
        for provider, setting_key in _PROVIDER_SETTINGS_KEYS.items()
    )
    for key in known_keys:
        if key:
            message = message.replace(key, "***REDACTED***")
    return SecretRedactor().redact(message)


_GEMINI_FALLBACK_MODELS = (
    "gemini-3.6-flash",
    "gemini-3.6-flash-lite",
)


def _is_transient_unavailable(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        marker in msg
        for marker in ("503", "unavailable", "high demand", "overloaded")
    )


async def _stream_manager_chunks(
    manager: LLMManager,
    messages: list[ChatMessage],
    *,
    model: str,
    temperature: float,
):
    candidate_models = [model]
    if _model_provider_hint(model) == "gemini":
        for fb in _GEMINI_FALLBACK_MODELS:
            if fb != model and fb not in candidate_models:
                candidate_models.append(fb)

    last_exc: Exception | None = None
    for idx, active_model in enumerate(candidate_models):
        chunks: asyncio.Queue[StreamChunk | BaseException | object] = asyncio.Queue()
        emitted_any = False

        async def on_chunk(chunk: StreamChunk) -> None:
            await chunks.put(chunk)

        async def run_stream(m: str = active_model) -> None:
            try:
                await manager.stream(
                    task=TaskType.CODING,
                    messages=messages,
                    model=m,
                    temperature=temperature,
                    on_chunk=on_chunk,
                )
            except Exception as exc:
                await chunks.put(exc)
            finally:
                await chunks.put(_STREAM_COMPLETE)

        task = asyncio.create_task(run_stream())
        try:
            while True:
                chunk = await chunks.get()
                if chunk is _STREAM_COMPLETE:
                    break
                if isinstance(chunk, BaseException):
                    raise chunk
                emitted_any = True
                yield chunk
            await task
            return
        except Exception as exc:
            last_exc = exc
            if (
                not emitted_any
                and idx < len(candidate_models) - 1
                and _is_transient_unavailable(exc)
            ):
                logger.warning(
                    "Model %s returned transient 503/unavailable; falling back to %s",
                    active_model,
                    candidate_models[idx + 1],
                )
                continue
            raise
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    if last_exc is not None:
        raise last_exc


_CODE_REQUEST = re.compile(
    r"\b(fix|implement|add|change|modify|update|refactor|create|delete|remove|"
    r"write|build|debug|resolve|optimi[sz]e|migrate|scaffold|generate|install|"
    r"setup|set up|run (?:the )?tests?|add tests?)\b",
    re.IGNORECASE,
)
_ASK_REQUEST = re.compile(
    r"^\s*(?:what|why|how|explain|describe|tell me|summari[sz]e|"
    r"can you explain|could you explain)\b",
    re.IGNORECASE,
)


def _classify_chat_mode(payload: ChatRequestPayload) -> Literal["ask", "code"]:
    if payload.mode != "auto":
        return payload.mode
    latest_user = next(
        (
            str(message.get("content", ""))
            for message in reversed(payload.messages)
            if message.get("role") == "user"
        ),
        "",
    )
    if _ASK_REQUEST.search(latest_user):
        return "ask"
    if _CODE_REQUEST.search(latest_user):
        return "code"
    return "ask"


def _copy_chat_workspace(source: Path, destination: Path) -> None:
    if not source.is_dir():
        raise NotADirectoryError(f"Project repository does not exist: {source}")
    shutil.copytree(
        source,
        destination,
        dirs_exist_ok=True,
        symlinks=True,
        ignore=shutil.ignore_patterns(
            ".git", ".next", "__pycache__", ".venv", "venv", "build", "dist"
        ),
    )


def _bound_chat_history(
    manager: LLMManager,
    messages: list[ChatMessage],
) -> list[ChatMessage]:
    tokenizer = getattr(manager, "tokenizer", None)
    if tokenizer is None:
        return messages
    context_limit = tokenizer.model.context_window
    system_messages = [message for message in messages if message.role == MessageRole.SYSTEM]
    conversation = [message for message in messages if message.role != MessageRole.SYSTEM]
    latest_user_index = next(
        (
            index
            for index in range(len(conversation) - 1, -1, -1)
            if conversation[index].role == MessageRole.USER
        ),
        None,
    )
    if latest_user_index is None:
        return messages

    latest_user = conversation.pop(latest_user_index)
    while True:
        bounded = [*system_messages, *conversation, latest_user]
        if tokenizer.count_messages(bounded) <= context_limit:
            return bounded
        if conversation:
            conversation.pop(0)
            continue
        raise ValueError(
            "The system prompt and latest user request exceed the model context window."
        )


async def _shared_chat_stream_endpoint(
    payload: ChatRequestPayload,
    db: Session | None = None,
) -> StreamingResponse:
    project_id = payload.project_id
    model = payload.model or _app_settings.DEFAULT_LLM
    if model == "gemini-2.5-flash":
        model = "gemini-3.6-flash"

    project_keys = _load_project_api_keys(project_id) if project_id else {}
    manager = _project_llm_manager(project_keys)
    redactor = SecretRedactor()
    sensitive_values = list(project_keys.values())
    sensitive_values.extend(
        _get_api_key(project_keys, provider, setting)
        for provider, setting in _PROVIDER_SETTINGS_KEYS.items()
    )

    def redact(text: str) -> str:
        for secret in sensitive_values:
            if secret:
                text = text.replace(secret, "***REDACTED***")
        return redactor.redact(text)

    messages: list[ChatMessage] = []
    for message in payload.messages:
        role = message.get("role", "user")
        content = message.get("content", "")
        if isinstance(content, list):
            content = " ".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        if not isinstance(content, str):
            content = str(content)
        if role == "assistant" and not content.strip():
            continue
        if role not in ("user", "assistant", "system", "tool"):
            role = "user"
        messages.append(
            ChatMessage(role=MessageRole(role), content=redact(content))
        )

    while messages and messages[0].role == MessageRole.ASSISTANT:
        messages.pop(0)

    project_context = (
        redact(_build_project_context(project_id, payload.messages))
        if project_id
        else ""
    )
    if len(project_context) > 12_000:
        omitted = len(project_context) - 12_000
        project_context = (
            project_context[:12_000] + f"\n[truncated {omitted} characters]"
        )
    mode = _classify_chat_mode(payload)

    async def generate():
        def sse(event: dict) -> str:
            return "data: " + redact(json.dumps(event)) + "\n\n"

        yield sse({"type": "activity", "step": "Connecting to AI…"})

        if manager is None:
            yield sse({"type": "error", "message": "LLM Manager is not initialized"})
            return

        provider_hint = _model_provider_hint(model)
        if provider_hint in _PROVIDER_SETTINGS_KEYS:
            has_project_key = bool(_project_api_key(project_keys, provider_hint))
            has_global_provider = provider_hint in manager.registry.providers()
            has_global_key = bool(
                _get_api_key(
                    project_keys,
                    provider_hint,
                    _PROVIDER_SETTINGS_KEYS[provider_hint],
                )
            )
            if not has_project_key and not has_global_provider and not has_global_key:
                yield sse({
                    "type": "error",
                    "message": _missing_provider_key_message(provider_hint),
                })
                return

        if provider_hint == "ollama" and not _app_settings.ENABLE_LOCAL_MODELS:
            yield sse({
                "type": "error",
                "message": "Local models are disabled. Select a configured cloud model such as OpenAI, Anthropic, Gemini, or Mistral.",
            })
            return

        yield sse({"type": "mode", "mode": mode})

        if mode == "ask":
            started_at = time.perf_counter()
            ask_prompt = (
                "You are a helpful software engineering assistant. Answer questions "
                "using the supplied project context. Do not edit files or return "
                "machine-readable file-change payloads."
            )
            if project_context:
                ask_prompt += "\n\n" + project_context
            ask_messages = [
                ChatMessage(role=MessageRole.SYSTEM, content=redact(ask_prompt)),
                *messages,
            ]
            ask_messages = _bound_chat_history(manager, ask_messages)
            full_response = ""
            sent_tokens = False
            try:
                async for chunk in _stream_manager_chunks(
                    manager,
                    ask_messages,
                    model=model,
                    temperature=payload.temperature,
                ):
                    if chunk.content:
                        full_response += chunk.content
                        sent_tokens = True
                        yield sse({"type": "token", "content": chunk.content})
            except Exception as exc:
                if (
                    provider_hint == "ollama"
                    and not sent_tokens
                    and isinstance(exc, (ProviderConnectionError, ModelNotFoundError))
                ):
                    fallback_options = (
                        ("mistral", "MISTRAL_API_KEY", "mistral-small-latest", "Mistral"),
                        ("openai", "OPENAI_API_KEY", "gpt-4o", "OpenAI GPT-4o"),
                    )
                    fallback = next(
                        (
                            option
                            for option in fallback_options
                            if _get_api_key(project_keys, option[0], option[1])
                        ),
                        None,
                    )
                    if fallback is None:
                        yield sse({
                            "type": "error",
                            "message": (
                                "Could not connect to the selected cloud model. "
                                "Check the provider API key and selected cloud model in Project Settings."
                            ),
                        })
                        return
                    _, _, fallback_model, provider_label = fallback
                    yield sse({
                        "type": "activity",
                        "step": f"Local Ollama offline. Falling back to {provider_label}…",
                    })
                    try:
                        async for chunk in _stream_manager_chunks(
                            manager,
                            ask_messages,
                            model=fallback_model,
                            temperature=payload.temperature,
                        ):
                            if chunk.content:
                                full_response += chunk.content
                                yield sse({"type": "token", "content": chunk.content})
                    except Exception:
                        yield sse({
                            "type": "error",
                            "message": (
                                "Could not connect to the selected cloud model. "
                                "Check the provider API key and selected cloud model in Project Settings."
                            ),
                        })
                        return
                else:
                    if isinstance(exc, ModelNotFoundError):
                        message = (
                            f"Unsupported model: {model}. Please use Mistral, OpenAI, Anthropic, Gemini, or Ollama."
                        )
                    elif provider_hint == "ollama" and isinstance(exc, ProviderConnectionError):
                        message = (
                            "Could not connect to the selected cloud model. "
                            "Check the provider API key and selected cloud model in Project Settings."
                        )
                    else:
                        message = _redact_provider_error(str(exc), project_keys)
                    yield sse({"type": "error", "message": message})
                    return

            run_id = None
            try:
                run_id = _persist_chat_run(
                    db,
                    project_id=project_id,
                    model=model,
                    mode=mode,
                    status="completed",
                    messages=messages,
                    assistant_response=full_response,
                    elapsed_seconds=round(time.perf_counter() - started_at, 3),
                )
            except Exception as exc:
                if db is not None:
                    db.rollback()
                logger.error(
                    "Could not persist chat run error_type=%s",
                    type(exc).__name__,
                )
                yield sse({
                    "type": "error",
                    "message": "The answer was generated but could not be saved for replay.",
                })

            yield sse({
                "type": "done",
                "modified_files": [],
                "rejected_files": [],
                "pending_files": [],
                "changes_pending_approval": False,
                "phase": "execute",
                "run_id": run_id,
            })
            return

        if not project_id:
            yield sse({
                "type": "error",
                "message": "A project is required for code mode.",
            })
            return

        run_model = model
        if provider_hint == "ollama":
            try:
                await manager.router.route(
                    RouteRequest(task=TaskType.CODING, model=model)
                )
            except (ProviderConnectionError, ModelNotFoundError):
                fallback_options = (
                    ("mistral", "MISTRAL_API_KEY", "mistral-small-latest", "Mistral"),
                    ("openai", "OPENAI_API_KEY", "gpt-4o", "OpenAI GPT-4o"),
                )
                fallback = next(
                    (
                        option
                        for option in fallback_options
                        if _get_api_key(project_keys, option[0], option[1])
                    ),
                    None,
                )
                if fallback is None:
                    yield sse({
                        "type": "error",
                        "message": (
                            "Could not connect to the selected cloud model. "
                            "Check the provider API key and selected cloud model in Project Settings."
                        ),
                    })
                    return
                _, _, run_model, provider_label = fallback
                try:
                    await manager.router.route(
                        RouteRequest(task=TaskType.CODING, model=run_model)
                    )
                except Exception:
                    yield sse({
                        "type": "error",
                        "message": (
                            "Could not connect to the selected cloud model. "
                            "Check the provider API key and selected cloud model in Project Settings."
                        ),
                    })
                    return
                yield sse({
                    "type": "activity",
                    "step": f"Local Ollama offline. Falling back to {provider_label}…",
                })

        yield sse({"type": "activity", "step": "Starting the coding agent…"})
        repo_path = storage.repository_path(project_id).resolve()
        deletion_requested = _request_allows_deletions(payload.messages)
        mcp_manager = None
        try:
            mcp_manager, mcp_statuses = await connect_project_mcp_servers(project_id)
            connected_mcp = [s for s in mcp_statuses if s.get("connected")]
            if connected_mcp:
                yield sse({
                    "type": "activity",
                    "step": f"Connected {len(connected_mcp)} MCP server(s) ({len(mcp_manager.list_available_tools())} tools)…",
                })
            with tempfile.TemporaryDirectory(prefix="coding-agent-chat-") as temp_dir:
                workspace = Path(temp_dir) / "repository"
                _copy_chat_workspace(repo_path, workspace)
                toolset = AgentToolset(
                    workspace,
                    allow_deletions=deletion_requested,
                    sensitive_values=sensitive_values,
                    mcp_manager=mcp_manager,
                )
                events: asyncio.Queue[dict | BaseException | object] = asyncio.Queue()
                result_holder: dict[str, Any] = {}

                async def on_loop_event(event: dict) -> None:
                    if event.get("type") == "approval_required":
                        action = event.get("action", {})
                        tool_name = str(action.get("tool", "tool"))
                        arguments = action.get("arguments", {})
                        node_id = "terminal" if tool_name == "run_command" else "coder"
                        node_name = "Terminal" if node_id == "terminal" else "Coder"
                        event = {
                            "type": "approval_required",
                            "node_id": node_id,
                            "node_name": node_name,
                            "action": {
                                "tool": tool_name,
                                "args_summary": toolset.summarize_arguments(
                                    arguments if isinstance(arguments, dict) else {}
                                ),
                            },
                            "reason": redact(str(event.get("reason", ""))),
                        }
                    await events.put(event)

                async def run_loop(run_model: str) -> None:
                    try:
                        result_holder["result"] = await CoderLoop(manager).run(
                            workspace=workspace,
                            messages=messages,
                            model=run_model,
                            toolset=toolset,
                            retrieval_context=project_context,
                            temperature=payload.temperature,
                            sensitive_values=sensitive_values,
                            on_event=on_loop_event,
                        )
                    except Exception as exc:
                        await events.put(exc)
                    finally:
                        await events.put(_STREAM_COMPLETE)

                loop_task = asyncio.create_task(run_loop(run_model))
                try:
                    while True:
                        event = await events.get()
                        if event is _STREAM_COMPLETE:
                            break
                        if isinstance(event, BaseException):
                            raise event
                        yield sse(event)
                    await loop_task
                finally:
                    if not loop_task.done():
                        loop_task.cancel()
                        try:
                            await loop_task
                        except asyncio.CancelledError:
                            pass

                loop_result = result_holder.get("result")
                if loop_result is None:
                    yield sse({
                        "type": "error",
                        "message": "The coding agent did not produce a result.",
                    })
                    return
                if loop_result.final_answer:
                    yield sse({"type": "token", "content": loop_result.final_answer})

                run_id = None
                try:
                    run_id = _persist_chat_run(
                        db,
                        project_id=project_id,
                        model=run_model,
                        mode=mode,
                        status=loop_result.status,
                        messages=messages,
                        assistant_response=loop_result.final_answer,
                        tool_calls=loop_result.tool_calls,
                        files_changed=loop_result.files_changed,
                        patches=loop_result.patches,
                        test_result=loop_result.test_result,
                        tokens_used=loop_result.tokens_used,
                        elapsed_seconds=loop_result.elapsed_seconds,
                    )
                except Exception as exc:
                    if db is not None:
                        db.rollback()
                    logger.error(
                        "Could not persist chat run error_type=%s",
                        type(exc).__name__,
                    )
                    yield sse({
                        "type": "error",
                        "message": "The coding run completed but could not be saved for replay.",
                    })

                files_to_write = []
                for rel_path in loop_result.files_changed:
                    target = (workspace / rel_path).resolve()
                    try:
                        target.relative_to(workspace.resolve())
                    except ValueError:
                        continue
                    if target.is_file():
                        files_to_write.append({
                            "path": rel_path,
                            "content": target.read_text(
                                encoding="utf-8", errors="replace"
                            ),
                        })
                    elif not target.exists():
                        files_to_write.append({
                            "path": rel_path,
                            "content": "",
                            "delete": True,
                        })

                modified_files: List[str] = []
                rejected_files: list[dict] = []
                pending_files = (
                    _pending_file_details(project_id, files_to_write)
                    if not payload.approve_file_changes
                    else []
                )
                if files_to_write and payload.approve_file_changes:
                    write_result = _write_project_files(
                        project_id,
                        files_to_write,
                        allow_deletions=deletion_requested,
                    )
                    modified_files = write_result["written"]
                    rejected_files = write_result["rejected"]

                yield sse({
                    "type": "done",
                    "modified_files": modified_files,
                    "rejected_files": rejected_files,
                    "pending_files": pending_files,
                    "changes_pending_approval": bool(
                        files_to_write and not payload.approve_file_changes
                    ),
                    "phase": "execute",
                    "status": loop_result.status,
                    "steps": loop_result.steps,
                    "tokens_used": loop_result.tokens_used,
                    "elapsed_seconds": loop_result.elapsed_seconds,
                    "test_result": loop_result.test_result,
                    "run_id": run_id,
                })
        except Exception as exc:
            if isinstance(exc, ModelNotFoundError):
                message = (
                    f"Unsupported model: {model}. Please use Mistral, OpenAI, Anthropic, Gemini, or Ollama."
                )
            elif provider_hint == "ollama" and isinstance(exc, ProviderConnectionError):
                message = (
                    "Could not connect to the selected cloud model. "
                    "Check the provider API key and selected cloud model in Project Settings."
                )
            else:
                message = _redact_provider_error(str(exc), project_keys)
            yield sse({"type": "error", "message": message})
        finally:
            if mcp_manager is not None:
                try:
                    await mcp_manager.disconnect_all()
                except Exception:
                    pass

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/stream")
async def chat_stream_endpoint(
    payload: ChatRequestPayload,
    db: Session = Depends(get_db),
):
    if _app_settings.USE_LEGACY_CHAT:
        return await _legacy_chat_stream_endpoint(payload)
    return await _shared_chat_stream_endpoint(payload, db=db)


async def _legacy_chat_stream_endpoint(payload: ChatRequestPayload):
    """
    Legacy handwritten provider streaming endpoint retained for comparison.
    Emits: data: {"type": "token"|"activity"|"done"|"error", ...}
    """
    import httpx as _httpx

    project_id = payload.project_id
    model = payload.model or _app_settings.DEFAULT_LLM
    # Keep existing projects working after Google's retirement of this model.
    if model == "gemini-2.5-flash":
        model = "gemini-3.6-flash"

    # Load project API keys
    project_keys: dict = {}
    if project_id:
        project_keys = _load_project_api_keys(project_id)

    # Format messages: strip images, drop empty assistant messages (Mistral rejects them)
    messages = []
    for msg in payload.messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if isinstance(content, list):
            text_parts = [c.get("text", "") for c in content if c.get("type") == "text"]
            content = " ".join(text_parts)
        # Skip assistant messages with no content — they cause 400 errors on all providers
        if role == "assistant" and not content.strip():
            continue
        messages.append({"role": role, "content": content})

    # Ensure conversation doesn't start with an assistant turn (some providers reject this)
    while messages and messages[0].get("role") == "assistant":
        messages.pop(0)

    # Inject context
    project_context = ""
    if project_id:
        project_context = "\n\n" + _build_project_context(project_id, payload.messages)

    # Add the system message at the top
    system_msg = CODING_SYSTEM_PROMPT + project_context
    messages.insert(0, {"role": "system", "content": system_msg})


    async def generate():
        full_response = ""
        files_to_write: list = []

        def _sse(obj: dict) -> str:
            return "data: " + json.dumps(obj) + "\n\n"

        def _api_err(provider: str, status: int, body: bytes) -> str:
            msg = f"{provider} API Error {status}: {body.decode('utf-8', errors='replace')}"
            return _sse({"type": "error", "message": msg})

        yield _sse({"type": "activity", "step": "Connecting to AI\u2026"})

        try:
            # ── Mistral ──────────────────────────────────────────────────────
            if "mistral" in model.lower():
                api_key = _get_api_key(project_keys, "mistral", "MISTRAL_API_KEY")
                if not api_key:
                    yield _sse({"type": "error", "message": "No Mistral API key found. Please add it in project Settings \u2192 API Keys."})
                    return

                async with _httpx.AsyncClient(timeout=90) as client:
                    async with client.stream(
                        "POST",
                        "https://api.mistral.ai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        json={"model": model, "messages": messages, "temperature": payload.temperature, "stream": True},
                    ) as resp:
                        if resp.status_code != 200:
                            err = await resp.aread()
                            yield _api_err("Mistral", resp.status_code, err)
                            return
                        async for line in resp.aiter_lines():
                            if not line.startswith("data: "):
                                continue
                            raw = line[6:]
                            if raw.strip() == "[DONE]":
                                break
                            try:
                                chunk = json.loads(raw)
                                token = chunk["choices"][0]["delta"].get("content", "")
                                if token:
                                    full_response += token
                                    yield _sse({"type": "token", "content": token})
                            except Exception:
                                pass

            # ── OpenAI ───────────────────────────────────────────────────────
            elif "gpt" in model.lower() or "openai" in model.lower():
                api_key = _get_api_key(project_keys, "openai", "OPENAI_API_KEY")
                if not api_key:
                    yield _sse({"type": "error", "message": "No OpenAI API key found. Please add it in project Settings \u2192 API Keys."})
                    return

                async with _httpx.AsyncClient(timeout=90) as client:
                    async with client.stream(
                        "POST",
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        json={"model": model, "messages": messages, "temperature": payload.temperature, "stream": True},
                    ) as resp:
                        if resp.status_code != 200:
                            err = await resp.aread()
                            yield _api_err("OpenAI", resp.status_code, err)
                            return
                        async for line in resp.aiter_lines():
                            if not line.startswith("data: "):
                                continue
                            raw = line[6:]
                            if raw.strip() == "[DONE]":
                                break
                            try:
                                chunk = json.loads(raw)
                                token = chunk["choices"][0]["delta"].get("content", "")
                                if token:
                                    full_response += token
                                    yield _sse({"type": "token", "content": token})
                            except Exception:
                                pass

            # ── Anthropic / Claude ───────────────────────────────────────────
            elif "claude" in model.lower() or "anthropic" in model.lower():
                api_key = _get_api_key(project_keys, "anthropic", "ANTHROPIC_API_KEY")
                if not api_key:
                    yield _sse({"type": "error", "message": "No Anthropic API key found. Please add it in project Settings \u2192 API Keys."})
                    return

                sys_msgs = [m["content"] for m in messages if m.get("role") == "system"]
                chat_msgs = [m for m in messages if m.get("role") != "system"]
                payload_data: dict = {"model": model, "max_tokens": 4096, "messages": chat_msgs, "stream": True}
                if sys_msgs:
                    payload_data["system"] = "\n".join(sys_msgs)

                async with _httpx.AsyncClient(timeout=90) as client:
                    async with client.stream(
                        "POST",
                        "https://api.anthropic.com/v1/messages",
                        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"},
                        json=payload_data,
                    ) as resp:
                        if resp.status_code != 200:
                            err = await resp.aread()
                            yield _api_err("Anthropic", resp.status_code, err)
                            return
                        async for line in resp.aiter_lines():
                            if not line.startswith("data: "):
                                continue
                            try:
                                data = json.loads(line[6:])
                                if data.get("type") == "content_block_delta":
                                    token = data.get("delta", {}).get("text", "")
                                    if token:
                                        full_response += token
                                        yield _sse({"type": "token", "content": token})
                            except Exception:
                                pass

            # ── Gemini ───────────────────────────────────────────────────────
            elif "gemini" in model.lower():
                api_key = _get_api_key(project_keys, "gemini", "GEMINI_API_KEY")
                if not api_key:
                    yield _sse({"type": "error", "message": "No Gemini API key found. Add GEMINI_API_KEY in project Settings \u2192 API Keys or Environment."})
                    return

                gemini_messages = []
                for m in messages:
                    role = "user" if m["role"] in ("user", "system") else "model"
                    gemini_messages.append({"role": role, "parts": [{"text": m["content"]}]})

                gemini_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?key={api_key}&alt=sse"
                async with _httpx.AsyncClient(timeout=90) as client:
                    async with client.stream(
                        "POST",
                        gemini_url,
                        headers={"Content-Type": "application/json"},
                        json={"contents": gemini_messages, "generationConfig": {"temperature": payload.temperature}},
                    ) as resp:
                        if resp.status_code != 200:
                            err = await resp.aread()
                            yield _api_err("Gemini", resp.status_code, err)
                            return
                        async for line in resp.aiter_lines():
                            if not line.startswith("data: "):
                                continue
                            try:
                                data = json.loads(line[6:])
                                token = data["candidates"][0]["content"]["parts"][0].get("text", "")
                                if token:
                                    full_response += token
                                    yield _sse({"type": "token", "content": token})
                            except Exception:
                                pass

            # ── Ollama (local) ───────────────────────────────────────────────
            elif "ollama" in model.lower() or ":" in model or any(m in model.lower() for m in ["qwen", "llama", "deepseek", "codellama"]):
                if not _app_settings.ENABLE_LOCAL_MODELS:
                    yield _sse({"type": "error", "message": "Local models are disabled. Select a configured cloud model such as OpenAI, Anthropic, Gemini, or Mistral."})
                    return
                ollama_model = model.replace("ollama/", "").replace("ollama:", "")
                try:
                    async with _httpx.AsyncClient(timeout=120) as client:
                        async with client.stream(
                            "POST",
                            "http://localhost:11434/api/chat",
                            json={"model": ollama_model, "messages": messages, "stream": True},
                        ) as resp:
                            if resp.status_code != 200:
                                err = await resp.aread()
                                yield _api_err("Ollama", resp.status_code, err)
                                return
                            async for line in resp.aiter_lines():
                                try:
                                    data = json.loads(line)
                                    token = data.get("message", {}).get("content", "")
                                    if token:
                                        full_response += token
                                        yield _sse({"type": "token", "content": token})
                                except Exception:
                                    pass
                except (_httpx.ConnectError, _httpx.ConnectTimeout):
                    mistral_key = _get_api_key(project_keys, "mistral", "MISTRAL_API_KEY")
                    openai_key = _get_api_key(project_keys, "openai", "OPENAI_API_KEY")

                    if mistral_key:
                        yield _sse({"type": "activity", "step": "Local Ollama offline. Falling back to Mistral Cloud API…"})
                        try:
                            async with _httpx.AsyncClient(timeout=90) as client:
                                async with client.stream(
                                    "POST",
                                    "https://api.mistral.ai/v1/chat/completions",
                                    headers={"Authorization": f"Bearer {mistral_key}", "Content-Type": "application/json"},
                                    json={"model": "mistral-small-latest", "messages": messages, "temperature": payload.temperature, "stream": True},
                                ) as resp:
                                    if resp.status_code == 200:
                                        async for line in resp.aiter_lines():
                                            if not line.startswith("data: "):
                                                continue
                                            raw = line[6:]
                                            if raw.strip() == "[DONE]":
                                                break
                                            try:
                                                chunk = json.loads(raw)
                                                token = chunk["choices"][0]["delta"].get("content", "")
                                                if token:
                                                    full_response += token
                                                    yield _sse({"type": "token", "content": token})
                                            except Exception:
                                                pass
                                        return
                        except Exception:
                            pass

                    elif openai_key:
                        yield _sse({"type": "activity", "step": "Local Ollama offline. Falling back to OpenAI GPT-4o…"})
                        try:
                            async with _httpx.AsyncClient(timeout=90) as client:
                                async with client.stream(
                                    "POST",
                                    "https://api.openai.com/v1/chat/completions",
                                    headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                                    json={"model": "gpt-4o", "messages": messages, "temperature": payload.temperature, "stream": True},
                                ) as resp:
                                    if resp.status_code == 200:
                                        async for line in resp.aiter_lines():
                                            if not line.startswith("data: "):
                                                continue
                                            raw = line[6:]
                                            if raw.strip() == "[DONE]":
                                                break
                                            try:
                                                chunk = json.loads(raw)
                                                token = chunk["choices"][0]["delta"].get("content", "")
                                                if token:
                                                    full_response += token
                                                    yield _sse({"type": "token", "content": token})
                                            except Exception:
                                                pass
                                        return
                        except Exception:
                            pass

                    yield _sse({
                        "type": "error",
                        "message": (
                            "Could not connect to the selected cloud model. "
                            "Check the provider API key and selected cloud model in Project Settings."
                        )
                    })
                    return

            else:
                yield _sse({"type": "error", "message": f"Unsupported model: {model}. Please use Mistral, OpenAI, Anthropic, Gemini, or Ollama."})
                return

        except Exception as exc:
            yield _sse({"type": "error", "message": str(exc)})
            return

        # Write any code files from the response if project is provided
        modified_files: List[str] = []
        rejected_files: list[dict] = []
        if project_id and full_response:
            parsed = _extract_json_from_text(full_response)
            if parsed:
                if isinstance(parsed, dict):
                    files_to_write = parsed.get("files", [])
                elif isinstance(parsed, list):
                    files_to_write = parsed
                else:
                    files_to_write = []
                    
                if files_to_write and payload.approve_file_changes:
                    write_result = _write_project_files(
                        project_id,
                        files_to_write,
                        allow_deletions=_request_allows_deletions(payload.messages),
                    )
                    modified_files = write_result["written"]
                    rejected_files = write_result["rejected"]

        yield _sse({
            "type": "done",
            "modified_files": modified_files,
            "rejected_files": rejected_files,
            "pending_files": _pending_file_details(project_id, files_to_write)
            if project_id and not payload.approve_file_changes else [],
            "changes_pending_approval": bool(files_to_write and not payload.approve_file_changes),
            "phase": "execute",
        })

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
