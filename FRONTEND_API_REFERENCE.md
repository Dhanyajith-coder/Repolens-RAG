# RepoLens Frontend Integration API Reference

This reference describes the FastAPI routes and payloads implemented in the
backend source. Routes and response objects are defined in
`backend/app/api/`; the app, CORS configuration, and shared domain-error handler
are in `backend/app/main.py`, `backend/app/config.py`, and
`backend/app/errors.py`.

## Conventions

- Base URL for local development: `http://127.0.0.1:8000`.
- No endpoint in this backend requires authentication. There is no auth
  dependency or authentication middleware.
- Only chat requests have an explicit Pydantic request model. There are no
  explicit response models; route functions return dictionaries and responses
  are not validated against Pydantic response schemas.
- Repository path parameters use FastAPI's `{repo_id:path}` converter. A
  repository ID such as `Dhanyajith-coder/Repolens-RAG` can therefore contain
  slashes in the path.
- Unless otherwise specified, endpoints have no request body.

## Route inventory

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Basic API welcome/status response |
| GET | `/health` | API and Ollama readiness summary |
| GET | `/api/llm/status` | Detailed Ollama/model status |
| GET | `/api/repos` | List indexed repositories |
| GET | `/api/repos/{repo_id:path}/files` | List a repository's files and symbols |
| GET | `/api/repos/{repo_id:path}/file?path={file_path}` | Fetch indexed chunk excerpts and metadata |
| POST | `/api/chat` | Ask a repository question and receive a complete answer |
| POST | `/api/chat/stream` | Ask a repository question and receive an SSE stream |
| GET | `/api/repos/{repo_id:path}/graph` | Fetch the full React Flow architecture graph |
| GET | `/api/repos/{repo_id:path}/symbols/{symbol_id}/dependencies` | Explore upstream/downstream dependencies |
| GET | `/api/repos/{repo_id:path}/symbols/{symbol_id}/impact` | Analyze symbols and files affected by a change |

FastAPI's default documentation routes are also enabled: `GET /openapi.json`,
`GET /docs`, `GET /docs/oauth2-redirect`, and `GET /redoc`. These are framework
documentation routes, not RepoLens application APIs.

## Service status

### `GET /`

No parameters or body. Response:

```json
{
  "message": "Welcome to RepoLens API",
  "status": "Running successfully",
  "version": "1.0.0"
}
```

`version` comes from application settings.

### `GET /health`

No parameters or body. Response:

```json
{
  "status": "healthy",
  "environment": "development",
  "ollama": {
    "reachable": true,
    "model": "qwen2.5-coder:1.5b",
    "model_ready": true
  }
}
```

The health endpoint returns `"status": "healthy"` independently of Ollama
availability. Inspect `ollama.reachable` and `ollama.model_ready` separately.

### `GET /api/llm/status`

No parameters or body. Response when Ollama is reachable:

```json
{
  "reachable": true,
  "model": "qwen2.5-coder:1.5b",
  "base_url": "http://localhost:11434",
  "models": ["qwen2.5-coder:1.5b"],
  "model_ready": true,
  "detail": ""
}
```

If Ollama is unavailable or the configured model is not installed, the route
still returns a status object with `reachable`, `model_ready`, and `detail`;
`error` is also included when the status check raises an exception.

## Repository selection and file browsing

### `GET /api/repos`

No parameters or body. Response:

```json
{
  "repositories": [
    {
      "repo_id": "Dhanyajith-coder/Repolens-RAG",
      "commit_sha": "commit-sha",
      "chunk_count": 762,
      "symbol_count": 681,
      "relationship_count": 2529,
      "file_count": 87,
      "files": ["README.md", "src/main.py"]
    }
  ]
}
```

Each repository entry contains `repo_id`, `commit_sha`, `chunk_count`,
`symbol_count`, `relationship_count`, `file_count`, and the sorted `files` path
list. Use `repo_id` as the selection value for the other repository routes.

### `GET /api/repos/{repo_id:path}/files`

Required path parameter: `repo_id`. No query parameters or body. Response:

```json
{
  "repo_id": "Dhanyajith-coder/Repolens-RAG",
  "files": [
    {
      "file_path": "src/main.py",
      "chunk_count": 2,
      "symbols": [
        {
          "symbol_id": "symbol-id",
          "symbol_name": "main",
          "symbol_type": "function",
          "start_line": 1,
          "end_line": 12
        }
      ]
    }
  ]
}
```

Each file entry has `file_path`, `chunk_count`, and `symbols`. Each symbol entry
has `symbol_id`, `symbol_name`, `symbol_type`, `start_line`, and `end_line`.
Files without symbols may have an empty `symbols` array.

### `GET /api/repos/{repo_id:path}/file?path={file_path}`

Required path parameter: `repo_id`. Required query parameter: `path`, a
non-empty file path. No body. URL-encode the file path as a query value.

Example request:

```text
GET /api/repos/Dhanyajith-coder/Repolens-RAG/file?path=tests%2Ftest_symbol_extractor.py
```

Response:

```json
{
  "repo_id": "Dhanyajith-coder/Repolens-RAG",
  "file_path": "tests/test_symbol_extractor.py",
  "source_available": false,
  "total_lines": null,
  "content": "… indexed chunk excerpts joined with blank lines …",
  "chunks": [
    {
      "chunk_id": "chunk-id",
      "repo_id": "Dhanyajith-coder/Repolens-RAG",
      "commit_sha": "commit-sha",
      "blob_sha": "blob-sha",
      "file_path": "tests/test_symbol_extractor.py",
      "symbol_name": "test_symbol_extractor",
      "start_line": 1,
      "end_line": 20,
      "chunk_type": "code",
      "content": "… chunk text …"
    }
  ]
}
```

`chunks` contains matching indexed records, not full source files. This backend
does not persist the original repository files, so `source_available` is
`false` and `total_lines` is `null`. `content` joins the stored chunk text
without padding; each chunk's recorded line range is metadata and is not
verified against an original source file.

## Chat request model and complete answers

Both chat routes accept the `ChatRequest` JSON object:

```json
{
  "repo_id": "Dhanyajith-coder/Repolens-RAG",
  "query": "Where is the application entry point?",
  "conversation_id": "optional-conversation-id",
  "history": [
    {"role": "user", "content": "What does this project do?"},
    {"role": "assistant", "content": "It provides repository analysis."}
  ],
  "top_k": 5,
  "token_budget": 2500,
  "use_graph": true
}
```

Field constraints and defaults:

| Field | Required | Constraint/default |
|---|---|---|
| `repo_id` | Yes | String, minimum length 1 |
| `query` | Yes | String, length 1–4000 |
| `conversation_id` | No | String or null; maximum 128 characters; omitted/blank values create an ID |
| `history` | No | Array or null; maximum 20 entries, each a string-to-string object |
| `top_k` | No | Integer or null; 1–20; configured default when omitted |
| `token_budget` | No | Integer or null; 100–16000; configured default when omitted |
| `use_graph` | No | Boolean; defaults to `true` |

History processing accepts only `user` and `assistant` roles with non-empty
content, truncates accepted message content to 4000 characters, and keeps at
most 20 messages. Conversations are persisted and scoped by repository. A
provided history seeds a new conversation; an existing conversation uses its
stored history.

### `POST /api/chat`

Request body: `ChatRequest`. Response:

```json
{
  "repo_id": "Dhanyajith-coder/Repolens-RAG",
  "query": "Where is the application entry point?",
  "condensed_query": "Where is the application entry point?",
  "answer": "The entry point is in … [C1]",
  "citations": [
    {
      "citation_id": "C1",
      "chunk_id": "chunk-id",
      "repo_id": "Dhanyajith-coder/Repolens-RAG",
      "file_path": "src/main.py",
      "symbol_name": "main",
      "start_line": 1,
      "end_line": 12,
      "chunk_type": "code",
      "excerpt": "A compact excerpt from the selected chunk"
    }
  ],
  "validation": {
    "valid": true,
    "referenced": ["C1"],
    "issues": []
  },
  "budget": {
    "max_tokens": 2500,
    "used_tokens": 500,
    "remaining_tokens": 2000,
    "chunks_considered": 5,
    "chunks_selected": 2,
    "chunks_dropped": 0
  },
  "conversation_id": "conversation-id"
}
```

The response fields are `repo_id`, `query`, `condensed_query`, `answer`,
`citations`, `validation`, `budget`, and `conversation_id`. With no retrieved
context, `answer` is the backend's no-relevant-code message and `citations` is
empty.

## Chat streaming (SSE)

### `POST /api/chat/stream`

Request body: same `ChatRequest` schema as `POST /api/chat`. The response is a
Server-Sent Events stream. Each frame has an `event:` name and a JSON-encoded
`data:` value.

Event formats:

```text
event: metadata
data: {"repo_id":"Dhanyajith-coder/Repolens-RAG","query":"…","conversation_id":"…","condensed_query":"…","citations":[],"budget":{}}

event: token
data: {"token":"text fragment"}

event: done
data: {"answer":"complete answer","conversation_id":"…","query":"…","condensed_query":"…","citations":[],"validation":{"valid":true,"referenced":[],"issues":[]},"budget":{}}
```

The `metadata` event is emitted after retrieval and contains `repo_id`, `query`,
`conversation_id`, `condensed_query`, `citations`, and `budget`. One or more
`token` events contain answer fragments. `done` contains the complete answer
and final citation validation/budget information.

For no-context answers, the stream emits `metadata`, one `token` containing the
fallback answer, and `done`.

Errors emitted in the stream use:

```text
event: error
data: {"error":"description","status_code":404}
```

The `status_code` is part of the SSE data. Retrieval, generation, and persistence
errors can be sent after streaming begins, so the HTTP response status alone
does not indicate whether the stream completed successfully. Request validation
errors happen before the stream and use the standard HTTP 422 response.

**Frontend note:** This is a POST endpoint with a JSON body. Native browser
`EventSource` cannot send that request; use `fetch` and parse the response
stream's SSE frames. Check for an `error` event as well as `done`.

## Graph visualization and symbol analysis

Graph node and edge objects are formatted for React Flow.

### `GET /api/repos/{repo_id:path}/graph`

Required path parameter: `repo_id`. No query parameters or body. Response:

```json
{
  "repo_id": "Dhanyajith-coder/Repolens-RAG",
  "nodes": [
    {
      "id": "symbol-id",
      "type": "default",
      "position": {"x": 0, "y": 0},
      "data": {
        "symbol_id": "symbol-id",
        "label": "main",
        "symbol_name": "main",
        "qualified_name": "package.main",
        "symbol_type": "function",
        "file_path": "src/main.py",
        "start_line": 1,
        "end_line": 12,
        "in_degree": 1,
        "out_degree": 2,
        "role": "default",
        "hop_distance": null
      }
    }
  ],
  "edges": [
    {
      "id": "relationship-id",
      "source": "symbol-id",
      "target": "other-symbol-id",
      "label": "calls",
      "animated": true,
      "data": {
        "relationship_id": "relationship-id",
        "relationship_type": "calls",
        "confidence": "resolved"
      }
    }
  ],
  "files": [
    {
      "file_path": "src/main.py",
      "symbols": [
        {
          "symbol_id": "symbol-id",
          "symbol_name": "main",
          "qualified_name": "package.main",
          "symbol_type": "function",
          "start_line": 1,
          "end_line": 12
        }
      ]
    }
  ],
  "stats": {
    "symbol_count": 681,
    "relationship_count": 1908,
    "file_count": 87
  }
}
```

Node `data` also has `role` and `hop_distance`; edges use relationship type
for `label` and set `animated` when the relationship type is `"calls"`.

### `GET /api/repos/{repo_id:path}/symbols/{symbol_id}/dependencies`

Required path parameters: `repo_id`, `symbol_id`. Query parameters:

- `depth`: integer, default `1`, range 1–5.
- `direction`: `"upstream"`, `"downstream"`, or `"both"`; default `"both"`.

No body. Response:

```json
{
  "repo_id": "Dhanyajith-coder/Repolens-RAG",
  "symbol": {
    "symbol_id": "symbol-id",
    "symbol_name": "main",
    "qualified_name": "package.main",
    "symbol_type": "function",
    "file_path": "src/main.py",
    "start_line": 1,
    "end_line": 12,
    "distance": 0
  },
  "depth": 1,
  "direction": "both",
  "upstream": [],
  "downstream": [],
  "nodes": [],
  "edges": []
}
```

`upstream` and `downstream` contain symbol summaries with the same fields as
`symbol`, including `distance`. `nodes` and `edges` are React Flow-compatible
and represent the selected subgraph.

### `GET /api/repos/{repo_id:path}/symbols/{symbol_id}/impact`

Required path parameters: `repo_id`, `symbol_id`. Query parameter `depth` is
an integer, default `3`, range 1–6. No body. Response:

```json
{
  "repo_id": "Dhanyajith-coder/Repolens-RAG",
  "target_symbol": {
    "symbol_id": "symbol-id",
    "symbol_name": "main",
    "qualified_name": "package.main",
    "symbol_type": "function",
    "file_path": "src/main.py",
    "start_line": 1,
    "end_line": 12,
    "distance": 0
  },
  "depth": 3,
  "risk_level": "low",
  "impacted_count": 0,
  "direct_count": 0,
  "transitive_count": 0,
  "affected_files": [],
  "impacted_symbols": [],
  "nodes": [],
  "edges": []
}
```

`risk_level` is `"low"`, `"medium"`, or `"high"`. Entries in
`impacted_symbols` contain the symbol summary fields plus `impact_type`
(`"direct"` or `"transitive"`). `nodes` and `edges` represent the impact
subgraph.

## Citations and validation

Chat citations have these fields:

```json
{
  "citation_id": "C1",
  "chunk_id": "chunk-id",
  "repo_id": "Dhanyajith-coder/Repolens-RAG",
  "file_path": "src/main.py",
  "symbol_name": "main",
  "start_line": 1,
  "end_line": 12,
  "chunk_type": "code",
  "excerpt": "Compact excerpt text"
}
```

The citation validation object is:

```json
{
  "valid": true,
  "referenced": ["C1"],
  "issues": [
    {
      "severity": "warning",
      "type": "no_citations",
      "detail": "The answer did not reference any retrieved citation ids."
    }
  ]
}
```

`valid` is false only when there is an error-severity issue. Implemented issue
types include `unknown_citation`, `unknown_file`, `line_out_of_range`, and
`no_citations`; the latter is a warning. A citation UI can use
`file_path`, `start_line`, and `end_line` to link an answer back to the file.

## Error handling

The shared domain-error handler returns:

```json
{
  "detail": "Human-readable description",
  "error_type": "RepositoryNotFoundError"
}
```

- **404:** Unknown repository, file, or symbol. `detail` identifies the missing
  item; `error_type` is respectively `RepositoryNotFoundError`,
  `FileNotFoundInRepoError`, or `SymbolNotFoundError`.
- **422:** FastAPI/Pydantic request validation errors, including missing
  required fields, invalid query values, or values outside declared limits.
  The response uses FastAPI's standard `{"detail": [...]}` validation format.
- **503:** `LLMUnavailableError`, such as when Ollama/model generation is
  unavailable; the response uses the shared domain-error format.
- **Other domain errors:** `RepoLensError` defaults to HTTP 400 and uses the
  same `detail`/`error_type` shape.
- **SSE errors:** Errors caught by `/api/chat/stream` are sent as an `error`
  event with `data` JSON `{"error":"…","status_code":400}` (status varies by
  error). They are not necessarily HTTP error responses once streaming has
  started.

## CORS

The source defaults allow these origins:

- `http://localhost:5173`
- `http://127.0.0.1:5173`
- `http://localhost:3000`
- `http://127.0.0.1:3000`

`allow_credentials` is true; `allow_methods` and `allow_headers` are `"*"`.
Settings can be overridden by environment or the backend `.env` file, so these
are source defaults rather than a guarantee of the running deployment's
effective values.

## Frontend capability map

- Repository selection: `GET /api/repos`
- File browser: `GET /api/repos/{repo_id:path}/files` and
  `GET /api/repos/{repo_id:path}/file?path={file_path}`
- Repository questions: `POST /api/chat`
- Streaming answers: `POST /api/chat/stream`
- Citation display and source navigation: `citations` and `validation` in chat
  responses
- Architecture graph visualization: `GET /api/repos/{repo_id:path}/graph`
- Symbol dependency exploration:
  `GET /api/repos/{repo_id:path}/symbols/{symbol_id}/dependencies`
- Change impact analysis:
  `GET /api/repos/{repo_id:path}/symbols/{symbol_id}/impact`

There is no `/ask` route in this backend. The implemented question endpoints
are `/api/chat` and `/api/chat/stream`.

## Details to verify in the target deployment

- Effective CORS origins, since environment variables or `.env` can override
  the source defaults.
- Available repository IDs, commit SHAs, and dataset counts, which depend on
  the configured data directory.
- Ollama reachability and configured model readiness.
- Whether the frontend's hosting/proxy setup preserves streaming response
  chunks and SSE frames without buffering.
