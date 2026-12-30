import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.repositories.project_repository import ProjectRepository
from app.schema.response import ApiResponse
from app.utils.storage_manager import StorageManager

router = APIRouter()
storage = StorageManager()


def _verify_project_access(project_id: str, db: Session, current_user: User) -> None:
    project = ProjectRepository(db).get_by_id(project_id)
    if project is None or (project.owner_id is not None and project.owner_id != current_user.id):
        raise HTTPException(status_code=404, detail="Project not found.")


class MemoryCreateRequest(BaseModel):
    content: str
    metadata: Optional[Dict[str, Any]] = None


def _memory_file(project_id: str) -> Path:
    project_dir = storage.project_path(project_id)
    project_dir.mkdir(parents=True, exist_ok=True)
    return project_dir / "memory.json"


def _read_memories(project_id: str) -> List[Dict[str, Any]]:
    path = _memory_file(project_id)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_memories(project_id: str, items: List[Dict[str, Any]]) -> None:
    path = _memory_file(project_id)
    path.write_text(json.dumps(items, indent=2), encoding="utf-8")


@router.get("/session/{project_id}", response_model=ApiResponse)
def list_session_memories(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _verify_project_access(project_id, db, current_user)
    items = _read_memories(project_id)
    return ApiResponse(
        success=True,
        message="Agent memories fetched successfully.",
        data=items,
    )


@router.post("/session/{project_id}", response_model=ApiResponse, status_code=201)
def add_session_memory(
    project_id: str,
    body: MemoryCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _verify_project_access(project_id, db, current_user)
    content = body.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Memory content cannot be empty.")

    items = _read_memories(project_id)
    entry = {
        "id": str(uuid.uuid4()),
        "content": content,
        "created_at": datetime.now(UTC).isoformat(),
        "metadata": body.metadata or {},
    }
    items.insert(0, entry)
    _write_memories(project_id, items)

    return ApiResponse(
        success=True,
        message="Agent memory saved.",
        data=entry,
    )


@router.delete("/session/{project_id}", response_model=ApiResponse)
def clear_session_memories(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _verify_project_access(project_id, db, current_user)
    _write_memories(project_id, [])
    return ApiResponse(
        success=True,
        message="Agent memories cleared.",
        data=[],
    )


@router.delete("/session/{project_id}/{memory_id}", response_model=ApiResponse)
def delete_session_memory(
    project_id: str,
    memory_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _verify_project_access(project_id, db, current_user)
    items = _read_memories(project_id)
    filtered = [m for m in items if m.get("id") != memory_id]
    if len(filtered) == len(items):
        raise HTTPException(status_code=404, detail="Memory item not found.")
    _write_memories(project_id, filtered)
    return ApiResponse(
        success=True,
        message="Agent memory deleted.",
    )
