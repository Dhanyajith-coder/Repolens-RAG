/**
 * Demo source file contents for the Code Viewer drawer (Steps 11, 52, 61, 62).
 * Includes secret scanning & automatic [REDACTED] masking demonstration.
 */

const SECRET_PATTERNS: RegExp[] = [
  /(['"`])(sk_[a-zA-Z0-9_-]{8,}|ghp_[a-zA-Z0-9]{8,}|gho_[a-zA-Z0-9]{8,}|AIza[0-9A-Za-z_-]{10,}|xoxb-[0-9A-Za-z-]+)\1/g,
  /\b(JWT_SECRET|API_KEY|GITHUB_TOKEN|ACCESS_TOKEN|PRIVATE_KEY|SECRET_KEY)\s*=\s*(['"`])[^'"`\n]+\2/g,
  /Bearer\s+[A-Za-z0-9\-._~+/]+=*/g,
];

export function redactSecrets(source: string): { sanitized: string; redactedCount: number } {
  let redactedCount = 0;
  let sanitized = source;

  sanitized = sanitized.replace(SECRET_PATTERNS[0], (_match, quote) => {
    redactedCount += 1;
    return `${quote}[REDACTED]${quote}`;
  });

  sanitized = sanitized.replace(SECRET_PATTERNS[1], (_match, keyName, quote) => {
    redactedCount += 1;
    return `${keyName} = ${quote}[REDACTED]${quote}`;
  });

  sanitized = sanitized.replace(SECRET_PATTERNS[2], () => {
    redactedCount += 1;
    return 'Bearer [REDACTED]';
  });

  return { sanitized, redactedCount };
}

export const DEMO_SOURCE_FILES: Record<string, { language: string; content: string }> = {
  'src/graph/dep_builder.py': {
    language: 'python',
    content: `"""NetworkX dependency graph builder and cycle auditor."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import networkx as nx

from src.api.schemas import GraphEdgeDTO, GraphNodeDTO
# Circular import flagged with src/retrieval/hybrid_rag.py
from src.retrieval.hybrid_rag import RankFusionWeight


@dataclass(frozen=True)
class CyclePath:
    nodes: list[str]
    severity: str = "critical"


class DependencyGraph:
    """Directed dependency graph constructed from Tree-sitter AST symbols."""

    def __init__(self, commit_sha: str) -> None:
        self.commit_sha = commit_sha
        self.graph: nx.DiGraph = nx.DiGraph()

    def add_symbol_node(self, node: GraphNodeDTO) -> None:
        self.graph.add_node(
            node.id,
            label=node.label,
            kind=node.kind,
            symbol_count=node.symbol_count,
            path=node.path,
        )

    def add_edge(self, edge: GraphEdgeDTO) -> None:
        self.graph.add_edge(
            edge.source,
            edge.target,
            edge_type=edge.type,
            confidence=edge.confidence,
        )

    def expand_neighbors(self, seed_nodes: list[str], depth: int = 2) -> list[str]:
        """Expand k-hop upstream/downstream neighborhood for Graph-Assisted RAG."""
        if not seed_nodes:
            return []
        discovered: set[str] = set()
        for seed in seed_nodes:
            if seed in self.graph:
                lengths = nx.single_source_shortest_path_length(
                    self.graph.to_undirected(), seed, cutoff=depth
                )
                discovered.update(lengths.keys())
        return sorted(discovered)

    def detect_circular_imports(self) -> list[CyclePath]:
        """Identify strongly connected import components via Tarjan SCC."""
        cycles: list[CyclePath] = []
        for scc in nx.strongly_connected_components(self.graph):
            if len(scc) > 1:
                cycles.append(CyclePath(nodes=sorted(scc)))
        return cycles`,
  },
  'src/retrieval/hybrid_rag.py': {
    language: 'python',
    content: `"""Hybrid BM25 + ChromaDB retrieval fused with NetworkX graph expansion."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from rank_bm25 import BM25Okapi
import chromadb

from src.graph.dep_builder import DependencyGraph


@dataclass
class RankFusionWeight:
    alpha: float = 0.6
    hop_depth: int = 2


@dataclass
class RagResult:
    answer: str
    citations: list[dict[str, Any]]
    referenced_symbols: list[str]


class HybridRetriever:
    """Combines sparse BM25 lexical matching and dense ChromaDB vector search."""

    def __init__(self, repo_id: str, commit_sha: str) -> None:
        self.repo_id = repo_id
        self.commit_sha = commit_sha
        self.chroma = chromadb.PersistentClient(path=".repolens/chroma")
        self.bm25_index: BM25Okapi | None = None

    def reciprocal_rank_fusion(
        self,
        bm25_hits: list[dict[str, Any]],
        vector_hits: list[dict[str, Any]],
        alpha: float = 0.6,
    ) -> list[str]:
        scores: dict[str, float] = {}
        for rank, hit in enumerate(bm25_hits, start=1):
            chunk_id = hit["chunk_id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + (1.0 - alpha) / (60.0 + rank)
        for rank, hit in enumerate(vector_hits, start=1):
            chunk_id = hit["chunk_id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + alpha / (60.0 + rank)
        return [cid for cid, _ in sorted(scores.items(), key=lambda x: x[1], reverse=True)]


async def query_graph_rag(
    question: str,
    repo_id: str,
    graph: DependencyGraph,
    alpha: float = 0.6,
    hop_depth: int = 2,
) -> RagResult:
    """Execute hybrid retrieval, expand graph neighborhood, and verify citations."""
    retriever = HybridRetriever(repo_id=repo_id, commit_sha=graph.commit_sha)
    seed_chunks = retriever.reciprocal_rank_fusion([], [], alpha=alpha)
    expanded_nodes = graph.expand_neighbors(seed_chunks[:5], depth=hop_depth)
    return RagResult(
        answer="Synthesized strictly from grounded AST chunks.",
        citations=[{"chunk_id": c, "status": "valid"} for c in expanded_nodes],
        referenced_symbols=expanded_nodes,
    )`,
  },
  'src/auth/login.py': {
    language: 'python',
    content: `"""JWT verification and workspace scope enforcement."""
from __future__ import annotations

from dataclasses import dataclass
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

security = HTTPBearer()

# Secret scanning verifies credentials below are masked in Code Viewer
JWT_SECRET = "sk_live_repolens_demo_99482_secret"
FALLBACK_GITHUB_TOKEN = "ghp_demoSecretToken9823410"


@dataclass
class AuthContext:
    user_id: str
    scopes: list[str]


def verify_jwt(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> AuthContext:
    """Validate HS256 bearer JWT token and enforce read permissions."""
    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid bearer token") from exc

    if not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Missing token subject")

    return AuthContext(
        user_id=str(payload["sub"]),
        scopes=list(payload.get("scopes", ["repo:read"])),
    )`,
  },
  'src/api/routes.py': {
    language: 'python',
    content: `"""FastAPI route handlers for RepoLens 73-step analysis pipeline."""
from fastapi import APIRouter, Depends, HTTPException

from src.api.schemas import AnalyzeRepoRequest, AssistantQueryRequest, JobStatusResponse
from src.auth.login import AuthContext, verify_jwt
from src.ingestion.git_loader import validate_github_url

router = APIRouter(prefix="/api/v1")


@router.post("/repositories/analyze", response_model=JobStatusResponse)
async def analyze_repository(
    payload: AnalyzeRepoRequest,
    auth: AuthContext = Depends(verify_jwt),
) -> JobStatusResponse:
    """Validate GitHub HTTPS URL, enqueue sandbox clone, and return job_id."""
    if not validate_github_url(payload.github_url):
        raise HTTPException(status_code=400, detail="SSRF / Invalid Protocol Blocked")

    return JobStatusResponse(
        job_id="job_84f91c2a",
        status="indexing",
        current_stage="Tree-sitter AST Parsing",
        commit_sha="a84f91c9e2b4d8173e81a4c2f90e5b12d3c47a10",
    )


@router.get("/repositories/{repo_id}/graph")
async def get_dependency_graph(repo_id: str, auth: AuthContext = Depends(verify_jwt)):
    """Return NetworkX GraphNode and GraphEdge payloads with confidence labels."""
    return {"repo_id": repo_id, "nodes": [], "edges": [], "approximate_calls": True}


@router.post("/assistant/query")
async def ask_assistant(
    payload: AssistantQueryRequest,
    auth: AuthContext = Depends(verify_jwt),
):
    """Stream grounded Graph-Assisted RAG answer with structured chunk citations."""
    return {"repo_id": payload.repo_id, "citations": [], "is_streaming": True}`,
  },
  'src/ingestion/ast_parser.py': {
    language: 'python',
    content: `"""Tree-sitter incremental AST symbol and chunk extractor."""
from __future__ import annotations

from pathlib import Path
from tree_sitter import Parser

from src.api.schemas import ASTSymbolDTO


class TreeSitterEngine:
    """Parses source files safely without executing repository code."""

    SUPPORTED_EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".go", ".rs"}

    def __init__(self, chunk_token_limit: int = 512) -> None:
        self.chunk_token_limit = chunk_token_limit
        self.parser = Parser()

    def extract_symbols(self, file_path: Path, commit_sha: str) -> list[ASTSymbolDTO]:
        """Extract qualified symbol names and exact line_start..line_end spans."""
        source_bytes = file_path.read_bytes()
        tree = self.parser.parse(source_bytes)
        _ = tree.root_node
        return [
            ASTSymbolDTO(
                symbol_id=f"{commit_sha[:7]}:{file_path.as_posix()}:1",
                qualified_name=file_path.stem,
                kind="module",
                file_path=file_path.as_posix(),
                line_start=1,
                line_end=max(1, len(source_bytes.splitlines())),
                commit_sha=commit_sha,
            )
        ]`,
  },
  'src/db/session.py': {
    language: 'python',
    content: `"""SQLite WAL connection factory for commit-scoped metadata."""
from pathlib import Path
import sqlite3

DB_AUTH_HEADER = "Bearer demo-sqlite-internal-token-771"


def init_sqlite_pool(db_path: Path) -> sqlite3.Connection:
    """Open SQLite database in Write-Ahead Logging mode."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def get_db_session(db_path: Path) -> sqlite3.Connection:
    return init_sqlite_pool(db_path)`,
  },
};

export function getDemoSourceFile(filePath: string): {
  filePath: string;
  language: string;
  lines: string[];
  redactedCount: number;
} {
  const normalized = filePath.replace(/^\/+/, '');
  const match =
    DEMO_SOURCE_FILES[normalized] ||
    Object.entries(DEMO_SOURCE_FILES).find(([k]) => normalized.endsWith(k))?.[1] || {
      language: 'python',
      content: `# Snapshot file: ${filePath}\n# Secret scanning active ([REDACTED] applied automatically)\n\ndef inspect_symbol() -> dict[str, str]:\n    return {"file": "${filePath}", "status": "indexed"}\n`,
    };

  const { sanitized, redactedCount } = redactSecrets(match.content);
  return {
    filePath: normalized,
    language: match.language,
    lines: sanitized.split('\n'),
    redactedCount,
  };
}
