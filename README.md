# RepoLens

**AI-Powered Software Repository Analysis and Architecture Exploration Using Retrieval-Augmented Generation**

---

## Table of Contents

1. [Introduction](#introduction)
2. [Problem Statement](#problem-statement)
3. [Proposed Solution](#proposed-solution)
4. [Features](#features)
5. [Architecture](#architecture)
6. [Technology Stack](#technology-stack)
7. [Folder Structure](#folder-structure)
8. [Installation](#installation)
9. [Environment Setup](#environment-setup)
10. [Backend Startup](#backend-startup)
11. [Frontend Startup](#frontend-startup)
12. [Ollama Setup](#ollama-setup)
13. [Dataset Setup](#dataset-setup)
14. [Docker Instructions](#docker-instructions)
15. [API Overview](#api-overview)
16. [Testing Instructions](#testing-instructions)
17. [Known Limitations](#known-limitations)

---

## Introduction

RepoLens is an AI-powered software repository analysis platform built as a college final-year project. It enables developers, architects, and reviewers to explore a GitHub repository's structure, understand its dependency graph, read source files, and ask natural-language questions about the codebase — all backed by a Retrieval-Augmented Generation (RAG) pipeline running on a local language model.

No external paid AI service is required. Everything runs on your own hardware with [Ollama](https://ollama.com) providing local LLM inference.

---

## Problem Statement

Understanding a large or unfamiliar software repository is time-consuming. Developers must manually trace call graphs, read through hundreds of files, and piece together how components interact. Code review, onboarding, and architecture analysis all share this problem: there is no interactive tool that lets a developer ask "where is this behaviour implemented?" and receive a cited, verifiable answer grounded in the actual source code.

---

## Proposed Solution

RepoLens solves this by combining:

- **Static code analysis** (Tree-sitter AST parsing) to extract symbols and relationships
- **Hybrid retrieval** (BM25 keyword search + sentence-transformer vector search) over indexed code chunks
- **A local LLM** (Ollama running `qwen2.5-coder:1.5b`) to generate natural-language answers
- **Citation validation** that cross-checks every factual claim against the retrieved evidence chunks
- **React Flow visualisation** of the dependency graph

Users provide a public GitHub repository URL. RepoLens clones it, parses it, indexes it, and makes it queryable within minutes.

---

## Features

| Feature | Status |
|---|---|
| Public GitHub repository ingestion via URL | ✅ Implemented |
| SSRF guard and URL validation | ✅ Implemented |
| Secret scanning and redaction | ✅ Implemented |
| Tree-sitter AST parsing (Python, JS, TS, TSX, Java) | ✅ Implemented |
| Symbol extraction (functions, classes, methods, interfaces, modules) | ✅ Implemented |
| Dependency relationship extraction (imports, calls, inherits, references) | ✅ Implemented |
| Code chunking with line-accurate metadata | ✅ Implemented |
| Sentence-transformer embedding generation | ✅ Implemented |
| ChromaDB vector storage and retrieval | ✅ Implemented |
| BM25 keyword search (SQLite FTS5) | ✅ Implemented |
| Hybrid retrieval with Reciprocal Rank Fusion | ✅ Implemented |
| Cross-encoder reranking (ms-marco-MiniLM-L-6-v2) | ✅ Implemented |
| Token budget management for context assembly | ✅ Implemented |
| Graph-guided retrieval (hop-based symbol expansion) | ✅ Implemented |
| Ollama local LLM answer generation | ✅ Implemented |
| Citation construction and validation | ✅ Implemented |
| Citation retry cycle for missing markers | ✅ Implemented |
| Multi-turn conversation with SQLite persistence | ✅ Implemented |
| SSE streaming chat endpoint | ✅ Implemented |
| Architecture graph API (React Flow format) | ✅ Implemented |
| Dependency and change-impact graph analysis | ✅ Implemented |
| Commit-pinned source file verification (git blob SHA) | ✅ Implemented |
| React frontend with AI assistant, graph explorer, code viewer | ✅ Implemented |
| Docker backend deployment | ✅ Implemented |
| Comprehensive test suites (275 tests) | ✅ Implemented |

---

## Architecture

```
User → Frontend (React/Vite) → FastAPI Backend
                                    ├── Repository Ingestion
                                    │     ├── URL validation (SSRF guard)
                                    │     ├── GitPython clone
                                    │     ├── Tree-sitter AST parsing
                                    │     ├── Symbol + relationship extraction
                                    │     ├── Code chunking
                                    │     └── Embedding + ChromaDB indexing
                                    ├── RAG Pipeline
                                    │     ├── Hybrid search (BM25 + vector)
                                    │     ├── Cross-encoder reranking
                                    │     ├── Graph symbol expansion
                                    │     ├── Token-budgeted context assembly
                                    │     ├── Ollama LLM generation
                                    │     └── Citation validation + retry
                                    └── Graph API
                                          ├── NetworkX dependency graph
                                          ├── React Flow layout
                                          └── Impact analysis
```

Data flow for a user question:

1. Frontend sends `POST /api/chat` with `repo_id` and `query`
2. Backend runs hybrid search over indexed chunks (BM25 + ChromaDB vectors)
3. Cross-encoder reranker scores and filters results
4. Graph hop expands context with related symbols
5. Token budget selects chunks to fit the context window
6. Ollama generates an answer with inline `[C1]` citation markers
7. Citation validator checks every claim against retrieved evidence
8. If no valid citation is found, a single retry is issued
9. Frontend renders answer with clickable citation chips that open the code viewer

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript 5, Vite 8, Tailwind CSS v4, React Flow (`@xyflow/react`) |
| Backend | Python 3.11, FastAPI, Pydantic v2, Uvicorn |
| Code Analysis | Tree-sitter 0.27, GitPython 3.2 |
| RAG / Search | Sentence Transformers 6.3, ChromaDB 1.5, SQLite FTS5 (BM25), LangChain |
| Reranking | CrossEncoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) |
| LLM | Ollama (`qwen2.5-coder:1.5b`) |
| Graph | NetworkX 3.6 |
| Storage | ChromaDB (vectors), SQLite (conversations), JSONL (chunks/symbols/relationships) |
| Deployment | Docker, Docker Compose |
| Testing | pytest 9.2, tsx (`--test`) |

---

## Folder Structure

```
RepoLens/
├── backend/                    FastAPI backend application
│   ├── app/
│   │   ├── api/                HTTP route handlers
│   │   │   ├── chat.py         POST /api/chat, POST /api/chat/stream, GET /api/llm/status
│   │   │   ├── graph.py        GET /api/repos/{id}/graph, /dependencies, /impact
│   │   │   └── repos.py        GET /api/repos, POST /api/repos/ingest, /files, /file
│   │   ├── graph/              NetworkX graph construction and analysis
│   │   ├── retrieval/          Keyword search, vector search, hybrid search, reranker
│   │   ├── services/           RAG pipeline, LLM client, citations, prompts, context builder
│   │   ├── config.py           Pydantic settings (env/dotenv)
│   │   ├── errors.py           Typed HTTP error classes
│   │   └── main.py             FastAPI app, CORS, middleware
│   ├── data/                   Bundled mock dataset (repo_123, repo_456)
│   ├── chroma_db/              Persisted ChromaDB vector index
│   ├── tests/                  115 backend unit and API tests
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/                   React/Vite frontend
│   ├── src/
│   │   ├── components/         All UI components (assistant, architecture, overview…)
│   │   ├── services/api.ts     Typed API client with SSRF validation
│   │   ├── types/repolens.ts   Shared TypeScript types
│   │   └── App.tsx             Root app with routing and state management
│   ├── package.json
│   └── vite.config.ts
├── analysis/                   AST parser, symbol extractor, relationship extractor
├── chunking/                   Code chunker (AST-aware chunk records)
├── ingestion/                  GitHub clone, file filter, content extractor, secret scanner
├── storage/                    JSONL exporter (atomic file replacement)
├── tests/                      160 root-level integration tests
├── integration_output_combined/ Live indexed dataset (Dhanyajith-coder/Repolens-RAG)
├── backend/data/               Mock dataset for testing
├── docker-compose.yml
├── requirements.txt            Root-level Python dependencies (analysis/ingestion modules)
└── README.md
```

---

## Installation

### Prerequisites

- **Python 3.11** (the project uses 3.11.9)
- **Node.js 20+** and **npm 10+**
- **Git**
- **Ollama** (for local LLM inference)
- **Docker** (optional, for containerised deployment)

### Clone

```powershell
git clone https://github.com/Dhanyajith-coder/Repolens-RAG.git
cd Repolens-RAG
```

### Python virtual environment

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows
# source .venv/bin/activate        # macOS / Linux
pip install -r requirements.txt
pip install -r backend/requirements.txt
```

> The root `requirements.txt` covers analysis, ingestion, chunking, and storage modules.  
> The `backend/requirements.txt` covers FastAPI, LangChain, ChromaDB, and all runtime dependencies.

### Download embedding and reranking models

The backend uses local HuggingFace models. Download them once before starting:

```powershell
.venv\Scripts\python.exe -c "
from sentence_transformers import SentenceTransformer, CrossEncoder
SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')
print('Models downloaded.')
"
```

### Frontend

```powershell
cd frontend
npm install
```

---

## Environment Setup

Copy `.env.example` and adjust values as needed:

```powershell
cp backend/.env.example backend/.env
```

Key settings in `backend/.env`:

```env
# Ollama configuration
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5-coder:1.5b

# RAG settings (optional overrides)
DEFAULT_TOP_K=5
DEFAULT_TOKEN_BUDGET=2500
ENABLE_RERANKER=true
```

> **Note:** The default `OLLAMA_BASE_URL` in `config.py` is port `11436`. If your Ollama runs on the standard port `11434`, either set it in `.env` or confirm your Ollama port with `ollama serve`.

---

## Ollama Setup

1. Install Ollama from [https://ollama.com/download](https://ollama.com/download)
2. Start the Ollama service (it runs in the background after installation)
3. Pull the model:

```powershell
ollama pull qwen2.5-coder:1.5b
```

4. Verify:

```powershell
ollama list
# Should show: qwen2.5-coder:1.5b
```

> The model is approximately 1 GB. A machine with 8 GB RAM is sufficient.

---

## Backend Startup

Run from the **repository root** (so that `ingestion/`, `analysis/`, `chunking/`, `storage/` are on the Python path):

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The API will be available at `http://127.0.0.1:8000`.

Verify startup:

```powershell
# Health check
Invoke-WebRequest http://127.0.0.1:8000/health | Select-Object -ExpandProperty Content

# List indexed repositories
Invoke-WebRequest http://127.0.0.1:8000/api/repos | Select-Object -ExpandProperty Content
```

---

## Frontend Startup

```powershell
cd frontend
npm run dev
```

The frontend runs at `http://localhost:3000`. It connects to `http://localhost:8000` by default.

To use a different backend URL, set `VITE_API_BASE_URL`:

```powershell
$env:VITE_API_BASE_URL = "http://your-backend:8000"
npm run dev
```

---

## Dataset Setup

The repository includes a live indexed dataset in `integration_output_combined/` for the `Dhanyajith-coder/Repolens-RAG` repository. The backend loads this automatically on startup (`config.py` checks for it first).

To ingest a new repository at runtime, use the UI's "Analyse Repository" flow or call the API directly:

```powershell
Invoke-WebRequest -Uri http://127.0.0.1:8000/api/repos/ingest `
  -Method POST `
  -ContentType "application/json" `
  -Body '{"repo_url": "https://github.com/pallets/flask"}'
```

> Ingestion clones the repository, parses Python source files, generates embeddings, and stores everything in `backend/indexed_repositories/`. It requires an internet connection and takes 1–5 minutes depending on repository size.
>
> Currently only Python-containing repositories are supported for ingestion. The AST parser also supports JavaScript, TypeScript, TSX, and Java, but the ingestion pipeline requires at least one `.py` or `.pyi` file.

---

## Docker Instructions

Build and start the backend container from the **repository root**:

```powershell
docker compose up --build
```

This builds the image using `backend/Dockerfile` with the repository root as build context, mapping port 8000 and mounting `./backend/chroma_db` for persistent vector storage.

> **Ollama connectivity:** The container connects to Ollama on the host via `http://host.docker.internal:11434`. Ensure Ollama is running on the host before starting the container. On Linux, the `extra_hosts: host.docker.internal:host-gateway` entry in `docker-compose.yml` enables this.

> **HuggingFace models in Docker:** The embedding and reranking models must be pre-downloaded to the HuggingFace cache directory and that directory must be mounted into the container, or the models must be downloaded during the first container run (which requires internet access). The current Dockerfile does not pre-download the models; they will be fetched on first use if the cache is not mounted.

To run only the frontend manually while using the Docker backend:

```powershell
cd frontend
$env:VITE_API_BASE_URL = "http://localhost:8000"
npm run dev
```

---

## API Overview

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Root — welcome message and version |
| `GET` | `/health` | Health check with Ollama status |
| `GET` | `/api/repos` | List all indexed repositories |
| `POST` | `/api/repos/ingest` | Ingest a public GitHub repository |
| `GET` | `/api/repos/{id}/files` | List files, chunk counts, and symbols |
| `GET` | `/api/repos/{id}/file?path=...` | Return verified source with chunks |
| `GET` | `/api/repos/{id}/graph` | Architecture graph (React Flow format) |
| `GET` | `/api/repos/{id}/symbols/{sym}/dependencies` | Dependency subgraph |
| `GET` | `/api/repos/{id}/symbols/{sym}/impact` | Change-impact analysis |
| `GET` | `/api/llm/status` | Ollama reachability and model status |
| `POST` | `/api/chat` | Synchronous RAG Q&A with citations |
| `POST` | `/api/chat/stream` | SSE streaming RAG Q&A |

Full interactive documentation is available at `http://127.0.0.1:8000/docs` (Swagger UI) when the backend is running.

---

## Testing Instructions

### Root-level integration tests (160 tests)

Covers analysis, ingestion, chunking, storage, and the end-to-end export→RAG pipeline:

```powershell
# From repository root
.venv\Scripts\python.exe -m pytest tests/ -v
```

### Backend unit and API tests (115 tests)

Covers all API routes, RAG pipeline, citations, retrieval, graph analysis, and streaming:

```powershell
# From the backend directory (so 'app' is importable)
cd backend
..\.venv\Scripts\python.exe -m pytest tests/ -v
```

### Frontend API tests (13 tests)

```powershell
cd frontend
npm run test:api
```

### TypeScript type check

```powershell
cd frontend
npm run lint     # runs tsc --noEmit
```

### Production build

```powershell
cd frontend
npm run build
```

---

## Known Limitations

1. **Python-only ingestion:** The ingestion pipeline requires at least one `.py` file. JavaScript/TypeScript/Java repositories are parsed during analysis but cannot be ingested through the live endpoint.

2. **Local model quality:** `qwen2.5-coder:1.5b` is a compact model. It reliably follows citation instructions for simple queries but may fail to include citation markers for complex, multi-part questions. The retry cycle catches this, but very complex queries may still produce `INSUFFICIENT_EVIDENCE_ANSWER`.

3. **HuggingFace models must be pre-downloaded:** The embedding model (`all-MiniLM-L6-v2`) and reranking model (`ms-marco-MiniLM-L-6-v2`) use `local_files_only=True`. They must be in the HuggingFace cache before the backend starts. If not present, vector search silently falls back to keyword-only retrieval.

4. **Source line accuracy:** 274 of 762 chunks in the live `Dhanyajith-coder/Repolens-RAG` index show content that does not exactly match the declared source line range after indentation normalisation. This is a known characteristic of the AST chunker's byte-span to line-number mapping. The source viewer correctly flags these as `source_lines_match: false` and shows them without line highlights.

5. **ZIP upload not implemented on the backend:** The UI includes a file-drop flow for ZIP archives, but there is no backend endpoint to receive or process a ZIP file. Only GitHub URL ingestion via `POST /api/repos/ingest` is implemented.

6. **No private repository support:** The ingestion pipeline only supports public GitHub repositories. Private repository access tokens are not implemented.

7. **No frontend SSE streaming:** The AI assistant uses the synchronous `POST /api/chat` endpoint. The backend supports `POST /api/chat/stream` for SSE streaming but the frontend does not use it.

8. **Docker model caching:** The Docker image does not pre-download the HuggingFace models. The first backend request that triggers embedding or reranking will attempt to download them (requires internet access inside the container), or will fail silently if the host cache is not mounted as a volume.

9. **Overview page uses demo data:** The `OverviewView` component renders hardcoded spatial node data for the decorative module map. Live repository statistics (file count, symbol count, etc.) are shown correctly from the backend, but the visual node positions are fixed demo content.

10. **History view uses demo data:** The `HistoryView` component shows static demo history. There is no backend endpoint for listing or persisting session history. Per-conversation message history is stored in `conversations.db` but is not exposed through a list API.
