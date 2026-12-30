import tarfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import List, Optional

from .integrity import SnapshotIntegrity
from .models import SnapshotStatus, WorkspaceSnapshot
from .restore import RestoreEngine
from .storage import SnapshotStorage

SKIP_SNAPSHOT_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".next", "snapshots"}


class SnapshotManager:
    """Creates, lists, restores, and deletes workspace snapshots."""

    def __init__(
        self,
        storage: SnapshotStorage,
        integrity: Optional[SnapshotIntegrity] = None,
        restore_engine: Optional[RestoreEngine] = None,
    ):
        self.storage = storage
        self.integrity = integrity or SnapshotIntegrity()
        self.restore_engine = restore_engine or RestoreEngine()

    async def create(
        self,
        workspace: Path | str,
        execution_id: str = "manual",
        label: Optional[str] = None,
    ) -> WorkspaceSnapshot:
        workspace_path = Path(workspace).resolve()
        if not workspace_path.exists():
            raise FileNotFoundError(f"Workspace directory not found: {workspace_path}")

        snapshot_id = f"snap-{uuid.uuid4().hex[:12]}"
        archive_path = self.storage.archive_path(snapshot_id)
        archive_path.parent.mkdir(parents=True, exist_ok=True)

        file_count = 0
        with tarfile.open(archive_path, "w:gz") as tf:
            for item in sorted(workspace_path.rglob("*")):
                rel = item.relative_to(workspace_path)
                if any(part in SKIP_SNAPSHOT_DIRS for part in rel.parts):
                    continue
                if item.is_file():
                    tf.add(item, arcname=rel.as_posix())
                    file_count += 1

        size_bytes = archive_path.stat().st_size
        checksum = self.integrity.checksum(archive_path)

        snapshot = WorkspaceSnapshot(
            id=snapshot_id,
            workspace=str(workspace_path),
            execution_id=execution_id,
            created_at=datetime.now(UTC),
            size_bytes=size_bytes,
            checksum=checksum,
            status=SnapshotStatus.CREATED,
            label=label,
            file_count=file_count,
        )
        return await self.storage.save(snapshot)

    async def list(self) -> List[WorkspaceSnapshot]:
        return await self.storage.list_all()

    async def restore(
        self,
        snapshot_id: str,
        target_workspace: Optional[Path | str] = None,
    ) -> WorkspaceSnapshot:
        snapshot = await self.storage.load(snapshot_id)
        if snapshot is None:
            raise FileNotFoundError(f"Snapshot '{snapshot_id}' not found.")

        archive_path = self.storage.archive_path(snapshot_id)
        if not self.integrity.verify(archive_path, snapshot.checksum):
            raise ValueError(f"Checksum mismatch for snapshot '{snapshot_id}'.")

        destination = Path(target_workspace) if target_workspace else Path(snapshot.workspace)
        await self.restore_engine.restore(archive_path, destination)

        updated = snapshot.model_copy(update={"status": SnapshotStatus.RESTORED})
        return await self.storage.save(updated)

    async def delete(self, snapshot_id: str) -> bool:
        return await self.storage.delete(snapshot_id)
