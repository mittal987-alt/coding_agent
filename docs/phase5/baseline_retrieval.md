# Current retrieval baseline

Generated with `python scripts/eval_retrieval.py` on the current indexing/retrieval implementation. The current repository indexer only scans Python files; the active vector adapter is the deterministic keyword-overlap fallback, and graph lookups currently return no edges. No network or hosted embedding calls are made.

Queries: **60**. Metrics are macro-averaged per query; recall counts unique expected files. Context token counts use the project's `TokenEstimator` (4 characters per token).

## Overall

| Queries | Recall@5 | Recall@10 | Recall@20 | MRR | nDCG@10 | Avg latency (ms) | Avg context tokens |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 60 | 0.100 | 0.111 | 0.111 | 0.095 | 0.094 | 7.71 | 352.8 |

## By query type

| Query type | Queries | Recall@5 | Recall@10 | Recall@20 | MRR | nDCG@10 | Avg latency (ms) | Avg context tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| conceptual |  12 | 0.250 | 0.250 | 0.250 | 0.250 | 0.250 | 0.90 | 531.5  |
| config |  12 | 0.083 | 0.083 | 0.083 | 0.017 | 0.032 | 0.54 | 388.8  |
| exact_symbol |  12 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 36.03 | 174.4  |
| multifile |  12 | 0.167 | 0.222 | 0.222 | 0.208 | 0.190 | 0.80 | 551.5  |
| usage |  12 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.30 | 117.8  |

## By repository

| Repository | Files indexed / fixture files | Symbols | Chunks | Recall@10 | MRR | nDCG@10 | Avg latency (ms) | Avg context tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| go_api | 0 / 51 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.04 | 122.3 |
| python_service | 50 / 51 | 98 | 148 | 0.333 | 0.285 | 0.283 | 23.09 | 814.1 |
| typescript_dashboard | 0 / 52 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.01 | 122.0 |
