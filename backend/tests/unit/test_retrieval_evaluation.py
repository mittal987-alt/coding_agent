import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.eval_retrieval import _score_files

FIXTURES = Path(__file__).parents[1] / "fixtures"
REPOSITORIES = FIXTURES / "retrieval_repos"


def test_retrieval_fixture_queries_have_valid_ground_truth():
    queries = [
        json.loads(line)
        for line in (FIXTURES / "retrieval_queries.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]

    assert len(queries) == 60
    assert len({query["id"] for query in queries}) == len(queries)
    assert Counter(query["type"] for query in queries) == {
        "exact_symbol": 12,
        "usage": 12,
        "conceptual": 12,
        "config": 12,
        "multifile": 12,
    }
    assert {query["repository"] for query in queries} == {
        "python_service",
        "typescript_dashboard",
        "go_api",
    }
    assert Counter(query["repository"] for query in queries) == {
        "python_service": 20,
        "typescript_dashboard": 20,
        "go_api": 20,
    }
    assert all(query["expected_files"] for query in queries)

    for repository in ("python_service", "typescript_dashboard", "go_api"):
        root = REPOSITORIES / repository
        files = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
        assert 50 <= len(files) <= 500
        for query in queries:
            if query["repository"] == repository:
                assert set(query["expected_files"]) <= files


def test_retrieval_metrics_use_unique_file_ranks_and_relevance():
    scores = _score_files(
        ["src/unrelated.py", "src/first.py", "src/second.py"],
        ["src/first.py", "src/second.py"],
    )

    assert scores["recall_at_5"] == 1.0
    assert scores["recall_at_10"] == 1.0
    assert scores["recall_at_20"] == 1.0
    assert scores["mrr"] == 0.5
    assert scores["ndcg_at_10"] == pytest.approx(0.6934264036172708)
