from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from time import perf_counter
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = BACKEND_ROOT.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.indexers.index_builder import IndexBuilder
from app.retrieval.hybrid_retriever import HybridRetriever
from app.retrieval.vector_retriever import KeywordVectorRetriever
from app.llm.tokenizer import TokenEstimator

FIXTURE_ROOT = BACKEND_ROOT / "tests" / "fixtures"
REPOSITORY_ROOTS = FIXTURE_ROOT / "retrieval_repos"
QUERY_FILE = FIXTURE_ROOT / "retrieval_queries.jsonl"


def load_queries(path: Path = QUERY_FILE) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _ranked_results(retriever: HybridRetriever, query: str):
    intent = retriever.query_analyzer.analyze(query)
    vector_results = retriever.vector.retrieve(
        query,
        top_k=retriever.vector_limit(intent),
    )
    symbol_results = retriever.symbol.retrieve(query)
    graph_results = []
    for result in symbol_results:
        if result.chunk.symbol:
            graph_results.extend(retriever.graph.retrieve(result.chunk.symbol))
    merged = retriever.merger.merge(
        vector_results,
        symbol_results,
        graph_results,
    )
    ranked = retriever.ranker.rank(query, merged)
    return retriever.expander.expand(ranked), len(ranked)


def _unique_files(results) -> list[str]:
    files: list[str] = []
    seen: set[str] = set()
    for result in results:
        path = result.chunk.file
        if path not in seen:
            files.append(path)
            seen.add(path)
    return files


def _ndcg_at_10(files: list[str], expected: set[str]) -> float:
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, file in enumerate(files[:10], start=1)
        if file in expected
    )
    ideal = sum(
        1.0 / math.log2(rank + 1)
        for rank in range(1, min(len(expected), 10) + 1)
    )
    return dcg / ideal if ideal else 0.0


def _score_files(
    files: list[str],
    expected_files: list[str],
) -> dict[str, float]:
    expected = set(expected_files)
    first_relevant = next(
        (rank for rank, path in enumerate(files, start=1) if path in expected),
        None,
    )
    return {
        f"recall_at_{k}": (
            len(set(files[:k]) & expected) / len(expected) if expected else 0.0
        )
        for k in (5, 10, 20)
    } | {
        "mrr": 1.0 / first_relevant if first_relevant else 0.0,
        "ndcg_at_10": _ndcg_at_10(files, expected),
    }


def _measure_query(
    query: dict[str, Any],
    repository_index,
    retrieval_mode: str,
) -> dict[str, Any]:
    retriever = HybridRetriever(
        repository_index,
        KeywordVectorRetriever(repository_index),
    )
    started = perf_counter()
    results, candidate_count = _ranked_results(retriever, query["query"])
    latency_ms = (perf_counter() - started) * 1000
    files = _unique_files(results)
    prompt = retriever.prompt_builder.build(query["query"], results)
    result = {
        "id": query["id"],
        "repository": query["repository"],
        "type": query["type"],
        "retrieval_mode": retrieval_mode,
        **_score_files(files, query["expected_files"]),
        "latency_ms": latency_ms,
        "context_tokens": TokenEstimator.estimate_text(prompt),
        "candidate_count": candidate_count,
        "expected_files": sorted(query["expected_files"]),
        "retrieved_files_at_20": files[:20],
    }
    expected_symbols = query.get("expected_symbols", [])
    if expected_symbols:
        indexed_names = {
            item.name.casefold()
            for item in repository_index.symbols.find("")
        }
        result["expected_symbols_found"] = [
            symbol
            for symbol in expected_symbols
            if symbol.casefold() in indexed_names
        ]
    return result


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, float | int]:
    if not rows:
        return {
            "queries": 0,
            "recall_at_5": 0.0,
            "recall_at_10": 0.0,
            "recall_at_20": 0.0,
            "mrr": 0.0,
            "ndcg_at_10": 0.0,
            "average_latency_ms": 0.0,
            "average_context_tokens": 0.0,
        }
    metrics = (
        "recall_at_5",
        "recall_at_10",
        "recall_at_20",
        "mrr",
        "ndcg_at_10",
    )
    aggregate: dict[str, float | int] = {
        "queries": len(rows),
        **{
            metric: sum(row[metric] for row in rows) / len(rows)
            for metric in metrics
        },
        "average_latency_ms": sum(row["latency_ms"] for row in rows) / len(rows),
        "average_context_tokens": sum(row["context_tokens"] for row in rows)
        / len(rows),
    }
    return aggregate


def evaluate(queries: list[dict[str, Any]]) -> dict[str, Any]:
    grouped_queries: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for query in queries:
        grouped_queries[query["repository"]].append(query)

    rows = []
    index_stats = {}
    for repository, repository_queries in sorted(grouped_queries.items()):
        repo_root = REPOSITORY_ROOTS / repository
        index = IndexBuilder().build(repo_root, workspace_id=1)
        index_stats[repository] = {
            "files_indexed": index.files.count(),
            "symbols_indexed": index.symbols.count(),
            "chunks_indexed": index.embeddings.count(),
            "fixture_files": sum(1 for path in repo_root.rglob("*") if path.is_file()),
            "languages_indexed": index.metadata.languages,
        }
        rows.extend(
            _measure_query(query, index, "current")
            for query in repository_queries
        )

    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_repository: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_type[row["type"]].append(row)
        by_repository[row["repository"]].append(row)
    return {
        "benchmark": "synthetic-repository-retrieval",
        "retrieval_mode": "current",
        "query_count": len(rows),
        "index_stats": index_stats,
        "overall": _aggregate(rows),
        "by_query_type": {
            key: _aggregate(value) for key, value in sorted(by_type.items())
        },
        "by_repository": {
            key: _aggregate(value) for key, value in sorted(by_repository.items())
        },
        "queries": rows,
    }


def markdown_report(results: dict[str, Any]) -> str:
    lines = [
        "# Current retrieval baseline",
        "",
        "Generated with `python scripts/eval_retrieval.py` on the current "
        "indexing/retrieval implementation. The current repository indexer "
        "only scans Python files; the active vector adapter is the "
        "deterministic keyword-overlap fallback, and graph lookups currently "
        "return no edges. No network or hosted embedding calls are made.",
        "",
        f"Queries: **{results['query_count']}**. Metrics are macro-averaged "
        "per query; recall counts unique expected files. Context token counts "
        "use the project's `TokenEstimator` (4 characters per token).",
        "",
        "## Overall",
        "",
        "| Queries | Recall@5 | Recall@10 | Recall@20 | MRR | nDCG@10 | Avg latency (ms) | Avg context tokens |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
        _metric_row(results["overall"]),
        "",
        "## By query type",
        "",
        "| Query type | Queries | Recall@5 | Recall@10 | Recall@20 | MRR | nDCG@10 | Avg latency (ms) | Avg context tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for query_type, metrics in results["by_query_type"].items():
        lines.append(f"| {query_type} | {_metric_row(metrics)[1:-1]} |")
    lines.extend(
        [
            "",
            "## By repository",
            "",
            "| Repository | Files indexed / fixture files | Symbols | Chunks | Recall@10 | MRR | nDCG@10 | Avg latency (ms) | Avg context tokens |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for repository, stats in results["index_stats"].items():
        metrics = results["by_repository"][repository]
        lines.append(
            f"| {repository} | {stats['files_indexed']} / {stats['fixture_files']} "
            f"| {stats['symbols_indexed']} | {stats['chunks_indexed']} "
            f"| {metrics['recall_at_10']:.3f} | {metrics['mrr']:.3f} "
            f"| {metrics['ndcg_at_10']:.3f} | {metrics['average_latency_ms']:.2f} "
            f"| {metrics['average_context_tokens']:.1f} |"
        )
    lines.append("")
    return "\n".join(lines)


def _metric_row(metrics: dict[str, Any]) -> str:
    return (
        f"| {metrics['queries']} | {metrics['recall_at_5']:.3f} "
        f"| {metrics['recall_at_10']:.3f} | {metrics['recall_at_20']:.3f} "
        f"| {metrics['mrr']:.3f} | {metrics['ndcg_at_10']:.3f} "
        f"| {metrics['average_latency_ms']:.2f} "
        f"| {metrics['average_context_tokens']:.1f} |"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate repository retrieval.")
    parser.add_argument("--queries", type=Path, default=QUERY_FILE)
    parser.add_argument(
        "--json-output",
        type=Path,
        default=REPOSITORY_ROOT / "docs" / "phase5" / "baseline_retrieval.json",
    )
    parser.add_argument(
        "--markdown-output",
        type=Path,
        default=REPOSITORY_ROOT / "docs" / "phase5" / "baseline_retrieval.md",
    )
    parser.add_argument(
        "--generate-fixtures",
        action="store_true",
        help="Generate the deterministic synthetic repository fixtures first.",
    )
    args = parser.parse_args()
    if args.generate_fixtures:
        from generate_retrieval_fixtures import generate

        generate()
    queries = load_queries(args.queries)
    results = evaluate(queries)
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    args.markdown_output.write_text(markdown_report(results), encoding="utf-8")
    print(json.dumps(results["overall"], indent=2))
    print(f"JSON: {args.json_output}")
    print(f"Markdown: {args.markdown_output}")


if __name__ == "__main__":
    main()
