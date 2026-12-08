import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Edge,
  MiniMap,
  Node,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
} from '@xyflow/react';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpLeft,
  Check,
  CheckCircle2,
  ChevronDown,
  GitCommitHorizontal,
  Info,
  Loader2,
  Maximize2,
  MessageSquareCode,
  RotateCcw,
  Search,
  SlidersHorizontal,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { BackendGraphResponse, RepoLensApiService } from '../../services/api';
import {
  ArchEdgeMeta,
  ArchNodeCategory,
  ArchNodeData,
  GraphEdgeConfidence,
  GraphEdgeType,
  RepositoryInfo,
} from '../../types/repolens';
import { TopologyBackdrop } from '../TopologyBackdrop';
import { ArchitectureEdge } from './ArchitectureEdge';
import { ArchitectureNode } from './ArchitectureNode';

interface ArchitectureExplorerViewProps {
  activeRepo: RepositoryInfo;
  apiBaseUrl: string;
  isAnalyzing?: boolean;
  closeInspectorSignal?: number;
  openInspectorSignal?: number;
  onOpenTargetModal?: () => void;
  initialFocusNodeId?: string | null;
  onClearInitialFocus?: () => void;
  onAskAssistantAboutNode: (nodeLabel: string, filePath: string) => void;
}

const NODE_TYPES = {
  architectureNode: ArchitectureNode,
};

const EDGE_TYPES = {
  architectureEdge: ArchitectureEdge,
};

type CategoryFilter = 'all' | 'directory' | 'file' | 'class' | 'function' | 'external';

const FILTER_OPTIONS: { id: CategoryFilter; label: string }[] = [
  { id: 'all', label: 'All Nodes' },
  { id: 'function', label: 'Functions' },
  { id: 'class', label: 'Classes' },
  { id: 'directory', label: 'Directories' },
  { id: 'file', label: 'Files' },
  { id: 'external', label: 'Imports / Deps' },
];

function matchesCategoryFilter(category: ArchNodeCategory, filter: CategoryFilter): boolean {
  if (filter === 'all') return true;
  if (filter === 'external') return category === 'import' || category === 'dependency';
  return category === filter;
}

function collectReachable(
  startId: string,
  edges: Edge<ArchEdgeMeta>[],
  direction: 'upstream' | 'downstream'
): Set<string> {
  const visited = new Set<string>();
  const queue = [startId];

  while (queue.length > 0) {
    const current = queue.shift()!;
    for (const edge of edges) {
      const next =
        direction === 'upstream'
          ? edge.target === current
            ? edge.source
            : null
          : edge.source === current
            ? edge.target
            : null;
      if (next && next !== startId && !visited.has(next)) {
        visited.add(next);
        queue.push(next);
      }
    }
  }
  return visited;
}

function mapBackendGraph(graph: BackendGraphResponse): {
  nodes: Node<ArchNodeData>[];
  edges: Edge<ArchEdgeMeta>[];
} {
  const nodes = graph.nodes.map((node): Node<ArchNodeData> => {
    const rawKind = node.data.symbol_type || 'file';
    const category: ArchNodeCategory =
      rawKind === 'class'
        ? 'class'
        : rawKind === 'function' || rawKind === 'method'
          ? 'function'
          : rawKind === 'import'
            ? 'import'
            : rawKind === 'dependency'
              ? 'dependency'
              : 'file';
    const start = node.data.start_line;
    const end = node.data.end_line;
    return {
      id: node.id,
      type: 'architectureNode',
      position: node.position,
      data: {
        label: node.data.label || node.data.symbol_name || node.id,
        category,
        filePath: node.data.file_path || '',
        lineRange: start ? `${start}-${end || start}` : undefined,
        health: 'healthy',
        summary: node.data.qualified_name || node.data.file_path || node.id,
        metrics: {
          fanIn: node.data.in_degree || 0,
          fanOut: node.data.out_degree || 0,
        },
      },
    };
  });
  const edges = graph.edges.map((edge): Edge<ArchEdgeMeta> => {
    const rawType = edge.data?.relationship_type || edge.label || 'references';
    const edgeType: GraphEdgeType =
      rawType === 'imports' ||
      rawType === 'calls' ||
      rawType === 'inherits' ||
      rawType === 'contains' ||
      rawType === 'references'
        ? rawType
        : rawType === 'defines'
          ? 'contains'
          : 'references';
    const rawConfidence = edge.data?.confidence;
    const confidence: GraphEdgeConfidence =
      rawConfidence === 'ambiguous' || rawConfidence === 'unresolved'
        ? rawConfidence
        : 'resolved';
    return {
      id: edge.id,
      source: edge.source,
      target: edge.target,
      type: 'architectureEdge',
      label: rawType,
      data: {
        relationship: edgeType,
        edgeType,
        confidence,
        health: 'healthy',
      },
    };
  });
  return { nodes, edges };
}

function getConfidenceBadgeStyle(confidence: GraphEdgeConfidence): string {
  if (confidence === 'resolved') return 'bg-emerald-50 text-emerald-700 border-emerald-200';
  if (confidence === 'ambiguous') return 'bg-amber-50 text-amber-800 border-amber-200';
  return 'bg-red-50 text-red-700 border-red-200';
}

function resolveEdgeAttributes(data?: Partial<ArchEdgeMeta>): {
  edgeType: GraphEdgeType;
  confidence: GraphEdgeConfidence;
} {
  const rawType = data?.edgeType || data?.relationship || 'references';
  const edgeType: GraphEdgeType =
    rawType === 'imports' ||
    rawType === 'calls' ||
    rawType === 'inherits' ||
    rawType === 'contains' ||
    rawType === 'references'
      ? rawType
      : rawType === 'defines'
        ? 'contains'
        : 'references';
  const confidence: GraphEdgeConfidence =
    data?.confidence || (edgeType === 'calls' ? 'ambiguous' : 'resolved');
  return { edgeType, confidence };
}

const ArchitectureCanvasInner: React.FC<ArchitectureExplorerViewProps> = ({
  activeRepo,
  apiBaseUrl,
  isAnalyzing = false,
  closeInspectorSignal = 0,
  openInspectorSignal = 0,
  initialFocusNodeId,
  onClearInitialFocus,
  onAskAssistantAboutNode,
}) => {
  const { zoomIn, zoomOut, fitView, setCenter } = useReactFlow();
  const [nodes, setNodes, onNodesChange] = useNodesState<Node<ArchNodeData>>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge<ArchEdgeMeta>>([]);
  const [isLoadingGraph, setIsLoadingGraph] = useState(false);
  const [graphError, setGraphError] = useState<string | null>(null);

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<CategoryFilter>('all');
  const [isCategoryMenuOpen, setIsCategoryMenuOpen] = useState(false);
  const [isControlsMenuOpen, setIsControlsMenuOpen] = useState(false);
  const [highlightUpstream, setHighlightUpstream] = useState(true);
  const [highlightDownstream, setHighlightDownstream] = useState(true);

  const categoryMenuRef = useRef<HTMLDivElement>(null);
  const controlsMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let isCurrent = true;
    setIsLoadingGraph(true);
    setGraphError(null);
    setNodes([]);
    setEdges([]);
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
    RepoLensApiService.fetchRepositoryGraph(activeRepo.id, apiBaseUrl)
      .then((response) => {
        if (!isCurrent) return;
        const graph = mapBackendGraph(response);
        setNodes(graph.nodes);
        setEdges(graph.edges);
      })
      .catch((error: unknown) => {
        if (!isCurrent) return;
        setGraphError(error instanceof Error ? error.message : 'Architecture graph could not be loaded.');
      })
      .finally(() => {
        if (isCurrent) setIsLoadingGraph(false);
      });
    return () => {
      isCurrent = false;
    };
  }, [activeRepo.id, apiBaseUrl, setEdges, setNodes]);

  useEffect(() => {
    const handlePointerDown = (e: MouseEvent) => {
      const target = e.target as globalThis.Node | null;
      if (categoryMenuRef.current && !categoryMenuRef.current.contains(target)) {
        setIsCategoryMenuOpen(false);
      }
      if (controlsMenuRef.current && !controlsMenuRef.current.contains(target)) {
        setIsControlsMenuOpen(false);
      }
    };
    window.addEventListener('mousedown', handlePointerDown);
    return () => window.removeEventListener('mousedown', handlePointerDown);
  }, []);

  useEffect(() => {
    if (closeInspectorSignal === 0) return;
    setIsCategoryMenuOpen(false);
    setIsControlsMenuOpen(false);
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
  }, [closeInspectorSignal]);

  useEffect(() => {
    if (openInspectorSignal === 0) return;
    setSelectedEdgeId(null);
    setSelectedNodeId((prev) => prev || nodes[0]?.id || null);
  }, [openInspectorSignal, nodes]);

  useEffect(() => {
    if (nodes.length === 0) return;
    const timer = window.setTimeout(() => fitView({ padding: 0.18, duration: 350 }), 50);
    return () => window.clearTimeout(timer);
  }, [nodes.length, fitView]);

  const focusNodeById = useCallback(
    (nodeId: string) => {
      setSelectedEdgeId(null);
      setSelectedNodeId(nodeId);
      const target = nodes.find((n) => n.id === nodeId);
      if (target) {
        setCenter(target.position.x + 110, target.position.y + 45, {
          zoom: 1.05,
          duration: 500,
        });
      }
    },
    [nodes, setCenter]
  );

  useEffect(() => {
    if (initialFocusNodeId) {
      const exists = nodes.some((n) => n.id === initialFocusNodeId);
      if (exists) {
        focusNodeById(initialFocusNodeId);
      }
      onClearInitialFocus?.();
    }
  }, [initialFocusNodeId, nodes, focusNodeById, onClearInitialFocus]);

  const { upstreamSet, downstreamSet } = useMemo(() => {
    if (!selectedNodeId) {
      return { upstreamSet: new Set<string>(), downstreamSet: new Set<string>() };
    }
    return {
      upstreamSet: highlightUpstream
        ? collectReachable(selectedNodeId, edges, 'upstream')
        : new Set<string>(),
      downstreamSet: highlightDownstream
        ? collectReachable(selectedNodeId, edges, 'downstream')
        : new Set<string>(),
    };
  }, [selectedNodeId, edges, highlightUpstream, highlightDownstream]);

  const selectedEdge = useMemo(
    () => edges.find((e) => e.id === selectedEdgeId) || null,
    [edges, selectedEdgeId]
  );

  const decoratedNodes = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const hasFilter = query.length > 0 || categoryFilter !== 'all';
    const hasDependencyFocus =
      selectedNodeId !== null && (highlightUpstream || highlightDownstream);

    return nodes.map((node) => {
      const matchesSearch =
        !query ||
        node.data.label.toLowerCase().includes(query) ||
        node.data.filePath.toLowerCase().includes(query) ||
        node.data.summary.toLowerCase().includes(query);
      const matchesType = matchesCategoryFilter(node.data.category, categoryFilter);

      let highlightRole: ArchNodeData['highlightRole'] = 'none';
      if (node.id === selectedNodeId) {
        highlightRole = 'selected';
      } else if (upstreamSet.has(node.id)) {
        highlightRole = 'upstream';
      } else if (downstreamSet.has(node.id)) {
        highlightRole = 'downstream';
      }

      const isEdgeEndpoint =
        selectedEdge !== null &&
        (selectedEdge.source === node.id || selectedEdge.target === node.id);

      const isDimmedByFilter = hasFilter && !(matchesSearch && matchesType);
      const isDimmedByFocus =
        !hasFilter &&
        hasDependencyFocus &&
        highlightRole === 'none' &&
        (upstreamSet.size > 0 || downstreamSet.size > 0);
      const isDimmedByEdge = selectedEdge !== null && !isEdgeEndpoint;

      return {
        ...node,
        selected: node.id === selectedNodeId || isEdgeEndpoint,
        data: {
          ...node.data,
          isSelected: node.id === selectedNodeId || isEdgeEndpoint,
          highlightRole,
          isDimmed: isDimmedByFilter || isDimmedByFocus || isDimmedByEdge,
        },
      };
    });
  }, [
    nodes,
    searchQuery,
    categoryFilter,
    selectedNodeId,
    selectedEdge,
    highlightUpstream,
    highlightDownstream,
    upstreamSet,
    downstreamSet,
  ]);

  const decoratedEdges: Edge<ArchEdgeMeta>[] = useMemo(() => {
    const activeSet = new Set<string>();
    if (selectedNodeId) activeSet.add(selectedNodeId);
    upstreamSet.forEach((id) => activeSet.add(id));
    downstreamSet.forEach((id) => activeSet.add(id));

    const hasFocus = selectedNodeId !== null && (highlightUpstream || highlightDownstream);

    return edges.map((edge) => {
      const touchesFocus =
        hasFocus &&
        (edge.source === selectedNodeId ||
          edge.target === selectedNodeId ||
          (activeSet.has(edge.source) && activeSet.has(edge.target)));

      const isEdgeSelected = edge.id === selectedEdgeId;

      const baseData: ArchEdgeMeta = edge.data ?? {
        relationship: 'references',
        edgeType: 'references',
        confidence: 'resolved',
        health: 'healthy',
      };

      return {
        ...edge,
        data: {
          ...baseData,
          isHighlighted: touchesFocus || isEdgeSelected,
          isDimmed:
            (selectedEdgeId !== null && !isEdgeSelected) ||
            (hasFocus && !touchesFocus && activeSet.size > 1),
        },
      };
    });
  }, [
    edges,
    selectedNodeId,
    selectedEdgeId,
    upstreamSet,
    downstreamSet,
    highlightUpstream,
    highlightDownstream,
  ]);

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) || null,
    [nodes, selectedNodeId]
  );

  const selectedEdgeNodes = useMemo(() => {
    if (!selectedEdge) return null;
    const sourceNode = nodes.find((n) => n.id === selectedEdge.source) || null;
    const targetNode = nodes.find((n) => n.id === selectedEdge.target) || null;
    return { sourceNode, targetNode, attrs: resolveEdgeAttributes(selectedEdge.data) };
  }, [selectedEdge, nodes]);

  const incomingConnections = useMemo(() => {
    if (!selectedNodeId) return [];
    return edges
      .filter((e) => e.target === selectedNodeId)
      .map((e) => ({
        edge: e,
        node: nodes.find((n) => n.id === e.source),
        attrs: resolveEdgeAttributes(e.data),
      }))
      .filter((item) => Boolean(item.node));
  }, [selectedNodeId, edges, nodes]);

  const outgoingConnections = useMemo(() => {
    if (!selectedNodeId) return [];
    return edges
      .filter((e) => e.source === selectedNodeId)
      .map((e) => ({
        edge: e,
        node: nodes.find((n) => n.id === e.target),
        attrs: resolveEdgeAttributes(e.data),
      }))
      .filter((item) => Boolean(item.node));
  }, [selectedNodeId, edges, nodes]);

  const handleResetGraph = () => {
    setSearchQuery('');
    setCategoryFilter('all');
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
    setHighlightUpstream(true);
    setHighlightDownstream(true);
    setIsControlsMenuOpen(false);
    setIsCategoryMenuOpen(false);
    window.setTimeout(() => fitView({ padding: 0.18, duration: 400 }), 50);
  };

  const activeCategoryLabel =
    FILTER_OPTIONS.find((opt) => opt.id === categoryFilter)?.label ?? 'All Nodes';

  const visibleNodeCount = useMemo(
    () => decoratedNodes.filter((n) => !n.data.isDimmed).length,
    [decoratedNodes]
  );

  return (
    <div className="spatial-stage relative flex-1 h-full min-h-[560px] sm:min-h-[640px] overflow-hidden">
      <TopologyBackdrop variant="explorer" />

      {/* Minimal Floating Top Controls Overlay */}
      <div className="absolute inset-x-4 top-4 z-20 flex items-center justify-between gap-3 pointer-events-none">
        <div className="pointer-events-auto flex flex-wrap items-center gap-2.5 min-w-0 max-w-full">
          {/* Primary Search Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const q = searchQuery.trim().toLowerCase();
              if (!q) {
                fitView({ padding: 0.18, duration: 350 });
                return;
              }
              const match = nodes.find(
                (n) =>
                  n.data.label.toLowerCase().includes(q) ||
                  n.data.filePath.toLowerCase().includes(q) ||
                  n.data.summary.toLowerCase().includes(q)
              );
              if (match) focusNodeById(match.id);
            }}
            className="relative w-52 sm:w-64"
          >
            <Search className="w-3.5 h-3.5 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search nodes, files, symbols…"
              aria-label="Search architecture nodes"
              className="w-full h-10 pl-9 pr-8 rounded-full bg-white/85 backdrop-blur-xl border border-white/95 shadow-sm text-xs text-[#0F172A] placeholder:text-[#64748B] focus:outline-none focus:border-[#0B0F17] transition-colors"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                aria-label="Clear search"
                className="absolute right-3 top-1/2 -translate-y-1/2 text-[#64748B] hover:text-[#0F172A]"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </form>

          {/* Single Symbol Kind Filter Dropdown */}
          <div ref={categoryMenuRef} className="relative">
            <button
              type="button"
              onClick={() => {
                setIsCategoryMenuOpen((prev) => !prev);
                setIsControlsMenuOpen(false);
              }}
              aria-haspopup="listbox"
              aria-expanded={isCategoryMenuOpen}
              aria-label="Filter by node category"
              className={`h-10 px-4 rounded-full border text-[10px] font-mono uppercase tracking-[0.14em] inline-flex items-center gap-2 transition-colors whitespace-nowrap shadow-sm ${
                isCategoryMenuOpen || categoryFilter !== 'all'
                  ? 'border-[#0B0F17] bg-[#0B0F17] text-white'
                  : 'border-white/95 bg-white/85 backdrop-blur-xl text-[#0F172A] hover:bg-white'
              }`}
            >
              <span>{activeCategoryLabel}</span>
              <ChevronDown
                className={`w-3.5 h-3.5 transition-transform duration-200 ${
                  isCategoryMenuOpen ? 'rotate-180' : ''
                }`}
              />
            </button>

            {isCategoryMenuOpen && (
              <div
                role="listbox"
                aria-label="Node category filter options"
                className="absolute left-0 top-12 w-52 rounded-2xl bg-white/95 backdrop-blur-2xl border border-white shadow-[0_20px_50px_-14px_rgba(15,23,42,0.22)] p-1.5 z-40 space-y-0.5"
              >
                {FILTER_OPTIONS.map((opt) => {
                  const active = categoryFilter === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      role="option"
                      aria-selected={active}
                      onClick={() => {
                        setCategoryFilter(opt.id);
                        setIsCategoryMenuOpen(false);
                      }}
                      className={`w-full px-3 py-2 rounded-xl text-left text-xs flex items-center justify-between gap-2 transition-colors ${
                        active
                          ? 'bg-[#0B0F17] text-white'
                          : 'text-[#0F172A] hover:bg-slate-100'
                      }`}
                    >
                      <span>{opt.label}</span>
                      {active && <Check className="w-3.5 h-3.5 text-white shrink-0" />}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {isAnalyzing && (
            <Loader2
              className="w-4 h-4 text-[#2563EB] animate-spin shrink-0"
              aria-label="Scanning repository"
            />
          )}
        </div>

        {/* Consolidated Top-Right Graph Controls Button */}
        <div ref={controlsMenuRef} className="pointer-events-auto relative shrink-0">
          <button
            type="button"
            onClick={() => {
              setIsControlsMenuOpen((prev) => !prev);
              setIsCategoryMenuOpen(false);
            }}
            aria-label="Graph controls and view options"
            aria-expanded={isControlsMenuOpen}
            aria-haspopup="menu"
            title="Graph controls"
            className={`w-10 h-10 rounded-full border flex items-center justify-center transition-colors shadow-sm ${
              isControlsMenuOpen
                ? 'border-[#0B0F17] bg-[#0B0F17] text-white'
                : 'border-white/95 bg-white/85 backdrop-blur-xl text-[#0F172A] hover:bg-white'
            }`}
          >
            <SlidersHorizontal className="w-4 h-4" />
          </button>

          {isControlsMenuOpen && (
            <div
              role="menu"
              aria-label="Architecture graph controls"
              className="absolute right-0 top-12 w-64 rounded-2xl bg-white/95 backdrop-blur-2xl border border-white shadow-[0_20px_50px_-14px_rgba(15,23,42,0.22)] p-2 z-40 space-y-1 text-[#0F172A]"
            >
              <div className="px-3 py-1 text-[9px] font-mono uppercase tracking-[0.18em] text-[#64748B]">
                Dependency Trace
              </div>
              <button
                type="button"
                role="menuitemcheckbox"
                aria-checked={highlightUpstream}
                onClick={() => setHighlightUpstream((v) => !v)}
                className="w-full px-3 py-2 rounded-xl hover:bg-slate-100 text-left text-xs text-[#0F172A] flex items-center justify-between gap-2 transition-colors"
              >
                <span className="inline-flex items-center gap-2">
                  <ArrowUpLeft className="w-3.5 h-3.5 text-[#2563EB]" />
                  <span>Highlight Upstream</span>
                </span>
                {highlightUpstream && <Check className="w-3.5 h-3.5 text-[#2563EB]" />}
              </button>

              <button
                type="button"
                role="menuitemcheckbox"
                aria-checked={highlightDownstream}
                onClick={() => setHighlightDownstream((v) => !v)}
                className="w-full px-3 py-2 rounded-xl hover:bg-slate-100 text-left text-xs text-[#0F172A] flex items-center justify-between gap-2 transition-colors"
              >
                <span className="inline-flex items-center gap-2">
                  <ArrowDownRight className="w-3.5 h-3.5 text-[#2563EB]" />
                  <span>Highlight Downstream</span>
                </span>
                {highlightDownstream && <Check className="w-3.5 h-3.5 text-[#2563EB]" />}
              </button>

              <div className="my-1 border-t border-slate-200" />
              <div className="px-3 py-1 text-[9px] font-mono uppercase tracking-[0.18em] text-[#64748B]">
                Viewport
              </div>

              <div className="grid grid-cols-3 gap-1.5 px-1 py-1">
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => zoomIn({ duration: 250 })}
                  aria-label="Zoom in"
                  title="Zoom in"
                  className="h-9 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 flex items-center justify-center text-[#0F172A] transition-colors"
                >
                  <ZoomIn className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => zoomOut({ duration: 250 })}
                  aria-label="Zoom out"
                  title="Zoom out"
                  className="h-9 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 flex items-center justify-center text-[#0F172A] transition-colors"
                >
                  <ZoomOut className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    fitView({ padding: 0.18, duration: 350 });
                    setIsControlsMenuOpen(false);
                  }}
                  aria-label="Fit view"
                  title="Fit view"
                  className="h-9 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 flex items-center justify-center text-[#0F172A] transition-colors"
                >
                  <Maximize2 className="w-4 h-4" />
                </button>
              </div>

              <button
                type="button"
                role="menuitem"
                onClick={handleResetGraph}
                className="w-full px-3 py-2 rounded-xl hover:bg-slate-100 text-left text-xs text-[#0F172A] inline-flex items-center gap-2 transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5 text-[#475569]" />
                <span>Reset Graph</span>
              </button>
            </div>
          )}
        </div>
      </div>

      <ReactFlow
        nodes={decoratedNodes}
        edges={decoratedEdges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        nodeTypes={NODE_TYPES}
        edgeTypes={EDGE_TYPES}
        onNodeClick={(_, node) => {
          setIsCategoryMenuOpen(false);
          setIsControlsMenuOpen(false);
          setSelectedEdgeId(null);
          setSelectedNodeId(node.id);
        }}
        onEdgeClick={(_, edge) => {
          setIsCategoryMenuOpen(false);
          setIsControlsMenuOpen(false);
          setSelectedNodeId(null);
          setSelectedEdgeId(edge.id);
        }}
        onPaneClick={() => {
          setIsCategoryMenuOpen(false);
          setIsControlsMenuOpen(false);
          setSelectedNodeId(null);
          setSelectedEdgeId(null);
        }}
        fitView
        fitViewOptions={{ padding: 0.18 }}
        minZoom={0.35}
        maxZoom={1.75}
        proOptions={{ hideAttribution: true }}
      >
        <MiniMap
          position="bottom-left"
          style={{ width: 152, height: 96 }}
          nodeColor={(n) => {
            const d = n.data as ArchNodeData;
            if (d.health === 'issue') return '#DC2626';
            if (d.isSelected) return '#2563EB';
            return '#64748B';
          }}
          maskColor="rgba(220, 229, 240, 0.72)"
          className="!hidden sm:!block"
        />
        <Panel position="bottom-left" className="!m-4 !mb-[118px] hidden sm:block pointer-events-none">
          <div className="px-3 py-1 rounded-full bg-white/75 backdrop-blur-md border border-white/90 text-[#475569] text-[10px] font-mono tabular-nums">
            {visibleNodeCount}/{nodes.length} nodes · {edges.length} edges
          </div>
        </Panel>
        <Panel position="bottom-right" className="!m-4 pointer-events-none max-w-md">
          <div className="px-2.5 py-1 rounded-full bg-white/60 backdrop-blur-sm text-[11px] text-[#475569] inline-flex items-center gap-1.5">
            <Info className="w-3 h-3 text-[#2563EB] shrink-0" />
            <span>Backend relationship confidence · Click nodes or edges to inspect</span>
          </div>
        </Panel>
      </ReactFlow>
      {(isLoadingGraph || graphError || nodes.length === 0) && (
        <div className="absolute inset-0 z-10 flex items-center justify-center p-6 pointer-events-none">
          <div
            role={graphError ? 'alert' : 'status'}
            className="max-w-md rounded-2xl bg-white/90 backdrop-blur-xl border border-white shadow-lg px-6 py-5 text-center text-sm text-[#334155]"
          >
            {isLoadingGraph
              ? 'Loading architecture graph from the backend…'
              : graphError
                ? `Architecture graph unavailable: ${graphError}`
                : 'No graph nodes were returned for this repository.'}
          </div>
        </div>
      )}

      {/* Frosted Node Inspector */}
      {selectedNode && (
        <aside className="absolute inset-x-3 top-16 bottom-3 sm:inset-auto sm:top-16 sm:right-4 sm:bottom-14 sm:w-[376px] rounded-2xl bg-white/94 backdrop-blur-2xl border border-white shadow-[0_24px_54px_-16px_rgba(15,23,42,0.24)] p-6 flex flex-col justify-between overflow-y-auto z-30 text-[#0F172A]">
          <div className="space-y-4">
            <div className="flex items-start justify-between gap-3 pb-3.5 border-b border-slate-200">
              <div className="min-w-0">
                <div className="text-[9px] font-mono uppercase tracking-[0.18em] text-[#2563EB] font-semibold">
                  {selectedNode.data.category} Node
                </div>
                <div className="mt-1 font-mono text-base font-medium text-[#0F172A] break-all">
                  {selectedNode.data.label}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedNodeId(null)}
                aria-label="Close node inspector"
                className="w-8 h-8 rounded-full border border-slate-200 bg-white text-[#0F172A] hover:bg-slate-100 flex items-center justify-center shrink-0 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="flex items-center justify-between text-xs">
              <span className="text-[#64748B] font-mono uppercase tracking-[0.14em] text-[10px]">
                Status
              </span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full font-mono uppercase tracking-[0.12em] text-[10px] px-2.5 py-0.5 border ${
                  selectedNode.data.health === 'issue'
                    ? 'border-red-200 bg-red-50 text-red-700'
                    : selectedNode.data.health === 'warning'
                      ? 'border-amber-200 bg-amber-50 text-amber-800'
                      : 'border-emerald-200 bg-emerald-50 text-emerald-700'
                }`}
              >
                {selectedNode.data.health === 'healthy' ? (
                  <CheckCircle2 className="w-3 h-3" />
                ) : (
                  <AlertTriangle className="w-3 h-3" />
                )}
                <span>
                  {selectedNode.data.health === 'issue'
                    ? 'Cycle Risk'
                    : selectedNode.data.health === 'warning'
                      ? 'High Coupling'
                      : 'Healthy'}
                </span>
              </span>
            </div>

            <div className="space-y-2 text-xs border-t border-slate-200 pt-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[#64748B]">File Path</span>
                <span className="font-mono text-[#0F172A] truncate max-w-[205px]">
                  {selectedNode.data.filePath}
                </span>
              </div>
              {selectedNode.data.lineRange && (
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[#64748B]">Lines</span>
                  <span className="font-mono text-[#0F172A] tabular-nums">
                    {selectedNode.data.lineRange}
                  </span>
                </div>
              )}
              {selectedNode.data.metrics && (
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[#64748B]">Dependencies</span>
                  <span className="font-mono text-[#0F172A] tabular-nums">
                    {incomingConnections.length} in · {outgoingConnections.length} out
                  </span>
                </div>
              )}
            </div>

            <div className="pt-3 border-t border-slate-200">
              <div className="text-[9px] font-mono uppercase tracking-[0.18em] text-[#64748B] mb-1.5">
                Architectural Role
              </div>
              <p className="text-xs text-[#334155] leading-relaxed">
                {selectedNode.data.summary}
              </p>
            </div>

            <div className="pt-3 border-t border-slate-200">
              <div className="text-[9px] font-mono uppercase tracking-[0.18em] text-[#64748B] mb-2">
                Incoming Edges ({incomingConnections.length})
              </div>
              {incomingConnections.length === 0 ? (
                <p className="text-[11px] text-[#64748B]">No incoming edges.</p>
              ) : (
                <div className="space-y-2">
                  {incomingConnections.map(({ edge, node, attrs }) => (
                    <div
                      key={edge.id}
                      className="rounded-xl bg-slate-50 border border-slate-200 p-2.5 space-y-1.5"
                    >
                      <button
                        type="button"
                        onClick={() => node && focusNodeById(node.id)}
                        className="w-full text-left font-mono text-[11px] font-medium text-[#0F172A] hover:text-[#2563EB] truncate transition-colors"
                      >
                        {node?.data.label}
                      </button>
                      <div className="flex items-center justify-between gap-2">
                        <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 font-mono text-[9px] uppercase tracking-[0.12em] text-[#475569]">
                          {attrs.edgeType}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-full border font-mono text-[9px] uppercase tracking-[0.12em] ${getConfidenceBadgeStyle(
                            attrs.confidence
                          )}`}
                        >
                          {attrs.confidence}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="pt-3 border-t border-slate-200">
              <div className="text-[9px] font-mono uppercase tracking-[0.18em] text-[#64748B] mb-2">
                Outgoing Edges ({outgoingConnections.length})
              </div>
              {outgoingConnections.length === 0 ? (
                <p className="text-[11px] text-[#64748B]">No outgoing edges.</p>
              ) : (
                <div className="space-y-2">
                  {outgoingConnections.map(({ edge, node, attrs }) => (
                    <div
                      key={edge.id}
                      className="rounded-xl bg-slate-50 border border-slate-200 p-2.5 space-y-1.5"
                    >
                      <button
                        type="button"
                        onClick={() => node && focusNodeById(node.id)}
                        className="w-full text-left font-mono text-[11px] font-medium text-[#0F172A] hover:text-[#2563EB] truncate transition-colors"
                      >
                        {node?.data.label}
                      </button>
                      <div className="flex items-center justify-between gap-2">
                        <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 font-mono text-[9px] uppercase tracking-[0.12em] text-[#475569]">
                          {attrs.edgeType}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-full border font-mono text-[9px] uppercase tracking-[0.12em] ${getConfidenceBadgeStyle(
                            attrs.confidence
                          )}`}
                        >
                          {attrs.confidence}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="pt-4 mt-5 border-t border-slate-200">
            <button
              type="button"
              onClick={() =>
                onAskAssistantAboutNode(selectedNode.data.label, selectedNode.data.filePath)
              }
              className="w-full metallic-cta px-4 py-3 text-[10px] font-mono uppercase tracking-[0.16em] inline-flex items-center justify-center gap-2"
            >
              <MessageSquareCode className="w-3.5 h-3.5" />
              <span>Ask Assistant About Symbol</span>
            </button>
          </div>
        </aside>
      )}

      {/* Frosted Edge Inspector */}
      {selectedEdge && selectedEdgeNodes && (
        <aside className="absolute inset-x-3 top-16 bottom-3 sm:inset-auto sm:top-16 sm:right-4 sm:bottom-14 sm:w-[360px] rounded-2xl bg-white/94 backdrop-blur-2xl border border-white shadow-[0_24px_54px_-16px_rgba(15,23,42,0.24)] p-6 flex flex-col justify-between overflow-y-auto z-30 text-[#0F172A]">
          <div className="space-y-4">
            <div className="flex items-start justify-between gap-3 pb-3.5 border-b border-slate-200">
              <div className="min-w-0">
                <div className="text-[9px] font-mono uppercase tracking-[0.18em] text-[#2563EB] font-semibold">
                  Dependency Edge Inspector
                </div>
                <div className="mt-1 font-mono text-sm font-medium text-[#0F172A] flex items-center gap-2">
                  <GitCommitHorizontal className="w-4 h-4 text-[#2563EB] shrink-0" />
                  <span className="truncate">{selectedEdge.id}</span>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedEdgeId(null)}
                aria-label="Close edge inspector"
                className="w-8 h-8 rounded-full border border-slate-200 bg-white text-[#0F172A] hover:bg-slate-100 flex items-center justify-center shrink-0 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                <div className="text-[9px] font-mono uppercase tracking-[0.14em] text-[#64748B]">
                  Edge Type
                </div>
                <div className="mt-1.5 inline-block px-2.5 py-0.5 rounded-full bg-white border border-slate-200 font-mono text-[10px] uppercase tracking-[0.12em] text-[#0F172A]">
                  {selectedEdgeNodes.attrs.edgeType}
                </div>
              </div>
              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                <div className="text-[9px] font-mono uppercase tracking-[0.14em] text-[#64748B]">
                  Confidence
                </div>
                <div
                  className={`mt-1.5 inline-block px-2.5 py-0.5 rounded-full border font-mono text-[10px] uppercase tracking-[0.12em] ${getConfidenceBadgeStyle(
                    selectedEdgeNodes.attrs.confidence
                  )}`}
                >
                  {selectedEdgeNodes.attrs.confidence}
                </div>
              </div>
            </div>

            <div className="space-y-2 border-t border-slate-200 pt-3">
              <div className="text-[9px] font-mono uppercase tracking-[0.18em] text-[#64748B]">
                Source → Target
              </div>
              <button
                type="button"
                onClick={() =>
                  selectedEdgeNodes.sourceNode && focusNodeById(selectedEdgeNodes.sourceNode.id)
                }
                className="w-full text-left px-3 py-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 font-mono text-xs text-[#0F172A] transition-colors"
              >
                From: {selectedEdgeNodes.sourceNode?.data.label || selectedEdge.source}
              </button>
              <button
                type="button"
                onClick={() =>
                  selectedEdgeNodes.targetNode && focusNodeById(selectedEdgeNodes.targetNode.id)
                }
                className="w-full text-left px-3 py-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 font-mono text-xs text-[#0F172A] transition-colors"
              >
                To: {selectedEdgeNodes.targetNode?.data.label || selectedEdge.target}
              </button>
            </div>

            <div className="pt-3 border-t border-slate-200 space-y-2">
              <p className="text-xs text-[#334155] leading-relaxed">
                {selectedEdge.data?.note ||
                  `Directed ${selectedEdgeNodes.attrs.edgeType} relationship extracted by Tree-sitter & NetworkX static analysis.`}
              </p>
              {selectedEdgeNodes.attrs.edgeType === 'calls' && (
                <div className="p-3 rounded-xl bg-blue-50/70 border border-blue-200 text-[11px] text-[#0F172A]">
                  Note: Call edges and test linkages are algorithmically inferred approximations.
                </div>
              )}
            </div>
          </div>

          <div className="pt-4 mt-5 border-t border-slate-200">
            <button
              type="button"
              onClick={() =>
                onAskAssistantAboutNode(
                  `${selectedEdgeNodes.sourceNode?.data.label} -> ${selectedEdgeNodes.targetNode?.data.label}`,
                  selectedEdgeNodes.sourceNode?.data.filePath || ''
                )
              }
              className="w-full metallic-cta px-4 py-3 text-[10px] font-mono uppercase tracking-[0.16em] inline-flex items-center justify-center gap-2"
            >
              <MessageSquareCode className="w-3.5 h-3.5" />
              <span>Ask Assistant About Edge</span>
            </button>
          </div>
        </aside>
      )}
    </div>
  );
};

export const ArchitectureExplorerView: React.FC<ArchitectureExplorerViewProps> = (props) => {
  return (
    <ReactFlowProvider>
      <ArchitectureCanvasInner {...props} />
    </ReactFlowProvider>
  );
};
