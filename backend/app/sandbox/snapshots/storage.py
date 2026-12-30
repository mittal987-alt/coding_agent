import json
from pathlib import Path
from typing import List, Optional

from .models import WorkspaceSnapshot


class SnapshotStorage:
    """Persists workspace snapshot archives and metadata on disk."""

    def __init__(self, base_dir: Path | str):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.base_dir / "index.json"

    def archive_path(self, snapshot_id: str) -> Path:
        return self.base_dir / f"{snapshot_id}.tar.gz"

    def _read_index(self) -> List[WorkspaceSnapshot]:
        if not self.index_path.exists():
            return []
        try:
            raw = json.loads(self.index_path.read_text(encoding="utf-8"))
            return [WorkspaceSnapshot.model_validate(item) for item in raw]
        except Exception:
            return []

    def _write_index(self, snapshots: List[WorkspaceSnapshot]) -> None:
        payload = [s.model_dump(mode="json") for s in snapshots]
        self.index_path.write_text(
            json.dumps(payload, indent=2),
            encoding="utf-8",
        )

    async def save(self, snapshot: WorkspaceSnapshot) -> WorkspaceSnapshot:
        snapshots = [s for s in self._read_index() if s.id != snapshot.id]
        snapshots.insert(0, snapshot)
        self._write_index(snapshots)
        return snapshot

    async def load(self, snapshot_id: str) -> Optional[WorkspaceSnapshot]:
        for s in self._read_index():
            if s.id == snapshot_id:
                return s
        return None

    async def list_all(self) -> List[WorkspaceSnapshot]:
        return sorted(
            self._read_index(),
            key=lambda s: s.created_at,
            reverse=True,
        )

    async def delete(self, snapshot_id: str) -> bool:
        snapshots = self._read_index()
        filtered = [s for s in snapshots if s.id != snapshot_id]
        if len(filtered) == len(snapshots):
            return False
        self._write_index(filtered)
        archive = self.archive_path(snapshot_id)
        if archive.exists():
            archive.unlink()
        return True
