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

**Important:** Results currently apply to the mock dataset available in this repository. Validation against Team 1's full indexed dataset remains pending.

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

The expected full dataset was not available in this clone. Therefore, its counts and behavior could not be independently validated.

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
- Missing citations produce a warning rather than an error.
- Citation validation is integrated into the RAG response.

Automated citation tests: 2 passed.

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

1. The available dataset contains mock records rather than Team 1's expected full indexed dataset.
2. The expected 762 chunks, 681 symbols and 2,529 relationships could not be verified.
3. Original source files were unavailable for independent citation line verification.
4. Retrieval relevance and graph performance at full dataset scale remain unverified.
5. Integration with Team 1's actual indexed data should be validated once the dataset export is provided.

## 9. Bugs and Fix Recommendations

No reproducible application-code bugs were confirmed during the current validation.

Recommended follow-up checks:

- Repeat retrieval tests using Team 1's actual indexed dataset.
- Verify citation paths and line numbers against original repository files.
- Measure indexing and retrieval performance on the full dataset.
- Verify graph-assisted symbol mapping with actual indexed symbols.
- Repeat API tests against the integrated backend.

## 10. Final Conclusion

The existing mock-data implementation passed all 80 backend automated tests.

Manual validation also confirmed successful keyword, vector and hybrid retrieval, graph construction, dependency exploration, change impact analysis and invalid-input handling.

The implementation is ready for further validation against Team 1's actual indexed dataset. This report does not claim that full-dataset integration or production-scale performance has been verified.

**Validation status: PASS — mock dataset and existing automated tests. Full Team 1 dataset validation: PENDING.**
