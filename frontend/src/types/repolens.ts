export type NavigationSection =
  | 'overview'
  | 'analysis'
  | 'architecture'
  | 'assistant'
  | 'history'
  | 'settings';

export type RefTargetType = 'branch' | 'tag' | 'commit';

export interface RepoRefOption {
  type: RefTargetType;
  label: string;
  value: string;
  isDefault?: boolean;
  timestamp?: string;
}

export interface LanguageStat {
  name: string;
  percentage: number;
  files: number;
  color: string;
}

/**
 * Backend-aligned RepositoryTarget contract (Steps 1, 5, 12)
 */
export interface RepositoryTarget {
  repo_url: string;
  ref: string;
  commit_sha: string;
  file_count: number;
  symbol_count: number;
  health_score: number | null;
}

export interface RepositoryInfo {
  id: string;
  name: string;
  owner: string;
  url: string;
  defaultBranch: string;
  selectedRef: RepoRefOption;
  commitSha: string;
  fullCommitSha?: string;
  lastIndexed: string;
  healthScore: number | null;
  totalFiles: number;
  totalSymbols: number;
  totalDependencies: number;
  status: 'Preview Ready' | 'Warning' | 'Failed' | 'Indexed';
  isDemo: boolean;
  languages: LanguageStat[];
}

export type IndexingJobStatus = 'pending' | 'indexing' | 'ready' | 'failed';

export type PipelineErrorCode =
  | 'private_repo'
  | 'repo_too_large'
  | 'job_failed'
  | 'ssrf_blocked';

export interface PipelineErrorState {
  code: PipelineErrorCode;
  title: string;
  message: string;
  details?: string;
  job_id?: string;
}

export interface IndexingJobState {
  job_id: string;
  status: IndexingJobStatus;
  current_stage: string;
  progress_pct: number;
  commit_sha: string;
  started_at: string;
  error?: PipelineErrorState | null;
}

export interface PipelineStage {
  id: string;
  step: number;
  title: string;
  shortTitle: string;
  description: string;
  technology: string;
  previewProgress: number;
  status: 'preview' | 'awaiting_backend' | 'warning';
}

export type ArchNodeCategory =
  | 'root'
  | 'directory'
  | 'file'
  | 'class'
  | 'function'
  | 'import'
  | 'dependency';

export type HealthState = 'healthy' | 'warning' | 'issue';

/**
 * Backend-aligned ASTSymbol contract (Steps 16, 20)
 */
export interface ASTSymbol {
  symbol_id: string;
  qualified_name: string;
  kind: 'function' | 'class' | 'module' | 'schema' | 'method' | 'import';
  file_path: string;
  line_start: number;
  line_end: number;
  commit_sha: string;
}

/**
 * Backend-aligned GraphNode & GraphEdge contracts (Steps 18, 19, 20, 21)
 */
export interface GraphNode {
  id: string;
  label: string;
  kind: ArchNodeCategory;
  symbol_count: number;
  path: string;
}

export type GraphEdgeType = 'imports' | 'calls' | 'inherits' | 'contains' | 'references';
export type GraphEdgeConfidence = 'resolved' | 'ambiguous' | 'unresolved';

export interface GraphEdge {
  source: string;
  target: string;
  type: GraphEdgeType;
  confidence: GraphEdgeConfidence;
}

export interface ArchNodeData extends Record<string, unknown> {
  label: string;
  category: ArchNodeCategory;
  filePath: string;
  lineRange?: string;
  health: HealthState;
  summary: string;
  symbolCount?: number;
  metrics?: {
    loc?: number;
    fanIn: number;
    fanOut: number;
  };
  isDimmed?: boolean;
  isSelected?: boolean;
  highlightRole?: 'none' | 'selected' | 'upstream' | 'downstream';
}

export interface ArchEdgeMeta extends Record<string, unknown> {
  relationship: GraphEdgeType | 'defines' | 'depends_on';
  edgeType: GraphEdgeType;
  confidence: GraphEdgeConfidence;
  health: HealthState;
  note?: string;
  isHighlighted?: boolean;
  isDimmed?: boolean;
}

export interface FileTreeNode {
  id: string;
  name: string;
  path: string;
  kind: 'folder' | 'file';
  language?: string;
  lines?: number;
  symbols?: {
    name: string;
    type: 'class' | 'function' | 'constant';
    line: number;
  }[];
  summary?: string;
  graphNodeId?: string;
  children?: FileTreeNode[];
}

export type CitationStatus = 'valid' | 'unreferenced' | 'unverified' | 'invalid';

/**
 * Structured Citation contract (Steps 48, 49, 52, 61, 62)
 */
export interface StructuredCitation {
  chunk_id: string;
  file_path: string;
  line_range: [number, number] | null;
  status: CitationStatus;
  symbol?: string;
  node_id?: string;
}

export interface CitationValidationIssue {
  severity: 'error' | 'warning';
  type: string;
  detail: string;
}

export interface CitationValidation {
  valid?: boolean;
  referenced?: string[];
  issues?: CitationValidationIssue[];
}

export interface RagCitation {
  chunk_id?: string;
  filePath: string;
  lines: string;
  line_range?: [number, number];
  status?: CitationStatus;
  symbol?: string;
  nodeId?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  timestamp?: string;
  content: string;
  citations: StructuredCitation[];
  validation?: CitationValidation;
  is_streaming: boolean;
  sections?: {
    heading: string;
    body: string;
  }[];
  codeSnippet?: {
    language: string;
    filePath: string;
    startLine: number;
    code: string;
  };
  referencedSymbols?: string[];
  relatedNodeIds?: string[];
  isDemoPreview?: boolean;
}

export interface HistoryEntry {
  id: string;
  repoName: string;
  githubUrl: string;
  branch: string;
  commitSha: string;
  analyzedAt: string;
  indexedFiles: number;
  symbolsCount: number;
  healthScore: number;
  primaryLanguage: string;
  status: 'Indexed' | 'Warning' | 'Failed';
  statusNote: string;
  isDemo: boolean;
}

export interface RepoLensSettings {
  apiBaseUrl: string;
  defaultTargetMode: 'latest_default_branch' | 'pinned_commit';
  chunkTokenLimit: number;
  hybridAlpha: number; // 0 = BM25 lexical only, 1 = ChromaDB vector only
  graphHopDepth: 1 | 2 | 3;
  enableTreeSitterStrictMode: boolean;
}
