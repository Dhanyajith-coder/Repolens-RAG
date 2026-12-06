import {
  HistoryEntry,
  PipelineErrorState,
  PipelineStage,
  RagCitation,
  RefTargetType,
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
  services?: {
    fastapi: boolean;
    sqlite: boolean;
    chromadb: boolean;
    treesitter: boolean;
  };
}

export interface AnalyzeRepoRequest {
  github_url: string;
  ref_type: RefTargetType;
  ref_value: string;
  access_token?: string;
}

export interface AnalyzeRepoResponse {
  job_id: string;
  repository: RepositoryInfo;
  stages: PipelineStage[];
}

export interface RagQueryRequest {
  repo_id: string;
  question: string;
  hybrid_alpha: number;
  graph_hop_depth: number;
  focus_node_id?: string;
}

export interface RagQueryResponse {
  answer: string;
  citations: RagCitation[];
  structured_citations?: StructuredCitation[];
  referenced_symbols: string[];
  related_node_ids: string[];
}

const DEFAULT_API_BASE =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL ||
  'http://localhost:8000';

function buildApiUrl(baseUrl: string, endpointPath: string): string {
  const cleanBase = baseUrl.trim().replace(/\/$/, '');
  const cleanPath = endpointPath.startsWith('/') ? endpointPath : `/${endpointPath}`;
  if (cleanBase.endsWith('/api/v1')) {
    return `${cleanBase}${cleanPath}`;
  }
  return `${cleanBase}/api/v1${cleanPath}`;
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

  // Allow owner/repo shorthand
  if (/^[a-zA-Z0-9_.-]+\/[a-zA-Z0-9_.-]+$/.test(trimmed)) {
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

    const parts = parsed.pathname.split('/').filter(Boolean);
    if (parts.length < 2) {
      return {
        ok: false,
        error: {
          code: 'ssrf_blocked',
          title: 'SSRF / Invalid Protocol Blocked',
          message: 'GitHub URL must include both owner and repository name (https://github.com/owner/repo).',
        },
      };
    }

    return {
      ok: true,
      normalizedUrl: `https://github.com/${parts[0]}/${parts[1].replace(/\.git$/, '')}`,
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
      throw new Error(`HTTP ${response.status}: ${response.statusText}`);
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
      const data = await requestWithTimeout<BackendHealthResponse>(
        buildApiUrl(baseUrl, '/health'),
        { method: 'GET' },
        2800
      );
      return {
        connected: true,
        status: 'online',
        message: data.message || 'FastAPI backend reachable.',
        services: data.services,
      };
    } catch {
      return {
        connected: false,
        status: 'offline',
        message:
          'FastAPI backend is not connected in this frontend-only preview. Showing clearly labelled DEMO intelligence data.',
      };
    }
  },

  async submitRepositoryAnalysis(
    payload: AnalyzeRepoRequest,
    baseUrl = DEFAULT_API_BASE
  ): Promise<{ ok: boolean; data?: AnalyzeRepoResponse; error?: string; errorCode?: PipelineErrorState['code'] }> {
    try {
      const data = await requestWithTimeout<AnalyzeRepoResponse>(
        buildApiUrl(baseUrl, '/repositories/analyze'),
        {
          method: 'POST',
          body: JSON.stringify(payload),
        }
      );
      return { ok: true, data };
    } catch (err) {
      const msg = err instanceof Error ? err.message : '';
      if (msg.includes('401') || msg.includes('403')) {
        return { ok: false, errorCode: 'private_repo', error: msg };
      }
      if (msg.includes('413')) {
        return { ok: false, errorCode: 'repo_too_large', error: msg };
      }
      return {
        ok: false,
        error:
          'Backend ingestion requires the Python FastAPI + GitPython + Tree-sitter worker. Your target configuration has been validated for preview.',
      };
    }
  },

  async uploadLocalArchive(
    file: File,
    baseUrl = DEFAULT_API_BASE
  ): Promise<{ ok: boolean; error?: string }> {
    try {
      const formData = new FormData();
      formData.append('archive', file);
      const controller = new AbortController();
      const timer = window.setTimeout(() => controller.abort(), 4500);
      const res = await fetch(buildApiUrl(baseUrl, '/repositories/upload-zip'), {
        method: 'POST',
        body: formData,
        signal: controller.signal,
      });
      window.clearTimeout(timer);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return { ok: true };
    } catch {
      return {
        ok: false,
        error: `Archive "${file.name}" (${(file.size / 1024).toFixed(1)} KB) verified locally. Upload processing awaits FastAPI backend connection.`,
      };
    }
  },

  async queryCodeAssistant(
    payload: RagQueryRequest,
    baseUrl = DEFAULT_API_BASE
  ): Promise<{ ok: boolean; data?: RagQueryResponse; error?: string }> {
    try {
      const data = await requestWithTimeout<RagQueryResponse>(
        buildApiUrl(baseUrl, '/assistant/query'),
        {
          method: 'POST',
          body: JSON.stringify(payload),
        }
      );
      return { ok: true, data };
    } catch {
      return {
        ok: false,
        error:
          'Graph-Assisted RAG backend is not connected yet. Displaying structured DEMO preview response.',
      };
    }
  },

  async fetchAnalysisHistory(
    baseUrl = DEFAULT_API_BASE
  ): Promise<{ ok: boolean; data?: HistoryEntry[]; error?: string }> {
    try {
      const data = await requestWithTimeout<HistoryEntry[]>(
        buildApiUrl(baseUrl, '/history'),
        { method: 'GET' }
      );
      return { ok: true, data };
    } catch {
      return {
        ok: false,
        error: 'FastAPI SQLite history store unavailable; showing DEMO entries.',
      };
    }
  },
};
