#!/usr/bin/env python3
"""Check local app imports and imported names without importing application code."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "backend" / "app"


def module_index() -> tuple[dict[str, Path], dict[str, set[str]]]:
    modules: dict[str, Path] = {}
    definitions: dict[str, set[str]] = {}

    for path in [*APP_ROOT.rglob("*.py"), ROOT / "backend" / "main.py"]:
        if "_legacy" in path.parts:
            continue

        relative = path.relative_to(ROOT / "backend").with_suffix("")
        parts = list(relative.parts)
        if parts[-1] == "__init__":
            parts.pop()
        module = ".".join(parts)
        modules[module] = path

        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (SyntaxError, UnicodeDecodeError):
            definitions[module] = set()
            continue

        names: set[str] = set()

        def collect(statements: list[ast.stmt]) -> None:
            for node in statements:
                if isinstance(
                    node,
                    (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
                ):
                    names.add(node.name)
                elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                    targets = (
                        node.targets
                        if isinstance(node, ast.Assign)
                        else [node.target]
                    )
                    for target in targets:
                        if isinstance(target, ast.Name):
                            names.add(target.id)
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    for alias in node.names:
                        if alias.name != "*":
                            names.add(alias.asname or alias.name.split(".")[0])
                elif isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While)):
                    collect(node.body)
                    collect(node.orelse)
                elif isinstance(node, (ast.With, ast.AsyncWith)):
                    collect(node.body)
                elif isinstance(node, (ast.Try,)):
                    collect(node.body)
                    collect(node.orelse)
                    collect(node.finalbody)
                    for handler in node.handlers:
                        collect(handler.body)

        collect(tree.body)

        definitions[module] = names

    return modules, definitions


def exists_as_module(name: str, modules: dict[str, Path]) -> bool:
    return name in modules or any(candidate.startswith(name + ".") for candidate in modules)


def imported_module(node: ast.ImportFrom, current: str, path: Path) -> str | None:
    if node.level == 0:
        return node.module

    is_package = path.name == "__init__.py"
    package = current if is_package else current.rpartition(".")[0]
    try:
        relative = "." * node.level + (node.module or "")
        return importlib.util.resolve_name(relative, package)
    except (ImportError, ValueError):
        return None


def check_imports() -> list[str]:
    modules, definitions = module_index()
    problems: list[str] = []

    for module, path in modules.items():
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (SyntaxError, UnicodeDecodeError) as error:
            problems.append(f"{path.relative_to(ROOT)}: cannot parse: {error}")
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "app" or alias.name.startswith("app."):
                        if not exists_as_module(alias.name, modules):
                            problems.append(
                                f"{path.relative_to(ROOT)}:{node.lineno}: "
                                f"module {alias.name!r} does not exist"
                            )
            elif isinstance(node, ast.ImportFrom):
                target = imported_module(node, module, path)
                if target is None or not (target == "app" or target.startswith("app.")):
                    continue
                if not exists_as_module(target, modules):
                    problems.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}: "
                        f"module {target!r} does not exist"
                    )
                    continue

                for alias in node.names:
                    if alias.name == "*":
                        continue
                    name = alias.name
                    if (
                        name not in definitions.get(target, set())
                        and not exists_as_module(f"{target}.{name}", modules)
                    ):
                        problems.append(
                            f"{path.relative_to(ROOT)}:{node.lineno}: "
                            f"name {name!r} is not defined in module {target!r}"
                        )

    return problems


if __name__ == "__main__":
    errors = check_imports()
    if errors:
        print("\n".join(errors))
        raise SystemExit(1)
    print("No local app import problems found.")
