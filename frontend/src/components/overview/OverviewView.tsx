import React, { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { Code2, FileCode2, MessageSquareCode, Network, X } from 'lucide-react';
import { OVERVIEW_PROGRESS_STAGES } from '../../data/demoData';
import { PipelineErrorBanner } from '../PipelineErrorBanner';
import { TopologyBackdrop } from '../TopologyBackdrop';
import {
  IndexingJobState,
  NavigationSection,
  PipelineStage,
  RepoRefOption,
  RepositoryInfo,
  RepositoryTarget,
} from '../../types/repolens';

interface OverviewViewProps {
  activeRepo: RepositoryInfo;
  apiBaseUrl?: string;
  backendConnected?: boolean;
  isAnalyzing?: boolean;
  analysisSummaryNote?: string;
  pipelineStages?: PipelineStage[];
  jobState?: IndexingJobState;
  isFullScreen?: boolean;
  closeInspectorSignal?: number;
  openInspectorSignal?: number;
  onToggleFullScreen?: () => void;
  onOpenTargetModal?: () => void;
  onRetryJob?: (accessToken?: string) => void;
  onDismissJobError?: () => void;
  onNavigate: (section: NavigationSection) => void;
  onInspectGraphNode: (nodeId: string) => void;
  onUpdateTarget?: (url: string, refOption: RepoRefOption) => void;
}

interface SpatialModuleNode {
  id: string;
  graphNodeId: string;
  label: string;
  symbolName: string;
  filePath: string;
  layer: string;
  stageNumber: number;
  symbols: number;
  lines: number;
  status: 'healthy' | 'warning' | 'cycle';
  x: number;
  y: number;
  signatures: string[];
  summary: string;
}

const SPATIAL_NODES: SpatialModuleNode[] = [
  {
    id: 'gateway',
    graphNodeId: 'file-routes',
    label: 'API Gateway',
    symbolName: 'APIGatewayRouter',
    filePath: 'src/api/routes.py',
    layer: 'Ingress',
    stageNumber: 1,
    symbols: 24,
    lines: 412,
    status: 'healthy',
    x: 18,
    y: 24,
    signatures: [
      'async def analyze_repo(payload: AnalyzeRequest) -> JobStatus',
      'async def query_code_assistant(req: AssistantQuery) -> RagAnswer',
    ],
    summary:
      'FastAPI router entrypoints orchestrating analysis jobs, AST queries, and health telemetry.',
  },
  {
    id: 'auth',
    graphNodeId: 'fn-verify-jwt',
    label: 'Auth Guard',
    symbolName: 'verify_jwt',
    filePath: 'src/auth/login.py',
    layer: 'Security',
    stageNumber: 2,
    symbols: 14,
    lines: 236,
    status: 'healthy',
    x: 50,
    y: 17,
    signatures: [
      'def verify_jwt(token: str, audience: str) -> WorkspaceClaims',
      'def require_repo_scope(claims: WorkspaceClaims) -> bool',
    ],
    summary:
      'JWT token validation and scoped workspace session verification before repository indexing.',
  },
  {
    id: 'ast',
    graphNodeId: 'file-ast',
    label: 'Tree-sitter AST',
    symbolName: 'TreeSitterEngine',
    filePath: 'src/ingestion/ast_parser.py',
    layer: 'Parsing',
    stageNumber: 3,
    symbols: 48,
    lines: 684,
    status: 'healthy',
    x: 19,
    y: 74,
    signatures: [
      'def parse_file_ast(path: Path, lang: Grammar) -> list[AstSymbol]',
      'def extract_call_edges(tree: Tree) -> list[ImportEdge]',
    ],
    summary:
      'Extracts functions, classes, imports, and line-accurate spans across multi-language source trees.',
  },
  {
    id: 'graph',
    graphNodeId: 'file-dep-builder',
    label: 'Dep Graph',
    symbolName: 'DependencyGraph',
    filePath: 'src/graph/dep_builder.py',
    layer: 'NetworkX',
    stageNumber: 4,
    symbols: 36,
    lines: 528,
    status: 'cycle',
    x: 50,
    y: 50,
    signatures: [
      'def build_dependency_graph(symbols: list[AstSymbol]) -> nx.DiGraph',
      'def detect_import_cycles(graph: nx.DiGraph) -> list[CyclePath]',
    ],
    summary:
      'Directed dependency graph builder; currently flags 1 circular import edge with Hybrid RAG.',
  },
  {
    id: 'rag',
    graphNodeId: 'file-hybrid-rag',
    label: 'Hybrid RAG',
    symbolName: 'query_graph_rag',
    filePath: 'src/retrieval/hybrid_rag.py',
    layer: 'Reasoning',
    stageNumber: 5,
    symbols: 41,
    lines: 590,
    status: 'warning',
    x: 82,
    y: 26,
    signatures: [
      'async def query_graph_rag(question: str, alpha: float, hops: int) -> RagResult',
      'def fuse_bm25_and_chroma(lexical: list[Chunk], dense: list[Chunk]) -> list[Chunk]',
    ],
    summary:
      'Fuses BM25 lexical ranking with ChromaDB embeddings and k-hop graph context retrieval.',
  },
  {
    id: 'sqlite',
    graphNodeId: 'file-db',
    label: 'SQLite WAL',
    symbolName: 'SessionWALManager',
    filePath: 'src/db/session.py',
    layer: 'Persistence',
    stageNumber: 6,
    symbols: 19,
    lines: 310,
    status: 'healthy',
    x: 81,
    y: 75,
    signatures: [
      'def commit_snapshot(repo_id: str, commit_sha: str, nodes: list[Node]) -> None',
      'def fetch_symbol_metadata(repo_id: str, symbol: str) -> SymbolRecord | None',
    ],
    summary:
      'Stores commit-scoped repository snapshots, AST symbol metadata, and query audit trails.',
  },
];

interface SpatialLink {
  from: string;
  to: string;
  kind: 'normal' | 'warning' | 'cycle';
}

const SPATIAL_LINKS: SpatialLink[] = [
  { from: 'gateway', to: 'auth', kind: 'normal' },
  { from: 'gateway', to: 'ast', kind: 'normal' },
  { from: 'ast', to: 'graph', kind: 'normal' },
  { from: 'graph', to: 'rag', kind: 'cycle' },
  { from: 'rag', to: 'sqlite', kind: 'warning' },
  { from: 'ast', to: 'sqlite', kind: 'normal' },
];

export const OverviewView: React.FC<OverviewViewProps> = ({
  activeRepo,
  pipelineStages,
  jobState,
  isFullScreen: controlledFullScreen,
  closeInspectorSignal = 0,
  openInspectorSignal = 0,
  onOpenTargetModal,
  onRetryJob,
  onDismissJobError,
  onNavigate,
  onInspectGraphNode,
}) => {
  const [selectedNodeId, setSelectedNodeId] = useState<string>('graph');
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState<boolean>(false);
  const [localFullScreen, setLocalFullScreen] = useState<boolean>(false);

  const stages = pipelineStages ?? OVERVIEW_PROGRESS_STAGES;
  const readyStages = stages.filter((s) => s.status === 'preview').length;
  const isFullScreen = controlledFullScreen ?? localFullScreen;

  const repoTarget: RepositoryTarget = useMemo(
    () => ({
      repo_url: activeRepo.url,
      ref: activeRepo.selectedRef.value,
      commit_sha:
        jobState?.commit_sha ||
        activeRepo.fullCommitSha ||
        activeRepo.commitSha,
      file_count: activeRepo.totalFiles,
      symbol_count: activeRepo.totalSymbols,
      health_score: activeRepo.healthScore,
    }),
    [activeRepo, jobState?.commit_sha]
  );

  useEffect(() => {
    if (closeInspectorSignal === 0) return;
    if (drawerOpen) {
      setDrawerOpen(false);
      return;
    }
    if (localFullScreen) {
      setLocalFullScreen(false);
    }
  }, [closeInspectorSignal, drawerOpen, localFullScreen]);

  useEffect(() => {
    if (openInspectorSignal === 0) return;
    setDrawerOpen(true);
  }, [openInspectorSignal]);

  const spatialNodes = useMemo<SpatialModuleNode[]>(() => {
    const isDefaultDemo =
      activeRepo.owner === 'repolens-demo' && activeRepo.name === 'neural-gateway';
    if (isDefaultDemo) return SPATIAL_NODES;

    const scale = Math.max(0.65, activeRepo.totalSymbols / 684);
    const hasCycle = activeRepo.status === 'Warning';
    const primaryLangExt =
      activeRepo.languages[0]?.name === 'TypeScript'
        ? 'ts'
        : activeRepo.languages[0]?.name === 'Rust'
          ? 'rs'
          : 'py';

    return SPATIAL_NODES.map((node, index) => {
      const scaledSymbols = Math.max(6, Math.round(node.symbols * scale));
      const scaledLines = Math.max(84, Math.round(node.lines * scale));
      const baseName = node.filePath.split('/').pop()?.replace(/\.\w+$/, '') || node.id;
      const customPath = `${activeRepo.name}/src/${node.layer.toLowerCase()}/${baseName}.${primaryLangExt}`;

      let status: SpatialModuleNode['status'] = node.status;
      if (!hasCycle && status === 'cycle') {
        status = 'healthy';
      }
      if (index === 4 && hasCycle) {
        status = 'warning';
      }

      return {
        ...node,
        filePath: customPath,
        symbols: scaledSymbols,
        lines: scaledLines,
        status,
        summary: `${activeRepo.owner}/${activeRepo.name} (${activeRepo.selectedRef.value}): ${node.summary}`,
      };
    });
  }, [activeRepo]);

  const dependencyCounts = useMemo(() => {
    const map: Record<string, { incoming: number; outgoing: number; total: number }> = {};
    spatialNodes.forEach((n) => {
      map[n.id] = { incoming: 0, outgoing: 0, total: 0 };
    });
    SPATIAL_LINKS.forEach((link) => {
      if (map[link.from]) {
        map[link.from].outgoing += 1;
        map[link.from].total += 1;
      }
      if (map[link.to]) {
        map[link.to].incoming += 1;
        map[link.to].total += 1;
      }
    });
    return map;
  }, [spatialNodes]);

  const selectedNode =
    spatialNodes.find((n) => n.id === selectedNodeId) || spatialNodes[3];
  const selectedDepStats = dependencyCounts[selectedNode.id] || {
    incoming: 0,
    outgoing: 0,
    total: 0,
  };

  const handleNodeClick = (e: React.MouseEvent, nodeId: string) => {
    e.stopPropagation();
    setSelectedNodeId(nodeId);
    setDrawerOpen(true);
  };

  const activeHighlightId = hoveredNodeId || (drawerOpen ? selectedNode.id : null);

  return (
    <div
      className={`spatial-stage relative h-full min-h-[560px] sm:min-h-[640px] flex flex-col p-7 sm:p-10 lg:p-12 overflow-hidden ${
        isFullScreen ? 'min-h-full bg-white/65 backdrop-blur-md' : ''
      }`}
    >
      <TopologyBackdrop variant="overview" />

      {/* Clean Spaced Header */}
      <header className="relative z-10 pb-6 mb-8 border-b border-slate-900/5 flex flex-col sm:flex-row sm:items-end justify-between gap-4 shrink-0">
        <div>
          <h1 className="font-sans font-light uppercase text-2xl sm:text-4xl text-[#0F172A] leading-none tracking-[0.22em]">
            Architecture Overview
          </h1>
          <p className="mt-2 text-xs text-[#475569]">
            Click any module node to inspect signatures, dependencies, and graph links.
          </p>
        </div>

        <div className="mt-2 flex flex-wrap items-center gap-2 self-start sm:self-auto">
          <span className="inline-flex items-center gap-2 rounded-full bg-white/85 border border-white shadow-sm text-[#0F172A] px-4 py-1.5 text-xs font-mono">
            <span className="truncate max-w-[200px]">
              {activeRepo.owner}/{activeRepo.name}
            </span>
            <span className="text-[#94A3B8]" aria-hidden="true">/</span>
            <span className="text-[#2563EB] font-medium">{repoTarget.ref}</span>
          </span>

          <span
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border ${
              jobState?.status === 'failed'
                ? 'border-red-200 bg-red-50 text-red-700'
                : jobState?.status === 'pending' || jobState?.status === 'indexing'
                  ? 'border-blue-200 bg-blue-50 text-[#2563EB]'
                  : 'border-emerald-200 bg-emerald-50 text-emerald-700'
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                jobState?.status === 'failed'
                  ? 'bg-red-600'
                  : jobState?.status === 'pending' || jobState?.status === 'indexing'
                    ? 'bg-[#2563EB] animate-pulse'
                    : 'bg-emerald-500'
              }`}
            />
            <span>
              {jobState?.status === 'failed'
                ? 'Error'
                : jobState?.status === 'pending' || jobState?.status === 'indexing'
                  ? `Indexing · ${jobState.progress_pct}%`
                  : 'Ready'}
            </span>
          </span>
        </div>
      </header>

      {jobState?.status === 'failed' && jobState.error ? (
        <div className="relative z-10 flex-1 flex items-center justify-center py-4">
          <div className="w-full max-w-2xl">
            <PipelineErrorBanner
              error={jobState.error}
              variant="panel"
              onRetry={onRetryJob}
              onSwitchRepo={onOpenTargetModal}
              onDismiss={onDismissJobError}
            />
          </div>
        </div>
      ) : (
        /* Interactive Spatial Topology Canvas */
        <div
          onClick={() => setDrawerOpen(false)}
          className="relative z-10 flex-1 min-h-[420px] sm:min-h-[480px] w-full"
        >
          {/* Subtle Watermark */}
          <div
            aria-hidden="true"
            className="pointer-events-none select-none absolute inset-x-0 bottom-2 text-center font-sans font-light uppercase text-[10px] tracking-[0.36em] text-[#475569]/45"
          >
            Click any module node to inspect signatures and graph dependencies
          </div>

          {/* Crisp Silver-Slate & Cycle Connector Paths */}
          <svg
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className="absolute inset-0 w-full h-full pointer-events-none"
          >
            {SPATIAL_LINKS.map((link, idx) => {
              const source = spatialNodes.find((n) => n.id === link.from);
              const target = spatialNodes.find((n) => n.id === link.to);
              if (!source || !target) return null;

              const isRelated =
                activeHighlightId !== null &&
                (activeHighlightId === source.id || activeHighlightId === target.id);

              const midX = (source.x + target.x) / 2;
              const midY = (source.y + target.y) / 2 - 4;
              const pathD = `M ${source.x} ${source.y} Q ${midX} ${midY} ${target.x} ${target.y}`;

              const isCycle = link.kind === 'cycle';
              const strokeColor = isCycle
                ? '#DC2626'
                : isRelated
                  ? '#2563EB'
                  : 'rgba(51, 65, 85, 0.25)';

              return (
                <g key={`${link.from}-${link.to}`}>
                  <path
                    d={pathD}
                    fill="none"
                    stroke={strokeColor}
                    strokeWidth={isCycle || isRelated ? '0.42' : '0.24'}
                    strokeDasharray={isCycle ? '1.4 1.1' : undefined}
                    className={`transition-all duration-300 ${isCycle || isRelated ? 'bio-edge-pulse' : ''}`}
                  />

                  <circle
                    r="0.55"
                    fill={isCycle ? '#DC2626' : isRelated ? '#2563EB' : '#475569'}
                    opacity={isCycle || isRelated ? 0.95 : 0.45}
                  >
                    <animateMotion
                      dur={`${4.2 + idx * 0.5}s`}
                      repeatCount="indefinite"
                      path={pathD}
                    />
                  </circle>
                </g>
              );
            })}
          </svg>

          {/* Floating Frosted Glass Nodes */}
          {spatialNodes.map((node) => {
            const isSelected = drawerOpen && node.id === selectedNode.id;
            const isHovered = hoveredNodeId === node.id;
            const isActive = isSelected || isHovered;

            const statusDotClass =
              node.status === 'cycle'
                ? 'bg-red-600'
                : node.status === 'warning'
                  ? 'bg-amber-500'
                  : isActive
                    ? 'bg-[#2563EB]'
                    : 'bg-slate-400';

            return (
              <button
                key={node.id}
                type="button"
                onClick={(e) => handleNodeClick(e, node.id)}
                onMouseEnter={() => setHoveredNodeId(node.id)}
                onMouseLeave={() => setHoveredNodeId(null)}
                style={{ left: `${node.x}%`, top: `${node.y}%` }}
                className={`-translate-x-1/2 -translate-y-1/2 absolute px-5 py-3.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0B0F17] frosted-graph-node ${
                  isActive ? 'frosted-graph-node-active z-10' : ''
                }`}
              >
                <div className="flex items-center gap-2.5">
                  <span
                    className={`w-2 h-2 rounded-full shrink-0 ${statusDotClass}`}
                    aria-hidden="true"
                  />
                  <span className="font-sans font-medium uppercase text-xs tracking-[0.14em] text-[#0F172A] whitespace-nowrap">
                    {node.label}
                  </span>
                </div>
                <div className="mt-1.5 pl-4.5 font-mono text-[10px] text-[#475569] whitespace-nowrap tabular-nums">
                  {node.layer} · {node.symbols} sym
                </div>
              </button>
            );
          })}

          {/* Slide-Out Frosted Node Inspection Drawer */}
          <AnimatePresence>
            {drawerOpen && (
              <motion.aside
                key={selectedNode.id}
                onClick={(e) => e.stopPropagation()}
                initial={{ x: 32, opacity: 0, filter: 'blur(3px)' }}
                animate={{ x: 0, opacity: 1, filter: 'blur(0px)' }}
                exit={{ x: 32, opacity: 0, filter: 'blur(2px)' }}
                transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
                aria-label="Node inspection drawer"
                className="flex absolute inset-x-0 top-0 bottom-0 sm:inset-auto sm:top-0 sm:right-0 sm:bottom-0 sm:w-[368px] rounded-2xl bg-white/95 backdrop-blur-2xl border border-white shadow-[0_24px_56px_-16px_rgba(15,23,42,0.24)] p-7 flex-col justify-between overflow-y-auto z-30 text-[#0F172A]"
              >
                <div className="space-y-5">
                  <div className="flex items-start justify-between gap-3 pb-4 border-b border-slate-200">
                    <div className="min-w-0">
                      <div className="text-[9px] font-mono uppercase tracking-[0.2em] text-[#2563EB] font-semibold">
                        {selectedNode.layer}
                      </div>
                      <h3 className="mt-1.5 font-sans font-medium uppercase text-xl tracking-[0.14em] text-[#0F172A] truncate">
                        {selectedNode.label}
                      </h3>
                    </div>
                    <button
                      type="button"
                      onClick={() => setDrawerOpen(false)}
                      aria-label="Close node inspection drawer"
                      className="w-8 h-8 rounded-full bg-white border border-slate-200 hover:bg-slate-100 flex items-center justify-center text-[#0F172A] transition-colors shrink-0"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-3">
                      <div className="text-[9px] font-mono uppercase tracking-[0.14em] text-[#64748B]">
                        Symbol
                      </div>
                      <div className="mt-1 font-mono text-xs font-medium text-[#0F172A] truncate">
                        {selectedNode.symbolName}
                      </div>
                    </div>
                    <div className="rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-3">
                      <div className="text-[9px] font-mono uppercase tracking-[0.14em] text-[#64748B]">
                        Dependencies
                      </div>
                      <div className="mt-1 font-mono text-xs font-medium text-[#0F172A] tabular-nums">
                        {selectedDepStats.total} ({selectedDepStats.incoming} in ·{' '}
                        {selectedDepStats.outgoing} out)
                      </div>
                    </div>
                  </div>

                  <div className="rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-3">
                    <div className="text-[9px] font-mono uppercase tracking-[0.14em] text-[#64748B] mb-1">
                      File Path
                    </div>
                    <div className="flex items-center gap-2 font-mono text-[11px] text-[#0F172A] truncate">
                      <FileCode2 className="w-3.5 h-3.5 text-[#2563EB] shrink-0" />
                      <span className="truncate">{selectedNode.filePath}</span>
                    </div>
                  </div>

                  <div className="rounded-xl bg-[#0F172A] border border-slate-800 px-3.5 py-3 space-y-2 text-slate-200">
                    <div className="flex items-center justify-between text-[9px] text-slate-400">
                      <span className="inline-flex items-center gap-1.5 font-mono uppercase tracking-[0.14em]">
                        <Code2 className="w-3 h-3 text-sky-400" />
                        <span>Signatures</span>
                      </span>
                      <span className="font-mono tabular-nums">{selectedNode.symbols} AST</span>
                    </div>
                    <div className="space-y-1.5">
                      {selectedNode.signatures.map((sig) => (
                        <div
                          key={sig}
                          className="font-mono text-[10px] leading-relaxed text-slate-100 bg-[#0B1220] border border-slate-700/80 rounded-lg px-2.5 py-1.5 break-all"
                        >
                          {sig}
                        </div>
                      ))}
                    </div>
                  </div>

                  <p className="text-xs text-[#334155] leading-relaxed">
                    {selectedNode.summary}
                  </p>
                </div>

                <div className="pt-5 mt-5 border-t border-slate-200 grid grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={() => onInspectGraphNode(selectedNode.graphNodeId)}
                    className="hud-pill-btn py-2.5 px-3 text-[10px] font-mono uppercase tracking-[0.12em] inline-flex items-center justify-center gap-1.5"
                  >
                    <Network className="w-3.5 h-3.5 text-[#2563EB]" />
                    <span>Inspect ({readyStages}/{stages.length})</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onNavigate('assistant')}
                    className="metallic-cta py-2.5 px-3 text-[10px] font-mono uppercase tracking-[0.12em] inline-flex items-center justify-center gap-1.5"
                  >
                    <MessageSquareCode className="w-3.5 h-3.5" />
                    <span>Ask AI</span>
                  </button>
                </div>
              </motion.aside>
            )}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
};
