import {
  PipelineStage,
  PipelineErrorState,
  CitationValidation,
  RepositoryInfo,
  StructuredCitation,
} from '../types/repolens';

/**
 * Reusable API service layer prepared for the Python / FastAPI backend.
 * Base URL defaults strictly to VITE_API_BASE_URL || "http://localhost:8000".
 */

export interface BackendHealthResponse {
  connected: boolean;
  status: 'online' | 'offline';
  message: string;
  environment?: string;
  ollama?: {
    reachable: boolean;
    model: string;
    model_ready: boolean;
  };
}

export interface BackendRepository {
  repo_id: string;
  url?: string;
  commit_sha: string;
  chunk_count: number;
  symbol_count: number;
  relationship_count: number;
  file_count: number;
  files: string[];
}

export interface AnalyzeRepoResponse {
  job_id: string;
  repository: RepositoryInfo;
  stages: PipelineStage[];
}

export interface RepositoryIngestionResponse {
  job_id: string;
  repository: BackendRepository;
  message: string;
}

export class BackendRequestError extends Error {
  constructor(
    message: string,
    readonly status: number
  ) {
    super(message);
    this.name = 'BackendRequestError';
  }
}

export interface BackendRepositoryFile {
  file_path: string;
  chunk_count: number;
  symbols: {
    symbol_id: string;
    symbol_name: string;
    symbol_type: string;
    start_line: number;
    end_line: number;
  }[];
}

export interface BackendFileContent {
  repo_id: string;
  file_path: string;
  source_available: boolean;
  total_lines: number | null;
  content: string;
  chunks: {
    chunk_id: string;
    start_line: number;
    end_line: number;
    content: string;
    source_lines_match?: boolean;
  }[];
}

export interface BackendGraphResponse {
  repo_id: string;
  nodes: {
    id: string;
    type?: string;
    position: { x: number; y: number };
    data: {
      label?: string;
      symbol_name?: string;
      symbol_type?: string;
      file_path?: string;
      start_line?: number;
      end_line?: number;
      qualified_name?: string;
      in_degree?: number;
      out_degree?: number;
    };
  }[];
  edges: {
    id: string;
    source: string;
    target: string;
    label?: string;
    data?: {
      relationship_type?: string;
      confidence?: string;
    };
  }[];
}

export interface RagQueryRequest {
  repo_id: string;
  query: string;
  conversation_id?: string;
  history?: { role: string; content: string }[];
  top_k?: number;
  token_budget?: number;
  use_graph?: boolean;
  graph_hop_depth?: 1 | 2 | 3;
}

export interface BackendChatCitation {
  citation_id?: string;
  chunk_id?: string;
  file_path: string;
  symbol_name?: string;
  start_line?: number | null;
  end_line?: number | null;
  excerpt?: string;
}

export interface RagQueryResponse {
  answer: string;
  citations: StructuredCitation[];
  validation?: CitationValidation;
  conversation_id?: string;
}

const DEFAULT_API_BASE =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL ||
  'http://localhost:8000';

export function buildApiUrl(baseUrl: string, endpointPath: string): string {
  const cleanBase = baseUrl.trim().replace(/\/+$/, '').replace(/\/api\/v1$/i, '');
  const cleanPath = endpointPath.startsWith('/') ? endpointPath : `/${endpointPath}`;
  return `${cleanBase}${cleanPath}`;
}

export function normalizeChatResponse(payload: {
  answer: string;
  citations?: BackendChatCitation[];
  validation?: CitationValidation;
  conversation_id?: string;
}): RagQueryResponse {
  const referencedIds = new Set(payload.validation?.referenced || []);
  const hasValidationResult =
    typeof payload.validation?.valid === 'boolean' &&
    Array.isArray(payload.validation.referenced);

  return {
    answer: payload.answer,
    conversation_id: payload.conversation_id,
    validation: payload.validation,
    citations: (payload.citations || []).map((citation) => {
      const citationId = citation.citation_id || '';
      const startLine = citation.start_line;
      const endLine = citation.end_line;
      const lineRange =
        typeof startLine === 'number' &&
        Number.isInteger(startLine) &&
        startLine > 0 &&
        typeof endLine === 'number' &&
        Number.isInteger(endLine) &&
        endLine >= startLine
          ? [startLine, endLine] as [number, number]
          : null;

      const status = !hasValidationResult
        ? 'unverified'
        : !referencedIds.has(citationId)
          ? 'unreferenced'
          : payload.validation?.valid
            ? 'valid'
            : 'invalid';

      return {
        chunk_id: citation.chunk_id || citationId,
        file_path: citation.file_path,
        line_range: lineRange,
        status,
        symbol: citation.symbol_name || undefined,
      };
    }),
  };
}

const BLOCKED_HOST_PATTERNS = [
  /^localhost$/i,
  /^127\./,
  /^0\.0\.0\.0$/,
  /^10\./,
  /^192\.168\./,
  /^169\.254\./,
  /^172\.(1[6-9]|2\d|3[01])\./,
  /^\[?::1\]?$/,
  /\.local$/i,
  /\.internal$/i,
];

/**
 * Step 3 / Step 11 Security Guard: Validate GitHub HTTPS URL & block SSRF / non-HTTPS protocols.
 */
export function validateRepoUrlSecurity(rawInput: string): {
  ok: boolean;
  normalizedUrl?: string;
  error?: PipelineErrorState;
} {
  const trimmed = rawInput.trim();
  if (!trimmed) {
    return {
      ok: false,
      error: {
        code: 'ssrf_blocked',
        title: 'SSRF / Invalid Protocol Blocked',
        message: 'Enter a valid public https://github.com/owner/repository URL or owner/repo slug.',
        details: 'Empty or malformed repository locator rejected prior to GitPython checkout.',
      },
    };
  }

  // Allow owner/repo shorthand; match GitHub's owner/repository character limits.
  if (/^[a-zA-Z0-9](?:[a-zA-Z0-9]|-(?=[a-zA-Z0-9])){0,38}\/[a-zA-Z0-9._-]{1,100}$/.test(trimmed)) {
    return {
      ok: true,
      normalizedUrl: `https://github.com/${trimmed.replace(/\.git$/, '')}`,
    };
  }

  try {
    const parsed = new URL(trimmed);

    if (parsed.protocol !== 'https:') {
      return {
        ok: false,
        error: {
          code: 'ssrf_blocked',
          title: 'SSRF / Invalid Protocol Blocked',
          message: `Protocol "${parsed.protocol}" is blocked. Only HTTPS GitHub URLs are allowed.`,
          details: 'Non-HTTPS schemes (http://, file://, ssh://, ftp://) are rejected by Step 3 URL guard.',
        },
      };
    }

    if (BLOCKED_HOST_PATTERNS.some((pat) => pat.test(parsed.hostname))) {
      return {
        ok: false,
        error: {
          code: 'ssrf_blocked',
          title: 'SSRF / Invalid Protocol Blocked',
          message: `Host "${parsed.hostname}" is a restricted loopback or private network address.`,
          details: 'Server-Side Request Forgery protection blocked internal network resolution.',
        },
      };
    }

    if (parsed.hostname !== 'github.com' && parsed.hostname !== 'www.github.com') {
      return {
        ok: false,
        error: {
          code: 'ssrf_blocked',
          title: 'SSRF / Invalid Protocol Blocked',
          message: `Host "${parsed.hostname}" is outside the allowed github.com allowlist.`,
          details: 'Only verified github.com repository URLs can be cloned into the isolated sandbox.',
        },
      };
    }

    const authority = trimmed.match(/^https:\/\/([^/?#]*)/i)?.[1] || '';
    if (
      parsed.username ||
      parsed.password ||
      authority.includes(':') ||
      trimmed.includes('?') ||
      trimmed.includes('#') ||
      trimmed.includes('%')
    ) {
      return {
        ok: false,
        error: {
          code: 'ssrf_blocked',
          title: 'Invalid GitHub URL',
          message: 'Credentials, ports, query strings, fragments, and encoded URLs are not allowed.',
        },
      };
    }

    const repositoryPath = parsed.pathname.endsWith('/')
      ? parsed.pathname.slice(0, -1)
      : parsed.pathname;
    const parts = repositoryPath.slice(1).split('/');
    if (parts.length !== 2) {
      return {
        ok: false,
        error: {
          code: 'ssrf_blocked',
          title: 'SSRF / Invalid Protocol Blocked',
          message: 'GitHub URL must include both owner and repository name (https://github.com/owner/repo).',
        },
      };
    }

    const owner = parts[0];
    const repository = parts[1].replace(/\.git$/i, '');
    if (!/^[a-zA-Z0-9](?:[a-zA-Z0-9]|-(?=[a-zA-Z0-9])){0,38}$/.test(owner) ||
        !/^[a-zA-Z0-9._-]{1,100}$/.test(repository) || repository === '.' || repository === '..') {
      return {
        ok: false,
        error: {
          code: 'ssrf_blocked',
          title: 'Invalid GitHub URL',
          message: 'GitHub repository URL must contain a valid owner and repository name.',
        },
      };
    }

    return {
      ok: true,
      normalizedUrl: `https://github.com/${owner}/${repository}`,
    };
  } catch {
    return {
      ok: false,
      error: {
        code: 'ssrf_blocked',
        title: 'SSRF / Invalid Protocol Blocked',
        message: 'Invalid URL syntax. Provide a valid https://github.com/owner/repo address.',
      },
    };
  }
}

async function requestWithTimeout<T>(
  url: string,
  options: RequestInit = {},
  timeoutMs = 4500
): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, {
      ...options,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });
    if (!response.ok) {
      const responseBody = await response.text();
      let message = `HTTP ${response.status}: ${response.statusText}`;
      if (responseBody) {
        try {
          const payload = JSON.parse(responseBody) as { detail?: unknown };
          if (typeof payload.detail === 'string' && payload.detail.trim()) {
            message = payload.detail;
          } else if (typeof payload.detail === 'object' && payload.detail !== null) {
            const detailMessage = (payload.detail as { message?: unknown }).message;
            if (typeof detailMessage === 'string' && detailMessage.trim()) {
              message = detailMessage;
            }
          }
        } catch {
          message = responseBody;
        }
      }
      throw new BackendRequestError(message, response.status);
    }
    return (await response.json()) as T;
  } finally {
    window.clearTimeout(timer);
  }
}

export const RepoLensApiService = {
  getDefaultBaseUrl(): string {
    return DEFAULT_API_BASE;
  },

  async checkBackendHealth(baseUrl = DEFAULT_API_BASE): Promise<BackendHealthResponse> {
    try {
      const data = await requestWithTimeout<{
        status: string;
        environment?: string;
        ollama?: { reachable: boolean; model: string; model_ready: boolean };
      }>(
        buildApiUrl(baseUrl, '/health'),
        { method: 'GET' },
        2800
      );
      const ollamaMessage = data.ollama
        ? ` Ollama ${data.ollama.reachable ? 'reachable' : 'unavailable'}; model ${data.ollama.model || 'unknown'} is ${data.ollama.model_ready ? 'ready' : 'not ready'}.`
        : '';
      return {
        connected: data.status === 'healthy',
        status: data.status === 'healthy' ? 'online' : 'offline',
        message: `Backend status: ${data.status}.${data.environment ? ` Environment: ${data.environment}.` : ''}${ollamaMessage}`,
        environment: data.environment,
        ollama: data.ollama,
      };
    } catch {
      return {
        connected: false,
        status: 'offline',
        message:
          'Backend health check failed. Verify the base URL and that the API is reachable.',
      };
    }
  },

  async listRepositories(baseUrl = DEFAULT_API_BASE): Promise<BackendRepository[]> {
    const data = await requestWithTimeout<{ repositories: BackendRepository[] }>(
      buildApiUrl(baseUrl, '/api/repos'),
      { method: 'GET' },
      15000
    );
    return data.repositories;
  },

  async fetchRepositoryFiles(
    repoId: string,
    baseUrl = DEFAULT_API_BASE
  ): Promise<BackendRepositoryFile[]> {
    const data = await requestWithTimeout<{ files: BackendRepositoryFile[] }>(
      buildApiUrl(baseUrl, `/api/repos/${encodeURIComponent(repoId)}/files`),
      { method: 'GET' }
    );
    return data.files;
  },

  async fetchRepositoryFile(
    repoId: string,
    path: string,
    baseUrl = DEFAULT_API_BASE
  ): Promise<BackendFileContent> {
    const query = new URLSearchParams({ path });
    return requestWithTimeout<BackendFileContent>(
      buildApiUrl(baseUrl, `/api/repos/${encodeURIComponent(repoId)}/file?${query}`),
      { method: 'GET' }
    );
  },

  async fetchRepositoryGraph(
    repoId: string,
    baseUrl = DEFAULT_API_BASE
  ): Promise<BackendGraphResponse> {
    return requestWithTimeout<BackendGraphResponse>(
      buildApiUrl(baseUrl, `/api/repos/${encodeURIComponent(repoId)}/graph`),
      { method: 'GET' }
    );
  },

  async ingestRepository(
    repoUrl: string,
    ref?: string,
    baseUrl = DEFAULT_API_BASE
  ): Promise<RepositoryIngestionResponse> {
    return requestWithTimeout<RepositoryIngestionResponse>(
      buildApiUrl(baseUrl, '/api/repos/ingest'),
      {
        method: 'POST',
        body: JSON.stringify({
          repo_url: repoUrl,
          ref: ref?.trim() || null,
        }),
      },
      600000
    );
  },

  async queryCodeAssistant(
    payload: RagQueryRequest,
    baseUrl = DEFAULT_API_BASE
  ): Promise<{ ok: boolean; data?: RagQueryResponse; error?: string }> {
    try {
      const response = await requestWithTimeout<{
        answer: string;
        citations?: BackendChatCitation[];
        validation?: CitationValidation;
        conversation_id?: string;
      }>(
        buildApiUrl(baseUrl, '/api/chat'),
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
        180000
      );
      return { ok: true, data: normalizeChatResponse(response) };
    } catch (err) {
      return {
        ok: false,
        error: err instanceof Error ? err.message : 'The chat request failed.',
      };
    }
  },
};
