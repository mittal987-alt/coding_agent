import hashlib
from pathlib import Path


class SnapshotIntegrity:
    """Computes and verifies SHA-256 checksums for snapshot archives."""

    def checksum(self, file_path: Path | str) -> str:
        path = Path(file_path)
        sha256 = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    def verify(self, file_path: Path | str, expected_checksum: str) -> bool:
        return self.checksum(file_path) == expected_checksum
