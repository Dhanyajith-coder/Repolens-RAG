# RepoLens Backend

RepoLens is an AI-powered repository analysis system that helps developers understand codebases through repository-based question answering, semantic search, dependency analysis, and architecture visualization.

This folder contains the FastAPI backend developed by Team 2.

## 1. Technology Stack

- Python 3.14
- FastAPI
- Uvicorn
- LangChain
- Ollama
- Qwen2.5-Coder 1.5B
- ChromaDB
- SQLite FTS5
- HuggingFace Embeddings
- NetworkX
- Pytest

## 2. Prerequisites

Install the following before starting:

- Python 3.14
- Git
- Ollama
- Docker Desktop (optional, for containerized execution)

Configured Ollama model:

`qwen2.5-coder:1.5b`

Ollama base URL for local execution:

`http://localhost:11434`

## 3. Project Structure

```text
backend/
|-- app/
|   |-- api/
|   |   |-- chat.py
|   |   |-- graph.py
|   |   |-- repos.py
|   |-- graph/
|   |   |-- graph_builder.py
|   |   |-- graph_retrieval.py
|   |-- retrieval/
|   |   |-- data_loader.py
|   |   |-- keyword_search.py
|   |   |-- vector_search.py
|   |   |-- hybrid_search.py
|   |   |-- reranker.py
|   |-- services/
|   |   |-- citations.py
|   |   |-- context_builder.py
|   |   |-- llm_client.py
|   |   |-- prompts.py
|   |   |-- rag_pipeline.py
|   |   |-- token_budget.py
|   |-- config.py
|   |-- errors.py
|   |-- logging_config.py
|   |-- main.py
|-- data/
|   |-- chunks.jsonl
|   |-- symbols.jsonl
|   |-- relationships.jsonl
|-- tests/
|-- .env.example
|-- requirements.txt
|-- Dockerfile
|-- README.md
```

## 4. Environment Setup

Open PowerShell inside the backend directory.

Create a virtual environment:

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 5. Environment Configuration

Create a local `.env` file using `.env.example` as a reference.

Example configuration:

```env
REPOLENS_ENV=development
LOG_LEVEL=INFO

# Optional: directory containing all three Team 1 JSONL export files.
# Omit this setting to keep using backend/data.
DATA_DIR=path/to/exported-data

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5-coder:1.5b
OLLAMA_TEMPERATURE=0.1
OLLAMA_TIMEOUT_SECONDS=60

ENABLE_RERANKER=true
DEFAULT_TOP_K=5
DEFAULT_TOKEN_BUDGET=2500
CACHE_TTL_SECONDS=300
```

Do not commit the `.env` file to GitHub because it contains local configuration.

`DATA_DIR` selects one active dataset directory for this backend instance. The
directory must contain `chunks.jsonl`, `symbols.jsonl`, and
`relationships.jsonl`; all three are read from that same directory. Chat,
keyword retrieval, vector indexing, and graph retrieval use this configured
dataset, while `repo_id` filters records within it.

## 6. Ollama Setup

Install and start Ollama.

Download the configured model:

```powershell
ollama pull qwen2.5-coder:1.5b
```

Check the installed models:

```powershell
ollama list
```

Make sure Ollama is running before starting the backend.

## 7. Run the Backend Locally

Open PowerShell inside the `backend` directory.

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Start the FastAPI server:

```powershell
uvicorn app.main:app --reload
```

Backend URL:

`http://127.0.0.1:8000`

## 8. API Documentation

After starting the backend, open these URLs in your browser:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- Health check: `http://127.0.0.1:8000/health`

## 9. Main API Features

The backend provides:

- Repository listing and information
- Code file and symbol browsing
- Hybrid keyword and vector retrieval
- Graph-assisted code retrieval
- AI-powered repository question answering
- Source citations with file and line references
- Streaming chat responses using Server-Sent Events (SSE)
- Dependency analysis
- Impact analysis
- Ollama connection and model status

Important API routes include:

- `GET /`
- `GET /health`
- `GET /api/repos`
- `POST /api/chat`
- `POST /api/chat/stream`
- `GET /api/llm/status`
- Repository graph and symbol dependency endpoints

### Chat conversations

`conversation_id` is optional on both chat routes. When omitted, the API creates
an ID and returns it in the response (or the SSE `metadata` and `done` events).
Pass that ID on later requests to continue the same conversation. History is
persisted in `backend/conversations.db` and scoped by both repository and
conversation ID; the latest 20 messages are retained. Follow-up queries are
condensed with the stored history before retrieval. The original question
remains in the response. A caller-supplied `history` can seed a new conversation.

Normal chat:

```powershell
$body = @{
  repo_id = "repo_123"
  query = "Where is authentication implemented?"
} | ConvertTo-Json
$first = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/chat" `
  -ContentType "application/json" -Body $body

$followUp = @{
  repo_id = "repo_123"
  conversation_id = $first.conversation_id
  query = "Where is it called?"
} | ConvertTo-Json
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/chat" `
  -ContentType "application/json" -Body $followUp
```

Streaming chat uses the same request fields and returns Server-Sent Events:

```powershell
$streamBody = @{
  repo_id = "repo_123"
  query = "Where is authentication implemented?"
} | ConvertTo-Json -Compress
curl.exe -N -X POST "http://127.0.0.1:8000/api/chat/stream" `
  -H "Content-Type: application/json" -d $streamBody
```

The stream emits `metadata`, `token`, and `done` events on success, or an `error`
event on failure. Incomplete answers are not added to conversation history.

## 10. Main Backend Components

- `data_loader.py` – Loads repository data from JSONL files.
- `keyword_search.py` – Performs SQLite FTS5 keyword search.
- `vector_search.py` – Performs ChromaDB vector search.
- `hybrid_search.py` – Combines keyword and vector search results.
- `reranker.py` – Reranks retrieved code chunks.
- `graph_builder.py` – Builds the dependency graph.
- `graph_retrieval.py` – Retrieves graph-related context.
- `context_builder.py` – Assembles relevant context for the language model.
- `token_budget.py` – Controls the context token budget.
- `prompts.py` – Builds prompts for the language model.
- `llm_client.py` – Communicates with Ollama.
- `rag_pipeline.py` – Coordinates the retrieval-augmented generation workflow.
- `citations.py` – Generates and validates source citations.

## 11. Run Backend Tests

Run the following command from the `backend` directory:

```powershell
python -m pytest -q
```

Test totals vary by revision; run the command above for the current result.

## 12. Docker Setup

Docker configuration is available through the root-level `docker-compose.yml` file and the backend `Dockerfile`.

Run these commands from the project root directory.

Build the backend image:

```powershell
docker compose build
```

Start the backend container:

```powershell
docker compose up -d
```

Check container status:

```powershell
docker compose ps
```

View backend logs:

```powershell
docker compose logs --tail=30 backend
```

Stop the container:

```powershell
docker compose down
```

The Docker configuration connects to Ollama running on the host machine.

## 13. Development Status

The Team 2 backend currently includes:

- Data loading using JSONL files
- SQLite FTS5 keyword search
- ChromaDB vector search
- Hybrid retrieval and reranking
- NetworkX graph construction and retrieval
- Context assembly and token budgeting
- Prompt construction
- Ollama language model integration
- RAG question-answering pipeline
- Citation generation and validation
- FastAPI chat and SSE streaming endpoints
- Repository graph and dependency APIs
- Backend tests
- Docker configuration

Mock repository data is currently used for development and testing. Integration with Team 1's actual indexed repository data and the frontend remains part of the team integration work.

## 14. Team Responsibilities

### Team 2 – Backend

- Retrieval and RAG pipeline
- Ollama AI integration
- Citation generation and validation
- Chat and streaming APIs
- Graph APIs
- Backend testing
- Docker configuration
- API integration support

### Team 1 – Repository Indexing

- GitHub repository ingestion
- Syntax-aware code parsing
- Code chunking
- Symbol and relationship extraction
- SQLite and ChromaDB indexing

### Frontend Team

- React user interface
- Repository dashboard
- Chat interface
- Architecture graph visualization
- ZIP upload interface
- Export and report interface
- Frontend and backend integration