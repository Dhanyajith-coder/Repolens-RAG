import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  CornerDownLeft,
  FolderGit2,
  History,
  LayoutDashboard,
  Maximize2,
  MessageSquareCode,
  Network,
  PanelRightOpen,
  Play,
  Search,
  Settings,
  Sparkles,
  UploadCloud,
  X,
} from 'lucide-react';
import { DEMO_GRAPH_NODES, SUGGESTED_ASSISTANT_QUESTIONS } from '../data/demoData';
import { SECTION_CHORD_MAP } from '../hooks/useKeyboardShortcuts';
import { NavigationSection } from '../types/repolens';

interface CommandItem {
  id: string;
  group: 'Navigation' | 'Graph Nodes' | 'Actions';
  title: string;
  subtitle: string;
  shortcut?: string[];
  icon: React.ComponentType<{ className?: string }>;
  onSelect: () => void;
}

interface CommandPaletteProps {
  isOpen: boolean;
  pendingPrefix: 'g' | null;
  activeSection: NavigationSection;
  onClose: () => void;
  onNavigate: (section: NavigationSection) => void;
  onJumpToGraphNode: (nodeId: string) => void;
  onRunRepositoryScan: () => void;
  onOpenTargetRepo: () => void;
  onOpenUploadZip?: () => void;
  onToggleFullCanvas: () => void;
  onOpenNodeInspector: () => void;
  onAskQuestion: (question: string) => void;
}

const TOPOLOGY_SPATIAL_NODES: {
  id: string;
  graphNodeId: string;
  title: string;
  subtitle: string;
}[] = [
  {
    id: 'spatial-gateway',
    graphNodeId: 'file-routes',
    title: 'API Gateway',
    subtitle: 'Ingress · src/api/routes.py (APIGatewayRouter)',
  },
  {
    id: 'spatial-auth',
    graphNodeId: 'fn-verify-jwt',
    title: 'Auth Guard',
    subtitle: 'Security · src/auth/login.py (verify_jwt)',
  },
  {
    id: 'spatial-ast',
    graphNodeId: 'file-ast',
    title: 'Tree-sitter AST',
    subtitle: 'Parsing · src/ingestion/ast_parser.py (TreeSitterEngine)',
  },
  {
    id: 'spatial-dep-graph',
    graphNodeId: 'file-dep-builder',
    title: 'Dep Graph',
    subtitle: 'NetworkX · src/graph/dep_builder.py (DependencyGraph)',
  },
  {
    id: 'spatial-hybrid-rag',
    graphNodeId: 'file-hybrid-rag',
    title: 'Hybrid RAG',
    subtitle: 'Reasoning · src/retrieval/hybrid_rag.py (query_graph_rag)',
  },
  {
    id: 'spatial-sqlite',
    graphNodeId: 'file-db',
    title: 'SQLite WAL',
    subtitle: 'Persistence · src/db/session.py (SessionWALManager)',
  },
];

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  isOpen,
  pendingPrefix,
  activeSection,
  onClose,
  onNavigate,
  onJumpToGraphNode,
  onRunRepositoryScan,
  onOpenTargetRepo,
  onOpenUploadZip,
  onToggleFullCanvas,
  onOpenNodeInspector,
  onAskQuestion,
}) => {
  const [query, setQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const itemRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const allCommands = useMemo<CommandItem[]>(() => {
    const navCommands: CommandItem[] = [
      {
        id: 'nav-overview',
        group: 'Navigation',
        title: 'Home',
        subtitle: 'Spatial topology overview, health metrics, and repository target',
        shortcut: ['1'],
        icon: LayoutDashboard,
        onSelect: () => onNavigate('overview'),
      },
      {
        id: 'nav-analysis',
        group: 'Navigation',
        title: 'Repository Analysis',
        subtitle: 'Health & risk cards, AST symbol table, and module filters',
        shortcut: ['2'],
        icon: Activity,
        onSelect: () => onNavigate('analysis'),
      },
      {
        id: 'nav-architecture',
        group: 'Navigation',
        title: 'Architecture',
        subtitle: 'Interactive React Flow AST & NetworkX dependency graph',
        shortcut: ['3'],
        icon: Network,
        onSelect: () => onNavigate('architecture'),
      },
      {
        id: 'nav-assistant',
        group: 'Navigation',
        title: 'AI Assistant',
        subtitle: 'Graph-Assisted RAG conversation & Context Inspector',
        shortcut: ['4'],
        icon: MessageSquareCode,
        onSelect: () => onNavigate('assistant'),
      },
      {
        id: 'nav-history',
        group: 'Navigation',
        title: 'Analysis History',
        subtitle: 'Previously indexed repository snapshots',
        shortcut: ['G', 'H'],
        icon: History,
        onSelect: () => onNavigate('history'),
      },
      {
        id: 'nav-settings',
        group: 'Navigation',
        title: 'Settings',
        subtitle: 'FastAPI backend endpoint and hybrid RAG tuning',
        shortcut: ['G', 'S'],
        icon: Settings,
        onSelect: () => onNavigate('settings'),
      },
    ];

    const spatialGraphCommands: CommandItem[] = TOPOLOGY_SPATIAL_NODES.map((node) => ({
      id: node.id,
      group: 'Graph Nodes',
      title: node.title,
      subtitle: node.subtitle,
      icon: Network,
      onSelect: () => onJumpToGraphNode(node.graphNodeId),
    }));

    const astGraphCommands: CommandItem[] = DEMO_GRAPH_NODES.filter(
      (n) => n.data.category !== 'root'
    ).map((node) => ({
      id: `node-${node.id}`,
      group: 'Graph Nodes',
      title: node.data.label,
      subtitle: `${node.data.category} · ${node.data.filePath}`,
      icon: Network,
      onSelect: () => onJumpToGraphNode(node.id),
    }));

    const actionCommands: CommandItem[] = [
      {
        id: 'act-run-scan',
        group: 'Actions',
        title: 'Run Repository Scan',
        subtitle: 'Re-index AST symbols, dependency edges, and telemetry for active repo',
        icon: Play,
        onSelect: () => onRunRepositoryScan(),
      },
      {
        id: 'act-target-repo',
        group: 'Actions',
        title: 'Switch Target Repository',
        subtitle: 'Open Target Repo modal to enter a GitHub URL, branch, or preset',
        icon: FolderGit2,
        onSelect: () => onOpenTargetRepo(),
      },
      ...(onOpenUploadZip
        ? [
            {
              id: 'act-upload-zip',
              group: 'Actions' as const,
              title: 'Upload Local ZIP',
              subtitle: 'Ingest a local .zip, .tar.gz, or .tgz repository archive',
              icon: UploadCloud,
              onSelect: () => onOpenUploadZip(),
            },
          ]
        : []),
      {
        id: 'act-full-canvas',
        group: 'Actions',
        title: 'Toggle Full Canvas',
        subtitle: 'Expand or restore full-screen spatial topology viewport',
        icon: Maximize2,
        onSelect: () => onToggleFullCanvas(),
      },
      {
        id: 'act-node-inspector',
        group: 'Actions',
        title: 'Open Node Inspector',
        subtitle: 'Slide out the symbol and function signature inspection drawer',
        icon: PanelRightOpen,
        onSelect: () => onOpenNodeInspector(),
      },
      ...SUGGESTED_ASSISTANT_QUESTIONS.slice(0, 3).map((q, i) => ({
        id: `ask-${i}`,
        group: 'Actions' as const,
        title: `Ask AI: ${q}`,
        subtitle: 'Open question in AI Assistant',
        icon: Sparkles,
        onSelect: () => onAskQuestion(q),
      })),
    ];

    return [...navCommands, ...spatialGraphCommands, ...astGraphCommands, ...actionCommands];
  }, [
    onNavigate,
    onJumpToGraphNode,
    onRunRepositoryScan,
    onOpenTargetRepo,
    onOpenUploadZip,
    onToggleFullCanvas,
    onOpenNodeInspector,
    onAskQuestion,
  ]);

  const filteredCommands = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) {
      const nav = allCommands.filter((c) => c.group === 'Navigation').slice(0, 4);
      const nodes = allCommands.filter((c) => c.group === 'Graph Nodes').slice(0, 5);
      const actions = allCommands.filter((c) => c.group === 'Actions').slice(0, 4);
      return [...nav, ...nodes, ...actions];
    }
    return allCommands.filter(
      (cmd) =>
        cmd.title.toLowerCase().includes(q) ||
        cmd.subtitle.toLowerCase().includes(q) ||
        cmd.group.toLowerCase().includes(q)
    );
  }, [allCommands, query]);

  useEffect(() => {
    if (!isOpen) return;
    setQuery('');
    setActiveIndex(0);
    const focusTimer = window.setTimeout(() => inputRef.current?.focus(), 20);
    return () => {
      window.clearTimeout(focusTimer);
    };
  }, [isOpen]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  useEffect(() => {
    const el = itemRefs.current[activeIndex];
    el?.scrollIntoView({ block: 'nearest' });
  }, [activeIndex]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
      return;
    }

    if (filteredCommands.length === 0) return;

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % filteredCommands.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((prev) => (prev - 1 + filteredCommands.length) % filteredCommands.length);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const selected = filteredCommands[activeIndex];
      if (selected) {
        selected.onSelect();
        onClose();
      }
    }
  };

  const groupedSections = useMemo(() => {
    const groups: {
      name: CommandItem['group'];
      items: { cmd: CommandItem; flatIndex: number }[];
    }[] = [];
    const groupOrder: CommandItem['group'][] = ['Navigation', 'Graph Nodes', 'Actions'];

    let runningIdx = 0;
    const indexed = filteredCommands.map((cmd) => ({ cmd, flatIndex: runningIdx++ }));

    for (const groupName of groupOrder) {
      const matches = indexed.filter((entry) => entry.cmd.group === groupName);
      if (matches.length > 0) {
        groups.push({ name: groupName, items: matches });
      }
    }
    return groups;
  }, [filteredCommands]);

  return (
    <>
      {/* Pending 'g' Chord HUD Indicator */}
      {pendingPrefix === 'g' && !isOpen && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-4 inset-x-3 sm:inset-x-auto sm:bottom-5 sm:right-5 z-50 rounded-2xl bg-white/90 backdrop-blur-2xl border border-white shadow-[0_20px_50px_-14px_rgba(15,23,42,0.22)] px-4 py-3 max-w-md text-[#0F172A]"
        >
          <div className="flex items-center justify-between gap-4 text-xs">
            <span className="font-mono uppercase tracking-[0.14em] text-[#0F172A] font-medium">
              Go to section…
            </span>
            <span className="font-mono text-[10px] text-[#64748B] uppercase tracking-[0.14em]">
              Esc to cancel
            </span>
          </div>
          <div className="mt-2.5 grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-1.5 text-[11px]">
            {Object.entries(SECTION_CHORD_MAP).map(([keyChar, target]) => (
              <div key={keyChar} className="flex items-center gap-2 text-[#334155]">
                <kbd className="px-1.5 py-0.5 rounded-md bg-slate-900 text-white font-mono text-[10px] uppercase">
                  {keyChar}
                </kbd>
                <span className="truncate">{target.label}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Ctrl+K / Cmd+K Command Palette */}
      {isOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center pt-[6vh] sm:pt-[11vh] px-3 sm:px-4 pb-4 overflow-y-auto bg-slate-900/35 backdrop-blur-sm"
          onClick={onClose}
          role="dialog"
          aria-modal="true"
          aria-label="RepoLens Command Palette"
        >
          <div
            className="relative w-full max-w-2xl max-h-[86vh] flex flex-col rounded-2xl bg-white/92 backdrop-blur-2xl border border-white shadow-[0_28px_70px_-18px_rgba(15,23,42,0.3)] overflow-hidden text-[#0F172A]"
            onClick={(e) => e.stopPropagation()}
            onKeyDown={handleKeyDown}
          >
            {/* Search Input Header */}
            <div className="px-4 sm:px-5 py-3.5 sm:py-4 border-b border-slate-200/80 flex items-center gap-3 bg-white/80 shrink-0">
              <Search className="w-4 h-4 text-[#2563EB] shrink-0" />
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search navigation, AST graph nodes, or quick actions…"
                aria-label="Command palette search"
                className="flex-1 min-w-0 bg-transparent text-xs sm:text-sm font-mono text-[#0F172A] placeholder:text-[#64748B] focus:outline-none"
              />
              <kbd className="hidden sm:inline-flex px-2 py-0.5 rounded-md bg-slate-100 border border-slate-200 font-mono text-[10px] text-[#475569] uppercase tracking-[0.14em]">
                ESC
              </kbd>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close command palette"
                className="w-8 h-8 rounded-full border border-slate-200 bg-white text-[#0F172A] hover:bg-slate-100 flex items-center justify-center shrink-0 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Grouped Results */}
            <div className="flex-1 min-h-0 max-h-[54vh] sm:max-h-[420px] overflow-y-auto p-3 space-y-4">
              {groupedSections.length === 0 ? (
                <div className="py-10 text-center text-xs text-[#64748B]">
                  No matching navigation, graph nodes, or actions for &ldquo;{query}&rdquo;.
                </div>
              ) : (
                groupedSections.map((group) => (
                  <div key={group.name} className="space-y-1">
                    <div className="px-3 py-1 text-[10px] font-mono uppercase tracking-[0.18em] text-[#64748B]">
                      {group.name}
                    </div>
                    {group.items.map(({ cmd, flatIndex }) => {
                      const Icon = cmd.icon;
                      const isActive = flatIndex === activeIndex;
                      const isCurrentSection = cmd.id === `nav-${activeSection}`;

                      return (
                        <button
                          key={cmd.id}
                          ref={(el) => {
                            itemRefs.current[flatIndex] = el;
                          }}
                          type="button"
                          onMouseEnter={() => setActiveIndex(flatIndex)}
                          onClick={() => {
                            cmd.onSelect();
                            onClose();
                          }}
                          className={`w-full px-3.5 py-2.5 rounded-xl text-left flex items-center justify-between gap-3 border transition-colors ${
                            isActive
                              ? 'bg-[#0B0F17] text-white border-[#0B0F17] shadow-sm'
                              : 'bg-transparent text-[#0F172A] border-transparent hover:bg-slate-100/80'
                          }`}
                        >
                          <div className="flex items-center gap-3 min-w-0">
                            <div
                              className={`w-8 h-8 rounded-lg border flex items-center justify-center shrink-0 ${
                                isActive
                                  ? 'bg-white/15 border-white/20 text-white'
                                  : 'bg-slate-100 border-slate-200 text-[#0F172A]'
                              }`}
                            >
                              <Icon className="w-4 h-4" />
                            </div>
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <span
                                  className={`text-xs font-medium truncate ${
                                    isActive ? 'text-white' : 'text-[#0F172A]'
                                  }`}
                                >
                                  {cmd.title}
                                </span>
                                {isCurrentSection && (
                                  <span
                                    className={`px-2 py-0.5 rounded-full border font-mono text-[9px] uppercase tracking-[0.12em] ${
                                      isActive
                                        ? 'bg-white/20 text-white border-white/30'
                                        : 'bg-slate-100 text-[#0F172A] border-slate-200'
                                    }`}
                                  >
                                    Active
                                  </span>
                                )}
                              </div>
                              <div
                                className={`text-[11px] truncate ${
                                  isActive ? 'text-slate-300' : 'text-[#475569]'
                                }`}
                              >
                                {cmd.subtitle}
                              </div>
                            </div>
                          </div>

                          {cmd.shortcut ? (
                            <div className="flex items-center gap-1 shrink-0">
                              {cmd.shortcut.map((k) => (
                                <kbd
                                  key={k}
                                  className={`px-2 py-0.5 rounded-md border font-mono text-[10px] ${
                                    isActive
                                      ? 'bg-white/15 text-white border-white/25'
                                      : 'bg-slate-100 text-[#475569] border-slate-200'
                                  }`}
                                >
                                  {k}
                                </kbd>
                              ))}
                            </div>
                          ) : isActive ? (
                            <CornerDownLeft className="w-3.5 h-3.5 text-white shrink-0" />
                          ) : null}
                        </button>
                      );
                    })}
                  </div>
                ))
              )}
            </div>

            {/* Footer Hints */}
            <div className="px-4 sm:px-5 py-2.5 sm:py-3 border-t border-slate-200/80 bg-slate-50/90 flex flex-wrap items-center justify-between gap-2.5 text-[11px] text-[#475569] shrink-0">
              <div className="flex items-center gap-4">
                <span>
                  <kbd className="font-mono font-medium text-[#0F172A]">↑↓</kbd> Navigate
                </span>
                <span>
                  <kbd className="font-mono font-medium text-[#0F172A]">Enter</kbd> Select
                </span>
                <span>
                  <kbd className="font-mono font-medium text-[#0F172A]">Esc</kbd> Close
                </span>
              </div>
              <span className="font-mono text-[#0F172A]">Tabs: 1 · 2 · 3 · 4</span>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
