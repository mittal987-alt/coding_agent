import shutil
import tarfile
from pathlib import Path

SKIP_RESTORE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".next"}


class RestoreEngine:
    """Safely restores a workspace directory from a tar.gz snapshot archive."""

    async def restore(self, archive_path: Path | str, target_dir: Path | str) -> None:
        archive = Path(archive_path)
        target = Path(target_dir).resolve()
        if not archive.exists():
            raise FileNotFoundError(f"Snapshot archive not found: {archive}")

        target.mkdir(parents=True, exist_ok=True)

        # Validate all archive members before modifying the workspace
        with tarfile.open(archive, "r:gz") as tf:
            members = tf.getmembers()
            for member in members:
                member_path = (target / member.name).resolve()
                if member_path != target and target not in member_path.parents:
                    raise ValueError(f"Unsafe path in snapshot archive: {member.name}")

        # Remove existing non-ignored entries so deleted files are also reverted
        for item in list(target.iterdir()):
            if item.name in SKIP_RESTORE_DIRS:
                continue
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()

        # Extract snapshot contents
        with tarfile.open(archive, "r:gz") as tf:
            tf.extractall(path=target, filter="data")
