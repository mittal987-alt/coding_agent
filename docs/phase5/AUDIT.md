# Phase 5 retrieval audit

Audit performed before parser, index, or ranking changes. The baseline runner
and generated fixture set are recorded in
[baseline_retrieval.md](./baseline_retrieval.md); detailed per-query results are
in [baseline_retrieval.json](./baseline_retrieval.json).

## Current behavior

| Area | What is real today | Stubbed, duplicated, or missing | Decision |
|---|---|---|---|
| `app/parser/base/` | Abstract parser, a small parser registry, and extension lookup exist. | No language-spec abstraction; `.go`, `.ts`, `.tsx`, and many other extensions are detected without registered parsers. | **Keep and extend** the registry/detector with explicit per-language capabilities. |
| `app/parser/python/` | Python tree-sitter grammar loading and definition-name queries exist. A registry registration is performed when the package is imported. | `IndexBuilder` does not use this parser. Definitions omit methods, qualified names, signatures, documentation, exports, and parent relationships. Import/call extractors exist but are not connected to indexing. | **Keep and complete** Python parsing; make it the first plugin on the shared parse path. |
| `app/indexers/index_builder.py` | Builds in-memory file, symbol, and chunk indexes; computes content and file hashes. | Directly scans only `*.py`, uses Python `ast` instead of the parser registry, ignores constructor collaborators, includes whole-module chunks plus overlapping symbol chunks, and creates an empty graph. No disk persistence, versioning, or incremental scan exists. | **Keep the `RepositoryIndex` public shape; replace** the builder internals with scanner/parser/chunker/index stages. |
| `app/indexers/file_index.py`, `symbol_index.py`, `embedding_index.py` | In-memory maps, exact/substring symbol search, and chunk-to-symbol association work. | No persistent/index metadata lifecycle, fuzzy/prefix normalization, postings, or update/remove API. `FileIndex.neighbor_chunks` is empty. | **Keep and extend** these public data shapes, adding deterministic update/remove behavior. |
| `app/indexers/graph_index.py` | Declares the repository graph facade expected by retrieval and context expansion. | All methods are hard-coded empty/zero; no graph is built or serialized. | **Keep the facade and implement** file/symbol nodes and typed edges. |
| `app/graph/dependency_graph.py`, `symbol_table.py` | Separate graph and symbol-table concepts are sketched. | They contain module-level sample operations against an imported `asyncio.graph` value rather than usable repository builders; they are not integrated with `RepositoryIndex`. | **Merge** their intended relationships into `GraphIndex`/the parser-produced symbol data; delete the broken duplicate modules once no imports remain. |
| `app/retrieval/hybrid_retriever.py` | Preserves `RetrieverAgent.retrieve -> prompt string`; performs query analysis, retrieval, merging, ranking, expansion, and prompt assembly. | It asks a keyword-overlap adapter for candidates, then BM25 reranks only that shortlist. Graph expansion is empty, there is no vector embedding candidate source or token-budget packing, and query analysis handles only a few literal phrases. | **Keep the agent-facing interface; refactor internals** to parallel symbol, lexical, vector, and graph retrieval with rank fusion. |
| `app/retrieval/vector_retriever.py` | `KeywordVectorRetriever` provides a deterministic, offline overlap search over current chunks. | It is not a vector index. Its `VectorRetriever` class is only a forwarding wrapper. | **Keep keyword retrieval as a lexical fallback/test adapter; delete the redundant forwarding wrapper** after the unified repository retriever is wired. |
| `app/retrieval/ranker.py`, `result_merger.py` | Result deduplication and `rank_bm25`-backed RRF-like rank/structure/degree/source bonuses are implemented. | BM25 is rebuilt over only the retrieved candidates on every call; query/corpus tokenization is whitespace-only. The graph bonus has no effect with the current graph. | **Keep and upgrade** to persistent code-aware BM25 postings and weighted fusion over independently retrieved ranked lists. |
| `app/retrieval/hybrid_search.py` | A second generic RRF implementation for dict-shaped candidates exists. | It is not imported by active retrieval and duplicates the fusion responsibility without sharing candidate types. | **Delete** after tests confirm the active `HybridRetriever` path uses the unified rank-fusion implementation. |
| `app/embeddings/embedding_provider.py`, `embedding_engine.py` | Provider interface and a thin engine wrapper exist. | No repository embedding model selection, dimension metadata, or index consistency checks are wired through these types. | **Keep and complete** as the repository embedding interface; use a deterministic fake in tests. |
| `app/embeddings/faiss_store.py` | A `FaissStore` name exists and is imported by `app/embeddings/retriever.py`. | `FaissStore.add` is only an ellipsis; no search, persistence, or concrete FAISS behavior exists. | **Replace** with the unified repository `VectorStore` implementation. |
| `app/embeddings/retriever.py` | An embedding-search API shape for code chunks is present. | It depends on the nonfunctional store above and has no active application references. | **Delete** once the unified vector retriever is in use; preserve required callers through the repository retriever interface, not this dead API. |
| `app/memory/vector/` | Separate async document-vector memory manager, storage abstraction, and retrieval workflow exist. | `FAISSVectorStore` is declared but implements none of the abstract operations; no repository-code index uses this memory-specific path. It declares another class named `VectorRetriever`. | **Keep the memory domain and its public manager; share the vector-store protocol where practical and rename its retriever to `MemoryVectorRetriever`** so there is one repository `VectorRetriever`, not two ambiguous classes. Implement or explicitly disable the FAISS store rather than claiming it works. |
| Qdrant | Compose/settings/docs expose a Qdrant endpoint/configuration. | No Qdrant client or repository retrieval integration is wired into the current pipeline. | **Keep as optional future storage only**; do not claim it is an implemented repository search backend until a tested adapter exists. |
| README retrieval statements | README currently labels Qdrant hybrid search partial and says a Qdrant-backed path is not wired; the roadmap likewise says to add it. | The status note says FAISS vector search exists, but the code adapter is a stub. The README does not promise tree-sitter coverage or BM25 quality. | **Keep the Qdrant caveat and correct the FAISS wording** in the final documentation to distinguish implemented lexical retrieval from planned vector storage. |

## Baseline benchmark

The yardstick contains **60** synthetic, network-free queries over **3**
repositories: `python_service` (51 files), `typescript_dashboard` (52 files),
and `go_api` (51 files). Each repository falls within the requested 50–500
file range. The query set has 12 each of exact-symbol, usage, conceptual,
configuration, and multi-file questions, with expected paths and expected
symbols where applicable.

The measured current implementation indexes **50/51 Python repository files,
98 symbols, and 148 chunks**. It indexes **0/52 TypeScript files** and **0/51
Go files**. Across the 60 queries it measured **Recall@5 0.100, Recall@10
0.111, Recall@20 0.111, MRR 0.095, nDCG@10 0.094**, **7.71 ms** mean retrieval
latency and **352.8** mean estimated context tokens. Results by query type are
in the baseline report. Retrieval quality and token metrics were unchanged on
re-run, but mean latency differed substantially from the initial run (45.16
ms); treat the single-run timing as provisional and compare timing over
repeated runs. These figures are observations from this machine and this
synthetic dataset, not claims about arbitrary repositories.

`eval_retrieval.py` uses the real current `IndexBuilder`,
`HybridRetriever`, result merger/ranker, and prompt builder with the existing
deterministic keyword adapter. It issues no external embedding/API calls.
Latency is the retrieval/rank/expand portion per query; token count covers the
assembled prompt using the project's 4-characters-per-token estimator.
