from pathlib import Path

from app.testing.models import TestSuite


class TestDetector:
    def detect(
        self,
        workspace: Path,
    ) -> TestSuite:

        pytest_configured = (workspace / "pytest.ini").is_file() or (
            (workspace / "tests").is_dir()
            and any((workspace / "tests").rglob("test_*.py"))
        )
        if not pytest_configured:
            config_markers = {
                "pyproject.toml": "[tool.pytest.ini_options]",
                "setup.cfg": "[tool:pytest]",
                "tox.ini": "pytest",
            }
            pytest_configured = any(
                marker
                in (workspace / filename).read_text(encoding="utf-8", errors="replace")
                for filename, marker in config_markers.items()
                if (workspace / filename).is_file()
            )

        if pytest_configured:
            return TestSuite.PYTEST

        if (workspace / "package.json").exists():
            return TestSuite.JEST

        if (workspace / "pubspec.yaml").exists():
            return TestSuite.FLUTTER

        return TestSuite.UNKNOWN
