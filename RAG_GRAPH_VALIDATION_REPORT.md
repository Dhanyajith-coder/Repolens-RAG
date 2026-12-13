# RepoLens — RAG & Graph Validation Report

**Branch:** `member3/rag-validation`  
**Validation date:** 7 December 2026  
**Scope:** Backend RAG, retrieval, citations, graph construction and APIs  
**Approach:** Validation only; no application code modified.

## 1. Executive Summary

The existing backend implementation was inspected and tested.

- Full backend automated test suite: 80 passed, 0 failed.
- Retrieval and RAG components were tested individually.
- Graph construction, dependency exploration and change impact analysis were tested.
- Citation generation and validation tests passed.
- API tests passed.
- No reproducible application-code failures were identified during the validation performed.

Validation against Team 1's combined indexed dataset has been completed. The results, observations, and limitations of this validation are documented in Section 11.
## 2. Dataset Inspection

The available files are located in `backend/data/`.

| Dataset | Available records |
|---|---:|
| chunks.jsonl | 12 |
| symbols.jsonl | 12 |
| relationships.jsonl | 10 |

Two repositories are present: `repo_123` and `repo_456`.

Team 1's expected reference dataset:

| Metric | Expected |
|---|---:|
| Chunks | 762 |
| Symbols | 681 |
| Relationships | 2,529 |
| Files | 87 |

These counts were initially documented before the combined dataset was available. Subsequent validation against the combined dataset has been completed, with detailed results, observations, and limitations documented in Section 11.

## 3. Retrieval Validation

### Keyword Search

Tested queries:
- `authentication login`
- `password hashing`

Results included relevant chunks from:
- `docs/auth_guide.md`
- `src/auth.py`
- `config/auth_config.yaml`

Keyword retrieval returned relevant results for both queries.

### Vector Search

Tested query:

`How does user authentication work?`

Five results were returned, including:
- `docs/auth_guide.md` — AuthenticationFlow
- `src/auth.py` — authenticate
- `src/auth.py` — login
- `config/auth_config.yaml` — auth_settings
- `src/session.py` — create_session

Semantic retrieval executed successfully.

### Hybrid Search

Tested query:

`How does user authentication work?`

The hybrid search returned five results.

The implementation combines keyword and vector rankings using Reciprocal Rank Fusion (RRF). Results were merged and ordered by the combined ranking score.

### Reranking

The reranker automated test passed. The RAG pipeline also successfully exercised retrieval and reranking through its automated tests.

## 4. Citation Validation

Inspected:
- `app/services/citations.py`
- `app/services/context_builder.py`
- `app/services/rag_pipeline.py`

Findings:
- Citations are generated from selected context chunks.
- Citation metadata includes file paths, symbol names and line ranges.
- Unknown citation IDs are detected.
- Unknown file paths are detected.
- Line ranges outside retrieved context are detected.
- Missing citations produce a warning rather than an error. *(As of 7 December 2026 — see Post-validation updates for the change introduced in PR #3.)*
- Citation validation is integrated into the RAG response.

Automated citation tests: 2 passed. *(At time of validation — see Post-validation updates for current count.)*

**Limitation:** Original source-code files were not present in the available dataset. Citation line ranges could not be independently checked against the original source files.

## 5. Graph Validation

### Graph Construction

| Metric | Result |
|---|---:|
| Total nodes | 12 |
| Total edges | 10 |
| Repositories | 2 |

Repository-specific results:

| Repository | Nodes | Edges |
|---|---:|---:|
| repo_123 | 7 | 6 |
| repo_456 | 5 | 4 |

No cross-repository nodes were found in either repository-specific graph.

### Relationship Integrity

Checked every relationship against the symbol dataset.

- Missing source or target symbol references: None
- Cross-repository relationships: None
- Integrity result: PASS

### Dependency Exploration

Tested `symbol_003` (`find_user`) in `repo_123`.

Upstream results:

| Symbol | Distance |
|---|---:|
| authenticate | 1 |
| create_session | 1 |
| login | 2 |

Downstream results: None.

### Change Impact Analysis

Tested `symbol_003` in `repo_123`.

| Metric | Result |
|---|---:|
| Impacted symbols | 3 |
| Direct impacts | 2 |
| Transitive impacts | 1 |
| Risk level | High |

Affected files:
- `src/auth.py`
- `src/session.py`

The impacted count matched the existing API test expectation.

### Invalid Graph Inputs

- Invalid symbol in dependency lookup returned an empty list.
- Invalid symbol in impact analysis raised `SymbolNotFoundError`.
- Invalid repository raised `RepositoryNotFoundError`.

All behaved as expected.

## 6. API Validation

Inspected `app/api/graph.py` and `app/api/chat.py`.

Tested API coverage includes:

- Repository and code viewer endpoints.
- Architecture graph endpoint.
- Symbol dependency endpoint.
- Change impact endpoint.
- Chat endpoint.
- Streaming chat endpoint.
- LLM status endpoint.
- Repository error handling.
- Conversation isolation.
- Streaming failure handling.

API test suite: 11 passed.

Graph-specific automated tests: 9 passed.

## 7. Full Automated Test Results

Final full-suite command:

`py -3.14 -m pytest -v`

> **Note:** This command used Python 3.14, which was installed on the validator's machine at the time of testing. The project targets Python 3.11. See Post-validation updates for the correct reproduction commands.

Result:

| Metric | Result |
|---|---:|
| Tests collected | 80 |
| Passed | 80 |
| Failed | 0 |
| Warnings | 18 |
| Execution time | 28.01 seconds |

Warnings were dependency deprecation warnings originating from LangSmith and ChromaDB.

No test failures occurred.

Note: Individual test-suite results listed elsewhere in this report overlap with the full suite and should not be added together as unique tests.

## 8. Limitations and Pending Validation

1. Validation against Team 1's combined indexed dataset has been completed. The dataset counts and validation results are documented in Section 11.
2. The combined dataset contains 762 chunks, 681 symbols and 2,529 relationships. These counts were verified during the validation documented in Section 11.
3. Original repository source files were not independently checked to verify citation line ranges.
4. Retrieval relevance and graph behaviour require further evaluation, particularly regarding the 43 collapsed source-target relationship pairs and 578 null relationship targets. *(The 43-pair edge-collapsing issue has since been resolved — see Post-validation updates. The 578 null targets remain an open limitation.)*
5. Actual CrossEncoder reranker behaviour, full LLM answer generation and production-scale performance remain pending validation.
6. Embedding-model provenance has not been independently verified.

## 9. Bugs and Fix Recommendations

No reproducible application-code bugs were confirmed during the validation.

Recommended follow-up improvements and checks:

- Improve retrieval relevance and evaluate the quality of retrieved code chunks.
- Investigate the 43 collapsed source-target relationship pairs and 578 null relationship targets identified during graph construction.
- Verify embedding-model provenance for the existing vector database.
- Independently validate actual CrossEncoder reranker behaviour and ranking quality.
- Validate full LLM answer generation using the combined indexed dataset.
- Evaluate indexing, retrieval and graph performance at production scale.
- Independently verify citation paths and line ranges against the original repository source files.

## 10. Final Conclusion

The existing mock-data implementation passed all 80 backend automated tests.

Manual validation and targeted tests also confirmed successful keyword, vector and hybrid retrieval, graph construction, dependency exploration, change impact analysis and invalid-input handling.

Validation against Team 1's actual combined indexed dataset has been completed. The results, observations and remaining limitations are documented in Section 11.

The completed validation does not imply that every component has been independently verified or that production readiness has been established.

**Validation status: PASS — mock dataset and existing automated tests. Actual combined-dataset validation: COMPLETED WITH OBSERVATIONS AND LIMITATIONS (see Section 11).**




## 11. Actual Combined Dataset Validation

**Validation date:** 11 December 2026  
**Dataset:** Team 1 + Team 2 combined indexed dataset  
**Repository:** `Dhanyajith-coder/Repolens-RAG`

Unlike the earlier mock-data validation, this section records tests performed using the actual combined dataset.

### 11.1 Dataset and Schema Validation

| Dataset | Actual records |
|---|---:|
| chunks.jsonl | 762 |
| symbols.jsonl | 681 |
| relationships.jsonl | 2,529 |
| ChromaDB embeddings | 762 |

- Repository ID: `Dhanyajith-coder/Repolens-RAG`
- JSONL schema validation: PASS
- Schema errors: 0
- Chroma collection: `repolens_chunks`
- Embedding dimension: 384

### 11.2 Graph Construction

| Metric | Result |
|---|---:|
| Graph nodes | 681 |
| Non-null relationship targets | 1,951 |
| Null relationship targets | 578 |
| Graph edges | 1,908 |
| Duplicate source-target pairs collapsed | 43 |

The graph was successfully constructed using NetworkX.

**Observations:**
- 578 relationships with null targets were skipped during graph construction.
- 43 repeated source-target pairs were identified. Analysis of the original relationship records confirmed that all 43 pairs contained two different relationship types: `calls` and `references`. No repeated pairs contained duplicate relationships of the same type.
- These 43 pairs were collapsed into single edges because the graph used NetworkX `DiGraph`, which stored one edge per source-target pair. Therefore, the graph representation did not preserve these as separate edges for each relationship type at the time of this validation. *(See Post-validation updates for the resolution of this limitation.)*
- These observations should be considered when evaluating relationship completeness.

### 11.3 Retrieval Validation

Keyword, vector and hybrid retrieval were executed against the combined dataset.

**Hybrid search query:**

`How does hybrid search combine keyword search and vector search results?`

Results:
- The production implementation `backend/app/retrieval/hybrid_search.py` ranked first.
- The implementation combines keyword and vector search using Reciprocal Rank Fusion (RRF).
- Eight results were returned in the tested query.
- Repository filtering returned results belonging only to `Dhanyajith-coder/Repolens-RAG`.

**Retrieval observation:** Some test files also ranked highly. Retrieval execution succeeded, but relevance ranking can be improved to prioritize production implementation files over tests where appropriate.

### 11.4 Graph-Assisted Retrieval

Tested graph traversal using the actual `hybrid_search` symbol.

- Depth 1 returned 3 related symbols.
- Depth 2 returned 6 related symbols.
- Invalid symbol IDs returned an empty list.
- Depth 0 returned an empty list.

Graph-assisted retrieval executed successfully.

### 11.5 RAG Context Preparation

Test query:

`How does hybrid search combine keyword and vector search?`

Results:

| Metric | Result |
|---|---:|
| Context length | 5,149 characters |
| Citations generated | 5 |
| Maximum token budget | 2,500 |
| Tokens used | 1,288 |
| Tokens remaining | 1,212 |
| Chunks selected | 5 |
| Chunks dropped | 5 |

The five selected chunks fitted within the configured token budget. Five additional candidates were excluded by the maximum chunk-count limit.
The configured maximum chunk count (`max_chunks`) was 5.

The first citation referenced the actual hybrid search implementation.

**Validation scope:** Context preparation, including chunk selection, context formatting and token-budget accounting, was validated against the combined dataset. However, the actual reranker was replaced with an identity/slice function (`results[:limit]`) for this manual run. Therefore, actual reranker ranking behaviour and quality were not validated against the combined dataset.
### 11.6 Citation Validation

Manual citation validation tests were performed to check citation metadata, including citation IDs, file paths and line-range validity. The cited line ranges were not independently verified against the original source files.
- Valid citation with a valid file path and line range: PASS.
- Unknown citation ID: correctly detected.
- Invalid line range: correctly detected.

The citation validation function returned the expected results for both valid and invalid test cases.

### 11.7 Targeted Automated Tests

Command:

`py -3.14 -m pytest backend/tests/test_rag_pipeline.py backend/tests/test_citations.py -v`

> **Note:** This command used Python 3.14. See Post-validation updates for the correct Python 3.11 reproduction command.

| Metric | Result |
|---|---:|
| Tests collected | 10 |
| Passed | 10 |
| Failed | 0 |
| Warnings | 17 |

All 10 targeted tests passed. The warnings were dependency deprecation warnings. *(Test count reflects the suite at the time of this validation — see Post-validation updates for current counts.)*

### 11.8 Actual Dataset Limitations

1. Some test files appear prominently in retrieval results, indicating scope for relevance improvement.
2. ~~The `DiGraph` representation collapses 43 repeated source-target relationship pairs.~~ **Resolved** — see Post-validation updates (14 December 2026).
3. The graph builder skips 578 relationships with null targets.
4. The Chroma embedding dimension matches the configured model dimension, but the original embedding-model provenance was not independently verified.
5. The actual reranker was not evaluated against the combined dataset in the manual RAG preparation test.
6. Full LLM answer generation against the combined dataset was not validated in this test run.
7. These tests do not establish production-scale performance.

### 11.9 Actual Dataset Conclusion

The combined dataset passed JSONL schema validation and was successfully loaded for keyword, vector, hybrid, graph-assisted retrieval and RAG context preparation.

Citation validation and the targeted RAG/citation automated tests also passed.

However, retrieval relevance, relationship completeness, embedding provenance and full LLM answer generation require further validation.

**Actual combined dataset validation status: PASS WITH OBSERVATIONS AND LIMITATIONS.**

---

## Post-validation updates (14 December 2026)

**Updated by:** Integration review following merge of PR #3
(`feature/citation-reliability` → `integration/team1-team2`)

This section documents changes to the codebase that affect findings recorded in the
original validation above. Original results are preserved unmodified as a historical
record of the state on 7–11 December 2026.

### Graph implementation: DiGraph → MultiDiGraph

The graph builder (`backend/app/graph/graph_builder.py`) was updated from
`networkx.DiGraph` to `networkx.MultiDiGraph`. This resolves the edge-collapsing
limitation identified in Sections 11.2 and 11.8.

**Effect:** The 43 source-target symbol pairs that previously appeared as a single
edge (because `DiGraph` stores one edge per source-target pair) are now preserved as
two distinct edges — one for each relationship type (`calls` and `references`).

**Updated graph counts for `Dhanyajith-coder/Repolens-RAG`:**

| Metric | Report (11 Dec 2026) | Current (14 Dec 2026) | Reason for change |
|---|---:|---:|---|
| Graph edges | 1,908 | 1,951 | 43 collapsed pairs now preserved as 2 edges each |
| Graph nodes | 681 | 681 | Unchanged |
| Non-null relationship targets | 1,951 | 1,951 | Unchanged |
| Null relationship targets | 578 | 578 | Unchanged — still skipped by graph builder |

The 578 relationships with null `target_symbol_id` values continue to be skipped
during graph construction. This is expected behaviour and remains an open limitation.

### Citation validation: missing citations now an error

The citation validator (`backend/app/services/citations.py`) was updated in PR #3.
When an answer references no citation IDs despite citations being available in the
context, the validator now records this as a **severity: error**, causing
`validation["valid"]` to return `false`.

This supersedes the finding in Section 4 which stated that missing citations produced
a warning. The updated behaviour is verified by `test_citations.py` on the merged
branch (`backend/tests/test_citations.py`).

### Test suite counts

The test counts in this report reflect the suite at the time of validation
(7–11 December 2026). After PR #3 merged, the test suite expanded across three
separate runners:

| Suite | Runner | At validation (Dec 7–11) | After PR #3 merge (Dec 14) |
|---|---|---:|---:|
| Backend tests (`backend/tests/`) | pytest | 80 | 115 |
| Root integration tests (`tests/`) | pytest | — | 160 |
| Frontend API tests (`frontend/`) | tsx --test | — | 13 |
| **Total** | | **80** | **288** |

The backend suite (80 → 115) covers API, RAG pipeline, citations, retrieval,
graph, and conversation store. The root integration suite (160) covers the analysis,
ingestion, chunking, and storage pipeline. The frontend API suite (13) covers the
TypeScript service layer. These are three distinct runners with no overlapping tests.

The historical counts in Sections 7 and 11.7 are correct for their date.

### Reproduction commands

The commands `py -3.14 -m pytest -v` (Section 7) and
`py -3.14 -m pytest backend/tests/test_rag_pipeline.py backend/tests/test_citations.py -v`
(Section 11.7) used Python 3.14, which was installed on the validator's machine.
The project targets **Python 3.11**. Use the following to reproduce with the standard
project environment:

```powershell
# Backend tests (115) — run from the backend/ directory
cd backend
..\.venv\Scripts\python.exe -m pytest tests/ -v

# Root integration tests (160) — run from the repository root
.venv\Scripts\python.exe -m pytest tests/ -v

# Frontend API tests (13) — run from the frontend/ directory
cd frontend
npm run test:api
```

### Unresolved limitations

The following limitations identified during validation remain open after the PR #3
merge:

1. **578 null relationship targets** — relationships without a resolvable target
   symbol continue to be skipped during graph construction. This is consistent with
   the original report (Section 11.8, item 3).

2. **Test-file retrieval ranking** — test files appear alongside implementation
   files in retrieval results (Section 11.3). The retrieval path bonus added in
   PR #3 does not currently penalise test directories, so this limitation is not
   resolved.

3. **Reranker not validated against the combined dataset** — the actual CrossEncoder
   reranker was replaced with an identity/slice function during the manual RAG
   context preparation test in Section 11.5. Its production ranking quality against
   the full dataset remains unvalidated. The automated tests do exercise the reranker
   code path with the mock dataset, but not with the combined indexed data.

4. **Citation line ranges not independently verified** — indexed chunk line ranges
   were not checked against original repository source files (Section 11.6 and
   Section 4). This limitation applies to the combined dataset only; the automated
   tests validate the citation format and consistency, not the line-range accuracy
   against raw source.

5. **Full LLM answer generation not validated against the combined dataset** —
   end-to-end answer quality using `qwen2.5-coder:1.5b` was not tested against the
   combined indexed data in this validation run (Section 11.6). The automated tests
   exercise generation through `FakeLLM` stubs with the mock dataset.

6. **Embedding model provenance unverified** — the origin of the embeddings in the
   existing ChromaDB collection was not independently confirmed (Section 11.8,
   item 4).

7. **Production-scale performance not established** — the validation tests do not
   cover indexing, retrieval, or graph performance at production scale
   (Section 11.8, item 7).
