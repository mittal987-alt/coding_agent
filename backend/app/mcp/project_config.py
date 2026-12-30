from __future__ import annotations

import asyncio
import json
import logging
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.mcp.mcp_client import MCPClientManager
from app.mcp.models import MCPServerInfo, MCPTransport
from app.utils.storage_manager import StorageManager

logger = logging.getLogger(__name__)
storage = StorageManager()

_MCP_CONNECT_TIMEOUT_SECONDS = 5.0


class McpServerConfig(BaseModel):
    id: str = Field(default_factory=lambda: f"mcp-{uuid.uuid4().hex[:8]}")
    name: str
    url: str = ""
    transport: MCPTransport = MCPTransport.HTTP
    command: Optional[List[str]] = None
    api_key: Optional[str] = None
    enabled: bool = True


def _mcp_config_path(project_id: str) -> Path:
    cfg_dir = storage.project_path(project_id) / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    return cfg_dir / "mcp_servers.json"


def load_project_mcp_servers(project_id: str) -> List[McpServerConfig]:
    path = _mcp_config_path(project_id)
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [McpServerConfig.model_validate(item) for item in raw]
    except Exception as exc:
        logger.warning("Failed to load MCP config for project %s: %s", project_id, exc)
        return []


def save_project_mcp_servers(
    project_id: str,
    servers: List[McpServerConfig],
) -> List[McpServerConfig]:
    existing_by_id = {s.id: s for s in load_project_mcp_servers(project_id)}
    normalized: List[McpServerConfig] = []

    for srv in servers:
        api_key = srv.api_key
        # Preserve stored key if UI sent masked sentinel or omitted existing key
        if api_key is None or api_key == "***":
            prev = existing_by_id.get(srv.id)
            api_key = prev.api_key if prev else None
        normalized.append(srv.model_copy(update={"api_key": api_key}))

    path = _mcp_config_path(project_id)
    path.write_text(
        json.dumps([s.model_dump(mode="json") for s in normalized], indent=2),
        encoding="utf-8",
    )
    return normalized


def public_mcp_server_dict(srv: McpServerConfig) -> Dict[str, Any]:
    return {
        "id": srv.id,
        "name": srv.name,
        "url": srv.url,
        "transport": srv.transport.value,
        "command": srv.command,
        "enabled": srv.enabled,
        "has_api_key": bool(srv.api_key),
    }


async def connect_project_mcp_servers(
    project_id: str,
) -> tuple[MCPClientManager, List[Dict[str, Any]]]:
    """
    Connect to all enabled MCP servers configured for `project_id` and discover tools.

    Never raises if an external server is unreachable; returns partial statuses instead.
    """
    manager = MCPClientManager()
    configs = [s for s in load_project_mcp_servers(project_id) if s.enabled]
    statuses: List[Dict[str, Any]] = []

    for cfg in configs:
        info = MCPServerInfo(
            id=cfg.id,
            name=cfg.name,
            transport=cfg.transport,
            url=cfg.url or None,
            api_key=cfg.api_key or None,
            command=cfg.command,
        )
        connected = False
        error_msg: Optional[str] = None
        before_count = len(manager.tools_registry)
        try:
            connected = await asyncio.wait_for(
                manager.connect_server(info),
                timeout=_MCP_CONNECT_TIMEOUT_SECONDS,
            )
            if not connected:
                error_msg = "Could not connect or discover tools from server."
        except asyncio.TimeoutError:
            error_msg = f"Timed out after {_MCP_CONNECT_TIMEOUT_SECONDS:.0f}s."
        except Exception as exc:
            error_msg = str(exc)

        discovered_count = len(manager.tools_registry) - before_count
        statuses.append({
            "id": cfg.id,
            "name": cfg.name,
            "url": cfg.url,
            "connected": connected,
            "tool_count": max(0, discovered_count),
            "error": error_msg,
        })

    return manager, statuses
