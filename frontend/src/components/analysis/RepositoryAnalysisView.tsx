import React, { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  ArrowUpRight,
  Box,
  ChevronDown,
  FileCode2,
  FunctionSquare,
  Info,
  Loader2,
  Network,
  Search,
  X,
} from 'lucide-react';
import { RepositoryInfo } from '../../types/repolens';
import { BackendRepositoryFile, RepoLensApiService } from '../../services/api';
import { CodeViewerDrawer } from '../CodeViewerDrawer';

interface RepositoryAnalysisViewProps {
  activeRepo: RepositoryInfo;
  apiBaseUrl: string;
  isAnalyzing?: boolean;
  analysisSummaryNote?: string;
  onOpenTargetModal?: () => void;
  onInspectNodeInGraph: (nodeId: string) => void;
}

type ModuleQuickFilter = 'All Modules' | 'High Coupling' | 'AST Parsed';
type ModuleCategoryTag = 'All' | 'Graph' | 'Retrieval' | 'Ingestion' | 'API' | 'Auth' | 'Storage';
type RiskLevel = 'Low' | 'Medium' | 'Critical';

interface AnalysisModuleRow {
  id: string;
  fileName: string;
  filePath: string;
  category: Exclude<ModuleCategoryTag, 'All'>;
  language: string;
  lines: number;
  astParsed: boolean;
  fanIn: number;
  fanOut: number;
  risk: RiskLevel;
  summary: string;
  graphNodeId: string;
  symbols: {
    symbol_id: string;
    qualified_name: string;
    name: string;
    kind: 'class' | 'function' | 'schema';
    line_start: number;
    line_end: number;
  }[];
}

const QUICK_FILTER_PILLS: ModuleQuickFilter[] = [
  'All Modules',
  'High Coupling',
  'AST Parsed',
];

const CATEGORY_TAGS: ModuleCategoryTag[] = [
  'All',
  'Graph',
  'Retrieval',
  'Ingestion',
  'API',
  'Auth',
  'Storage',
];

const ANALYSIS_MODULE_ROWS: AnalysisModuleRow[] = [
  {
    id: 'mod-dep-builder',
    fileName: 'dep_builder.py',
    filePath: 'src/graph/dep_builder.py',
    category: 'Graph',
    language: 'Python',
    lines: 215,
    astParsed: true,
    fanIn: 3,
    fanOut: 3,
    risk: 'Critical',
    summary:
      'Constructs NetworkX DiGraph from AST symbols. Mutual circular import flagged with hybrid_rag.py.',
    graphNodeId: 'file-dep-builder',
    symbols: [
      {
        symbol_id: 'sym_dep_01',
        qualified_name: 'src.graph.dep_builder.DependencyGraph',
        name: 'DependencyGraph',
        kind: 'class',
        line_start: 20,
        line_end: 65,
      },
      {
        symbol_id: 'sym_dep_02',
        qualified_name: 'src.graph.dep_builder.DependencyGraph.detect_circular_imports',
        name: 'detect_circular_imports()',
        kind: 'function',
        line_start: 58,
        line_end: 65,
      },
    ],
  },
  {
    id: 'mod-hybrid-rag',
    fileName: 'hybrid_rag.py',
    filePath: 'src/retrieval/hybrid_rag.py',
    category: 'Retrieval',
    language: 'Python',
    lines: 278,
    astParsed: true,
    fanIn: 2,
    fanOut: 4,
    risk: 'Medium',
    summary:
      'Combines BM25 lexical scoring and ChromaDB vector search with k-hop NetworkX neighbor expansion.',
    graphNodeId: 'file-hybrid-rag',
    symbols: [
      {
        symbol_id: 'sym_rag_01',
        qualified_name: 'src.retrieval.hybrid_rag.HybridRetriever',
        name: 'HybridRetriever',
        kind: 'class',
        line_start: 25,
        line_end: 47,
      },
      {
        symbol_id: 'sym_rag_02',
        qualified_name: 'src.retrieval.hybrid_rag.query_graph_rag',
        name: 'query_graph_rag()',
        kind: 'function',
        line_start: 49,
        line_end: 66,
      },
    ],
  },
  {
    id: 'mod-ast-parser',
    fileName: 'ast_parser.py',
    filePath: 'src/ingestion/ast_parser.py',
    category: 'Ingestion',
    language: 'Python',
    lines: 242,
    astParsed: true,
    fanIn: 2,
    fanOut: 2,
    risk: 'Low',
    summary:
      'Executes Tree-sitter grammar queries to extract function/class spans, imports, and AST chunks.',
    graphNodeId: 'file-ast',
    symbols: [
      {
        symbol_id: 'sym_ast_01',
        qualified_name: 'src.ingestion.ast_parser.TreeSitterEngine',
        name: 'TreeSitterEngine',
        kind: 'class',
        line_start: 10,
        line_end: 34,
      },
      {
        symbol_id: 'sym_ast_02',
        qualified_name: 'src.ingestion.ast_parser.TreeSitterEngine.extract_symbols',
        name: 'extract_symbols()',
        kind: 'function',
        line_start: 19,
        line_end: 34,
      },
    ],
  },
  {
    id: 'mod-routes',
    fileName: 'routes.py',
    filePath: 'src/api/routes.py',
    category: 'API',
    language: 'Python',
    lines: 186,
    astParsed: true,
    fanIn: 1,
    fanOut: 3,
    risk: 'Medium',
    summary:
      'Demo API module; shared backend integration uses /health, /api/repos, /api/chat, and repository graph/file routes.',
    graphNodeId: 'file-routes',
    symbols: [
      {
        symbol_id: 'sym_api_01',
        qualified_name: 'src.api.routes.analyze_repository',
        name: 'analyze_repository()',
        kind: 'function',
        line_start: 11,
        line_end: 26,
      },
      {
        symbol_id: 'sym_api_02',
        qualified_name: 'src.api.routes.get_dependency_graph',
        name: 'get_dependency_graph()',
        kind: 'function',
        line_start: 28,
        line_end: 31,
      },
    ],
  },
  {
    id: 'mod-login',
    fileName: 'login.py',
    filePath: 'src/auth/login.py',
    category: 'Auth',
    language: 'Python',
    lines: 94,
    astParsed: true,
    fanIn: 1,
    fanOut: 1,
    risk: 'Low',
    summary:
      'Validates HS256/RS256 JWT signatures, expiration claims, and workspace read permissions.',
    graphNodeId: 'file-auth',
    symbols: [
      {
        symbol_id: 'sym_auth_01',
        qualified_name: 'src.auth.login.verify_jwt',
        name: 'verify_jwt()',
        kind: 'function',
        line_start: 22,
        line_end: 38,
      },
    ],
  },
  {
    id: 'mod-git-loader',
    fileName: 'git_loader.py',
    filePath: 'src/ingestion/git_loader.py',
    category: 'Ingestion',
    language: 'Python',
    lines: 148,
    astParsed: true,
    fanIn: 1,
    fanOut: 1,
    risk: 'Low',
    summary:
      'Performs sandboxed shallow GitPython cloning and commit-pinned checkout with URL allowlist validation.',
    graphNodeId: 'dir-ingestion',
    symbols: [
      {
        symbol_id: 'sym_git_01',
        qualified_name: 'src.ingestion.git_loader.validate_github_url',
        name: 'validate_github_url()',
        kind: 'function',
        line_start: 11,
        line_end: 28,
      },
      {
        symbol_id: 'sym_git_02',
        qualified_name: 'src.ingestion.git_loader.clone_and_checkout',
        name: 'clone_and_checkout()',
        kind: 'function',
        line_start: 29,
        line_end: 64,
      },
    ],
  },
  {
    id: 'mod-schemas',
    fileName: 'schemas.py',
    filePath: 'src/api/schemas.py',
    category: 'API',
    language: 'Python',
    lines: 118,
    astParsed: true,
    fanIn: 3,
    fanOut: 0,
    risk: 'Low',
    summary:
      'Pydantic v2 request and response DTO schemas for repository analysis and graph serialization.',
    graphNodeId: 'dir-api',
    symbols: [
      {
        symbol_id: 'sym_sch_01',
        qualified_name: 'src.api.schemas.AnalyzeRepoRequest',
        name: 'AnalyzeRepoRequest',
        kind: 'schema',
        line_start: 14,
        line_end: 32,
      },
      {
        symbol_id: 'sym_sch_02',
        qualified_name: 'src.api.schemas.ArchitectureGraphResponse',
        name: 'ArchitectureGraphResponse',
        kind: 'schema',
        line_start: 52,
        line_end: 84,
      },
    ],
  },
  {
    id: 'mod-session',
    fileName: 'session.py',
    filePath: 'src/db/session.py',
    category: 'Storage',
    language: 'Python',
    lines: 72,
    astParsed: true,
    fanIn: 2,
    fanOut: 1,
    risk: 'Low',
    summary:
      'Initializes SQLite WAL connection pool and relational telemetry persistence.',
    graphNodeId: 'file-db',
    symbols: [
      {
        symbol_id: 'sym_db_01',
        qualified_name: 'src.db.session.init_sqlite_pool',
        name: 'init_sqlite_pool()',
        kind: 'function',
        line_start: 8,
        line_end: 16,
      },
      {
        symbol_id: 'sym_db_02',
        qualified_name: 'src.db.session.get_db_session',
        name: 'get_db_session()',
        kind: 'function',
        line_start: 18,
        line_end: 20,
      },
    ],
  },
  {
    id: 'mod-pyproject',
    fileName: 'pyproject.toml',
    filePath: 'pyproject.toml',
    category: 'Storage',
    language: 'TOML',
    lines: 48,
    astParsed: false,
    fanIn: 4,
    fanOut: 0,
    risk: 'Low',
    summary:
      'Manifest declaring pinned FastAPI, Pydantic, tree-sitter, networkx, and chromadb versions.',
    graphNodeId: 'root-repo',
    symbols: [],
  },
];

function getRiskBadgeStyle(risk: RiskLevel) {
  if (risk === 'Critical') {
    return {
      pill: 'bg-red-50 border-red-200 text-red-700',
      dot: 'bg-red-600',
    };
  }
  if (risk === 'Medium') {
    return {
      pill: 'bg-amber-50 border-amber-200 text-amber-800',
      dot: 'bg-amber-500',
    };
  }
  return {
    pill: 'bg-emerald-50 border-emerald-200 text-emerald-700',
    dot: 'bg-emerald-600',
  };
}

export const RepositoryAnalysisView: React.FC<RepositoryAnalysisViewProps> = ({
  activeRepo,
  apiBaseUrl,
  isAnalyzing = false,
  onOpenTargetModal,
  onInspectNodeInGraph,
}) => {
  const [isBreakdownOpen, setIsBreakdownOpen] = useState(false);
  const [quickFilter, setQuickFilter] = useState<ModuleQuickFilter>('All Modules');
  const [categoryTag, setCategoryTag] = useState<ModuleCategoryTag>('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedRowId, setSelectedRowId] = useState<string>('mod-dep-builder');
  const [repositoryFiles, setRepositoryFiles] = useState<BackendRepositoryFile[]>([]);
  const [isLoadingFiles, setIsLoadingFiles] = useState(false);
  const [fileListError, setFileListError] = useState<string | null>(null);
  const [selectedFileCitation, setSelectedFileCitation] = useState<{
    chunk_id: string;
    file_path: string;
    line_range: [number, number] | null;
    status: 'unverified';
  } | null>(null);

  useEffect(() => {
    let isCurrent = true;
    setIsLoadingFiles(true);
    setFileListError(null);
    setSelectedFileCitation(null);
    RepoLensApiService.fetchRepositoryFiles(activeRepo.id, apiBaseUrl)
      .then((files) => {
        if (isCurrent) setRepositoryFiles(files);
      })
      .catch((error: unknown) => {
        if (!isCurrent) return;
        setRepositoryFiles([]);
        setFileListError(error instanceof Error ? error.message : 'File listing failed.');
      })
      .finally(() => {
        if (isCurrent) setIsLoadingFiles(false);
      });
    return () => {
      isCurrent = false;
    };
  }, [activeRepo.id, apiBaseUrl]);

  const astCoveragePct =
    activeRepo.healthScore === null
      ? null
      : activeRepo.healthScore >= 90
        ? 98.6
        : activeRepo.healthScore >= 85
          ? 96.4
          : 92.8;
  const hasCycle = activeRepo.status === 'Warning' || activeRepo.name === 'neural-gateway';

  const activeModuleRows = useMemo(() => {
    const isDefaultDemo =
      activeRepo.owner === 'repolens-demo' && activeRepo.name === 'neural-gateway';
    if (isDefaultDemo) return ANALYSIS_MODULE_ROWS;

    const scale = Math.max(0.6, activeRepo.totalFiles / 142);
    return ANALYSIS_MODULE_ROWS.map((row, idx) => ({
      ...row,
      lines: Math.max(38, Math.round(row.lines * scale)),
      risk:
        !hasCycle && row.risk === 'Critical'
          ? ('Low' as RiskLevel)
          : idx === 1 && hasCycle
            ? ('Critical' as RiskLevel)
            : row.risk,
      summary: `${activeRepo.owner}/${activeRepo.name} (${activeRepo.selectedRef.value}): ${row.summary}`,
    }));
  }, [activeRepo, hasCycle]);

  const filteredRows = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return activeModuleRows.filter((row) => {
      if (quickFilter === 'High Coupling' && row.fanIn + row.fanOut < 4) {
        return false;
      }
      if (quickFilter === 'AST Parsed' && !row.astParsed) {
        return false;
      }
      if (categoryTag !== 'All' && row.category !== categoryTag) {
        return false;
      }
      if (!query) return true;

      const matchesSymbol = row.symbols.some(
        (s) =>
          s.name.toLowerCase().includes(query) ||
          s.qualified_name.toLowerCase().includes(query)
      );
      return (
        row.fileName.toLowerCase().includes(query) ||
        row.filePath.toLowerCase().includes(query) ||
        row.category.toLowerCase().includes(query) ||
        row.summary.toLowerCase().includes(query) ||
        matchesSymbol
      );
    });
  }, [activeModuleRows, quickFilter, categoryTag, searchQuery]);

  const selectedRow = useMemo(() => {
    return (
      filteredRows.find((r) => r.id === selectedRowId) ||
      filteredRows[0] ||
      activeModuleRows[0]
    );
  }, [filteredRows, selectedRowId, activeModuleRows]);

  const commitSha = activeRepo.fullCommitSha || activeRepo.commitSha;

  return (
    <section
      aria-label="Repository Analysis Workspace"
      className="flex flex-col flex-1 space-y-8 overflow-y-auto text-[#0F172A]"
    >
      {/* Header */}
      <header className="flex flex-col sm:flex-row sm:items-end justify-between gap-6 pb-8 border-b border-slate-900/5">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="font-sans font-light uppercase text-3xl sm:text-4xl lg:text-[40px] text-[#0F172A] leading-none tracking-[0.22em]">
              Repository Analysis
            </h1>
            {isAnalyzing && (
              <Loader2 className="w-5 h-5 text-[#2563EB] animate-spin shrink-0" />
            )}
          </div>
          <p className="mt-2.5 text-xs text-[#475569]">
            Static AST coverage, coupling telemetry, and dependency risk overview.
          </p>
        </div>

        <button
          type="button"
          onClick={() => onOpenTargetModal?.()}
          className="mt-2 inline-flex items-center gap-2 rounded-full text-xs font-mono bg-white/88 border border-white hover:border-[#0B0F17] text-[#0F172A] px-4 py-1.5 shadow-sm transition-colors self-start sm:self-auto"
        >
          <span className="truncate max-w-[200px]">
            {activeRepo.owner}/{activeRepo.name}
          </span>
          <span aria-hidden="true" className="text-[#94A3B8]">/</span>
          <span className="text-[#2563EB] font-medium">{activeRepo.selectedRef.value}</span>
        </button>
      </header>

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
        <strong>Demo-only:</strong> repository health scores, AST coverage, module risk scores,
        and cycle summaries are not provided by the shared backend. Indexed files, chunk and
        symbol counts, chat, and the architecture graph use live backend data; repository
        ingestion is unavailable.
      </div>

      <section
        aria-label="Backend indexed repository files"
        className="rounded-2xl bg-white/80 border border-white/95 shadow-sm p-5 sm:p-6 space-y-4"
      >
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="font-sans font-medium uppercase text-sm tracking-[0.14em]">
              Indexed Files
            </h2>
            <p className="mt-1 text-[11px] text-[#64748B]">
              Live data from GET /api/repos/{activeRepo.id}/files
            </p>
          </div>
          <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-1 text-[10px] font-mono uppercase text-emerald-800">
            Backend
          </span>
        </div>
        {isLoadingFiles ? (
          <p className="text-xs text-[#64748B]">Loading indexed files…</p>
        ) : fileListError ? (
          <p role="status" className="text-xs text-amber-800">{fileListError}</p>
        ) : repositoryFiles.length === 0 ? (
          <p className="text-xs text-[#64748B]">No indexed files were returned for this repository.</p>
        ) : (
          <div className="max-h-72 overflow-y-auto divide-y divide-slate-100">
            {repositoryFiles.map((file) => (
              <button
                key={file.file_path}
                type="button"
                onClick={() =>
                  setSelectedFileCitation({
                    chunk_id: file.file_path,
                    file_path: file.file_path,
                    line_range: null,
                    status: 'unverified',
                  })
                }
                className="w-full flex items-center justify-between gap-4 py-2.5 text-left hover:bg-slate-50"
              >
                <span className="min-w-0 truncate font-mono text-xs text-[#0F172A]">
                  {file.file_path}
                </span>
                <span className="shrink-0 text-[10px] font-mono text-[#64748B]">
                  {file.chunk_count} chunks · {file.symbols.length} symbols
                </span>
              </button>
            ))}
          </div>
        )}
      </section>

      {/* 3 Spacious Frosted Metric Panes */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 lg:gap-8">
        <article className="relative rounded-2xl bg-white/65 backdrop-blur-md border border-white/75 shadow-[0_16px_40px_-18px_rgba(15,23,42,0.12)] p-8 sm:p-9 flex flex-col justify-between gap-8">
          <div className="text-xs font-mono uppercase tracking-[0.16em] text-[#475569]">
            Health Score
          </div>
          <div className="font-sans font-light text-5xl sm:text-6xl text-[#0F172A] tabular-nums leading-none">
            {activeRepo.healthScore ?? '—'}
            {activeRepo.healthScore !== null && (
              <span className="text-2xl text-[#64748B] font-mono font-normal">/100</span>
            )}
          </div>
          <p className="text-xs text-[#334155] leading-relaxed pt-4 border-t border-slate-900/5">
            {astCoveragePct === null
              ? 'Health and AST coverage metrics are not provided by the backend.'
              : `${astCoveragePct}% demo AST coverage`}
          </p>
        </article>

        <article className="relative rounded-2xl bg-white/65 backdrop-blur-md border border-white/75 shadow-[0_16px_40px_-18px_rgba(15,23,42,0.12)] p-8 sm:p-9 flex flex-col justify-between gap-8">
          <div className="text-xs font-mono uppercase tracking-[0.16em] text-[#475569]">
            Total AST Symbols
          </div>
          <div className="font-sans font-light text-5xl sm:text-6xl text-[#0F172A] tabular-nums leading-none">
            {activeRepo.totalSymbols}
          </div>
          <p className="text-xs text-[#334155] leading-relaxed tabular-nums pt-4 border-t border-slate-900/5">
            Extracted across {activeRepo.totalFiles} source files
          </p>
        </article>

        <article className="relative rounded-2xl bg-white/65 backdrop-blur-md border border-white/75 shadow-[0_16px_40px_-18px_rgba(15,23,42,0.12)] p-8 sm:p-9 flex flex-col justify-between gap-8">
          <div className="text-xs font-mono uppercase tracking-[0.16em] text-[#475569]">
            Dependency Status
          </div>
          <div className="font-sans font-normal uppercase text-2xl sm:text-3xl text-[#0F172A] leading-tight tracking-[0.1em]">
            {hasCycle ? '1 Cycle Flagged' : 'Clean DAG'}
          </div>
          <div className="flex items-center justify-between gap-3 pt-4 border-t border-slate-900/5">
            <p className="text-xs text-[#334155] truncate">
              {hasCycle ? 'dep_builder.py ↔ hybrid_rag.py' : 'Zero circular imports'}
            </p>
            <button
              type="button"
              onClick={() => onInspectNodeInGraph('file-dep-builder')}
              className="text-xs font-mono uppercase tracking-[0.14em] text-[#2563EB] hover:text-[#0F172A] inline-flex items-center gap-1 shrink-0 transition-colors"
            >
              <span>Inspect</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </article>
      </div>

      {/* Quiet Understated Approximation Footnote */}
      <p className="inline-flex items-center gap-2 text-xs text-[#475569]">
        <Info className="w-3.5 h-3.5 text-[#2563EB] shrink-0" />
        <span>
          Call edges and test linkages are algorithmically inferred approximations.
        </span>
      </p>

      {/* Collapsible Full Module Breakdown Accordion */}
      <div className="relative rounded-2xl bg-white/65 backdrop-blur-md border border-white/75 shadow-[0_16px_40px_-18px_rgba(15,23,42,0.12)] overflow-hidden">
        <button
          type="button"
          onClick={() => setIsBreakdownOpen((prev) => !prev)}
          aria-expanded={isBreakdownOpen}
          className="w-full px-8 py-6 flex items-center justify-between gap-4 text-left hover:bg-white/70 transition-colors"
        >
          <div className="flex items-center gap-4 min-w-0">
            <span className="font-sans font-light uppercase text-lg sm:text-xl text-[#0F172A] tracking-[0.16em]">
              View Full Module Breakdown
            </span>
            <span className="rounded-full bg-slate-900 text-white px-3 py-0.5 text-[11px] font-mono tabular-nums">
              {activeModuleRows.length} MODULES
            </span>
          </div>
          <ChevronDown
            className={`w-5 h-5 text-[#475569] shrink-0 transition-transform duration-300 ${
              isBreakdownOpen ? 'rotate-180' : ''
            }`}
          />
        </button>

        <AnimatePresence initial={false}>
          {isBreakdownOpen && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
              className="overflow-hidden border-t border-slate-200/80"
            >
              <div className="p-7 sm:p-8 space-y-6">
                {/* Filter & Search Bar */}
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                  <div className="flex flex-wrap items-center gap-3">
                    <div
                      className="inline-flex items-center rounded-full p-1 border border-slate-200 bg-slate-100"
                      role="group"
                      aria-label="Quick module filters"
                    >
                      {QUICK_FILTER_PILLS.map((pill) => {
                        const isActive = quickFilter === pill;
                        return (
                          <button
                            key={pill}
                            type="button"
                            onClick={() => setQuickFilter(pill)}
                            className={`px-3.5 py-1.5 rounded-full text-xs font-mono transition-colors whitespace-nowrap ${
                              isActive
                                ? 'bg-white text-[#0F172A] shadow-xs font-medium'
                                : 'text-[#475569] hover:text-[#0F172A]'
                            }`}
                          >
                            {pill}
                          </button>
                        );
                      })}
                    </div>

                    <div
                      className="flex flex-wrap items-center gap-1.5"
                      role="group"
                      aria-label="Module category tags"
                    >
                      {CATEGORY_TAGS.map((tag) => {
                        const active = categoryTag === tag;
                        return (
                          <button
                            key={tag}
                            type="button"
                            onClick={() => setCategoryTag(tag)}
                            className={`px-3 py-1.5 rounded-full text-[11px] font-mono border transition-colors whitespace-nowrap ${
                              active
                                ? 'bg-[#0B0F17] text-white border-[#0B0F17]'
                                : 'bg-white text-[#475569] hover:border-slate-400 hover:text-[#0F172A] border-slate-200'
                            }`}
                          >
                            {tag}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="relative w-full lg:w-72 shrink-0">
                    <Search className="w-3.5 h-3.5 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Filter files or symbols…"
                      aria-label="Filter repository files and symbols"
                      className="w-full h-10 pl-10 pr-8 rounded-full bg-white border border-slate-200 text-xs font-mono text-[#0F172A] placeholder:text-[#64748B] focus:outline-none focus:border-[#0B0F17] transition-colors"
                    />
                    {searchQuery && (
                      <button
                        type="button"
                        onClick={() => setSearchQuery('')}
                        aria-label="Clear filter"
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-[#64748B] hover:text-[#0F172A]"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                {/* File & Symbol Breakdown Table */}
                <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
                  <table className="w-full min-w-[640px] text-left border-collapse text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200">
                      <tr className="text-[11px] font-mono uppercase tracking-[0.14em] text-[#475569]">
                        <th className="py-3.5 px-4 font-medium">Module</th>
                        <th className="py-3.5 px-3 font-medium">AST Symbols</th>
                        <th className="py-3.5 px-3 font-medium">Category</th>
                        <th className="py-3.5 px-3 font-medium text-center">Coupling</th>
                        <th className="py-3.5 px-3 font-medium">Risk</th>
                        <th className="py-3.5 px-4 font-medium text-right">Graph</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200/80">
                      {filteredRows.map((row) => {
                        const isSelected = selectedRow?.id === row.id;
                        const riskBadge = getRiskBadgeStyle(row.risk);

                        return (
                          <tr
                            key={row.id}
                            onClick={() => setSelectedRowId(row.id)}
                            className={`cursor-pointer transition-colors ${
                              isSelected ? 'bg-blue-50/55' : 'bg-white hover:bg-slate-50'
                            }`}
                          >
                            <td className="py-3.5 px-4">
                              <div className="flex items-center gap-2.5 min-w-0">
                                <FileCode2 className="w-4 h-4 text-[#2563EB] shrink-0" />
                                <div className="min-w-0">
                                  <div className="font-mono font-medium text-[#0F172A] truncate">
                                    {row.fileName}
                                  </div>
                                  <div className="font-mono text-[10px] text-[#64748B] truncate">
                                    {row.filePath} · {row.lines}L
                                  </div>
                                </div>
                              </div>
                            </td>

                            <td className="py-3.5 px-3">
                              {row.symbols.length > 0 ? (
                                <div className="flex flex-wrap gap-1.5 max-w-[220px]">
                                  {row.symbols.slice(0, 2).map((sym) => (
                                    <span
                                      key={sym.symbol_id}
                                      title={`${sym.qualified_name} (L${sym.line_start}–${sym.line_end})`}
                                      className="px-2 py-0.5 rounded-md bg-slate-100 border border-slate-200 text-[#0F172A] font-mono text-[10px] truncate max-w-[140px]"
                                    >
                                      {sym.name}
                                    </span>
                                  ))}
                                </div>
                              ) : (
                                <span className="font-mono text-[10px] text-[#64748B]">
                                  Config manifest
                                </span>
                              )}
                            </td>

                            <td className="py-3.5 px-3 whitespace-nowrap text-[#334155]">
                              {row.category}
                            </td>

                            <td className="py-3.5 px-3 text-center whitespace-nowrap font-mono text-[11px] text-[#0F172A] tabular-nums">
                              {row.fanIn}↓ / {row.fanOut}↑
                            </td>

                            <td className="py-3.5 px-3 whitespace-nowrap">
                              <span
                                className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-[10px] font-mono uppercase tracking-wider ${riskBadge.pill}`}
                              >
                                <span className={`w-1.5 h-1.5 rounded-full ${riskBadge.dot}`} />
                                <span>{row.risk}</span>
                              </span>
                            </td>

                            <td className="py-3.5 px-4 text-right whitespace-nowrap">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  onInspectNodeInGraph(row.graphNodeId);
                                }}
                                className="px-3 py-1 rounded-full bg-slate-100 hover:bg-[#0B0F17] text-[10px] font-mono uppercase tracking-[0.12em] text-[#0F172A] hover:text-white inline-flex items-center gap-1 transition-colors"
                              >
                                <span>Locate</span>
                                <ArrowUpRight className="w-3 h-3" />
                              </button>
                            </td>
                          </tr>
                        );
                      })}

                      {filteredRows.length === 0 && (
                        <tr>
                          <td colSpan={6} className="py-10 px-4 text-center text-xs text-[#64748B]">
                            No modules match the active filter and search query.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>

                {/* Selected Module Strip */}
                {selectedRow && (
                  <div className="pt-4 border-t border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div className="min-w-0 space-y-2">
                      <div className="flex items-center gap-2.5 flex-wrap">
                        <span className="font-mono text-xs font-medium text-[#0F172A]">
                          {selectedRow.filePath}
                        </span>
                        <span className="font-mono text-[10px] text-[#64748B]">
                          {selectedRow.language} · {selectedRow.lines} lines · {commitSha.slice(0, 7)}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        {selectedRow.symbols.length > 0 ? (
                          selectedRow.symbols.map((sym) => (
                            <span
                              key={sym.symbol_id}
                              title={`${sym.symbol_id} · ${sym.qualified_name}`}
                              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-100 border border-slate-200 text-[#0F172A] font-mono text-[10px]"
                            >
                              {sym.kind === 'class' ? (
                                <Box className="w-3 h-3 text-[#2563EB]" />
                              ) : (
                                <FunctionSquare className="w-3 h-3 text-[#2563EB]" />
                              )}
                              <span>{sym.name}</span>
                              <span className="text-[#64748B]">
                                L{sym.line_start}–{sym.line_end}
                              </span>
                            </span>
                          ))
                        ) : (
                          <span className="text-xs text-[#475569]">{selectedRow.summary}</span>
                        )}
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => onInspectNodeInGraph(selectedRow.graphNodeId)}
                      className="metallic-cta px-5 py-2.5 text-[11px] font-mono uppercase tracking-[0.14em] inline-flex items-center justify-center gap-2 whitespace-nowrap shrink-0"
                    >
                      <Network className="w-3.5 h-3.5" />
                      <span>Open in Architecture</span>
                    </button>
                  </div>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      <CodeViewerDrawer
        citation={selectedFileCitation}
        repoId={activeRepo.id}
        apiBaseUrl={apiBaseUrl}
        commitSha={commitSha}
        onClose={() => setSelectedFileCitation(null)}
      />
    </section>
  );
};
