import ast
import hashlib
from datetime import UTC, datetime
from pathlib import Path

from app.embeddings.chunk_models import CodeChunk
from app.indexers.embedding_index import EmbeddingIndex
from app.indexers.file_index import FileIndex, IndexedFile
from app.indexers.graph_index import GraphIndex
from app.indexers.models import IndexStats, RepositoryMetadata
from app.indexers.repository_index import RepositoryIndex
from app.indexers.symbol_index import IndexedSymbol, SymbolIndex, SymbolKind


class IndexBuilder:

    def __init__(
        self,
        scanner=None,
        parser=None,
        graph_builder=None,
        embedding_builder=None,
    ):
        self.scanner = scanner
        self.parser = parser
        self.graph_builder = graph_builder
        self.embedding_builder = embedding_builder

    def build(
        self,
        workspace,
        workspace_id: int = 1,
    ):
        root = Path(workspace).resolve()
        if not root.is_dir():
            raise FileNotFoundError(f"Workspace directory does not exist: {root}")

        files = FileIndex()
        symbols = SymbolIndex()
        graph = GraphIndex()
        embeddings = EmbeddingIndex()
        content_hash = hashlib.sha256()
        language_counts: dict[str, int] = {}
        indexed_at = datetime.now(UTC)

        excluded = {".git", ".venv", "node_modules", "__pycache__", ".next"}
        for path in sorted(root.rglob("*.py")):
            if any(part in excluded for part in path.parts):
                continue
            relative = path.relative_to(root).as_posix()
            source = path.read_text(encoding="utf-8")
            digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
            content_hash.update(relative.encode("utf-8"))
            content_hash.update(source.encode("utf-8"))
            lines = source.splitlines()
            files.add(
                IndexedFile(
                    path=relative,
                    language="python",
                    sha256=digest,
                    size=path.stat().st_size,
                    lines=len(lines),
                    modified=path.stat().st_mtime,
                    indexed=True,
                )
            )
            language_counts["python"] = language_counts.get("python", 0) + 1
            try:
                tree = ast.parse(source, filename=relative)
            except SyntaxError:
                continue

            module_chunk = CodeChunk(
                workspace_id=workspace_id,
                file=relative,
                language="python",
                start_line=1,
                end_line=max(1, len(lines)),
                content=source,
            )
            embeddings.add(module_chunk)
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                kind = (
                    SymbolKind.CLASS
                    if isinstance(node, ast.ClassDef)
                    else SymbolKind.FUNCTION
                )
                symbol_id = f"{relative}:{node.name}:{node.lineno}"
                chunk = CodeChunk(
                    id=symbol_id,
                    workspace_id=workspace_id,
                    file=relative,
                    language="python",
                    symbol=node.name,
                    kind=kind.value,
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    content="\n".join(lines[node.lineno - 1 : node.end_lineno]),
                )
                symbols.add(
                    IndexedSymbol(
                        id=symbol_id,
                        name=node.name,
                        kind=kind,
                        file=relative,
                    )
                )
                embeddings.add(chunk, symbol_id)

        stats = IndexStats(
            files=files.count(),
            symbols=symbols.count(),
            chunks=embeddings.count(),
        )
        return RepositoryIndex(
            metadata=RepositoryMetadata(
                workspace_id=workspace_id,
                repository_name=root.name,
                workspace_path=str(root),
                indexed_at=indexed_at,
                last_scan=indexed_at,
                repository_hash=content_hash.hexdigest(),
                languages=language_counts,
                stats=stats,
            ),
            files=files,
            symbols=symbols,
            graph=graph,
            embeddings=embeddings,
        )