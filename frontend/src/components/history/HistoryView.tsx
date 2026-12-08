import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  GitBranch,
  GitCommit,
  Search,
  XCircle,
} from 'lucide-react';
import { DEMO_HISTORY_ENTRIES } from '../../data/demoData';
import { HistoryEntry } from '../../types/repolens';

interface HistoryViewProps {
  onSelectHistoryEntry: (entry: HistoryEntry) => void;
}

type StatusFilter = 'all' | 'Indexed' | 'Warning' | 'Failed';

export const HistoryView: React.FC<HistoryViewProps> = ({ onSelectHistoryEntry }) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');

  const filteredEntries = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return DEMO_HISTORY_ENTRIES.filter((entry) => {
      const matchesStatus = statusFilter === 'all' || entry.status === statusFilter;
      const matchesQuery =
        !q ||
        entry.repoName.toLowerCase().includes(q) ||
        entry.githubUrl.toLowerCase().includes(q) ||
        entry.branch.toLowerCase().includes(q) ||
        entry.commitSha.toLowerCase().includes(q) ||
        entry.primaryLanguage.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    });
  }, [searchQuery, statusFilter]);

  return (
    <section
      aria-label="Analysis History Workspace"
      className="space-y-8 p-2 sm:p-4 text-[#0F172A]"
    >
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 pb-6 border-b border-slate-900/10">
        <div>
          <div className="text-[10px] font-mono uppercase tracking-[0.24em] text-[#475569]">
            Archive · Commit-Pinned Indexing Ledger
          </div>
          <h1 className="mt-2 font-sans font-light uppercase text-3xl sm:text-4xl lg:text-[40px] tracking-[0.22em] text-[#0F172A] leading-none">
            Analysis History
          </h1>
          <p className="mt-3 text-xs sm:text-sm text-[#475569]">
            History is demo-only; the shared backend does not provide a history endpoint.
          </p>
        </div>
      </div>

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
        These entries are static demo snapshots. Loading one changes only the frontend preview.
      </div>

      {/* Search & Filter Bar */}
      <div className="relative rounded-2xl bg-white/82 backdrop-blur-xl border border-white/95 shadow-sm p-5 sm:p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="relative w-full md:w-80">
          <Search className="w-4 h-4 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter by repo, branch, SHA, or language…"
            aria-label="Search analysis history"
            className="w-full h-11 pl-10 pr-4 rounded-full bg-slate-50 border border-slate-200 text-xs font-mono text-[#0F172A] placeholder:text-[#64748B] focus:outline-none focus:border-[#0B0F17] transition-colors"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filter by status">
          {(['all', 'Indexed', 'Warning', 'Failed'] as const).map((status) => {
            const active = statusFilter === status;
            return (
              <button
                key={status}
                type="button"
                onClick={() => setStatusFilter(status)}
                className={`px-4 py-2 rounded-full border text-[11px] font-mono uppercase tracking-[0.14em] transition-colors whitespace-nowrap ${
                  active
                    ? 'bg-[#0B0F17] border-[#0B0F17] text-white'
                    : 'bg-white border-slate-200 text-[#475569] hover:border-slate-400 hover:text-[#0F172A]'
                }`}
              >
                {status === 'all' ? 'All Snapshots' : status}
              </button>
            );
          })}
        </div>
      </div>

      {/* History Snapshot Panes */}
      {filteredEntries.length === 0 ? (
        <div className="relative rounded-2xl bg-white/84 backdrop-blur-xl border border-white/95 shadow-sm p-12 text-center space-y-4">
          <p className="text-sm text-[#475569]">
            No demo repository snapshots match your current search or filter.
          </p>
          <button
            type="button"
            onClick={() => {
              setSearchQuery('');
              setStatusFilter('all');
            }}
            className="metallic-cta px-5 py-2.5 text-[11px] font-mono uppercase tracking-[0.14em]"
          >
            Reset Filters
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          {filteredEntries.map((entry, idx) => {
            const isHealthy = entry.status === 'Indexed';
            const isWarning = entry.status === 'Warning';

            return (
              <article
                key={entry.id}
                className="relative rounded-2xl bg-white/84 backdrop-blur-xl border border-white/95 hover:border-slate-300 shadow-[0_12px_32px_-16px_rgba(15,23,42,0.14)] p-6 sm:p-7 flex flex-col lg:flex-row lg:items-center justify-between gap-6 transition-colors"
              >
                <div className="space-y-2 min-w-0">
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="font-mono font-light text-lg text-[#64748B] select-none tabular-nums">
                      {String(idx + 1).padStart(2, '0')}
                    </span>
                    <h2 className="font-sans font-medium uppercase text-lg sm:text-xl text-[#0F172A] tracking-[0.12em]">
                      {entry.repoName}
                    </h2>
                    <span className="px-2.5 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-[#0F172A] font-mono text-[10px] uppercase tracking-[0.12em]">
                      DEMO
                    </span>
                    <span aria-hidden="true" className="text-[#94A3B8]">
                      ·
                    </span>
                    <span className="text-xs text-[#475569]">{entry.primaryLanguage}</span>
                  </div>

                  <div className="flex flex-wrap items-center gap-3 text-xs font-mono text-[#475569]">
                    <a
                      href={entry.githubUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="hover:text-[#0F172A] inline-flex items-center gap-1 transition-colors underline underline-offset-4 decoration-slate-300"
                    >
                      <span className="truncate max-w-[260px] sm:max-w-none">
                        {entry.githubUrl}
                      </span>
                      <ExternalLink className="w-3 h-3 shrink-0 text-[#2563EB]" />
                    </a>
                    <span aria-hidden="true">·</span>
                    <span className="inline-flex items-center gap-1 text-[#0F172A]">
                      <GitBranch className="w-3 h-3 text-[#2563EB]" />
                      {entry.branch}
                    </span>
                    <span aria-hidden="true">·</span>
                    <span className="inline-flex items-center gap-1 text-[#0F172A]">
                      <GitCommit className="w-3 h-3 text-[#2563EB]" />
                      {entry.commitSha}
                    </span>
                  </div>

                  <p className="text-xs text-[#334155]">{entry.statusNote}</p>
                </div>

                <div className="flex flex-wrap sm:flex-nowrap items-center justify-between lg:justify-end gap-6 pt-4 lg:pt-0 border-t lg:border-t-0 border-slate-200 shrink-0">
                  <div className="text-left lg:text-right text-xs font-mono tabular-nums">
                    <div className="text-[#0F172A] font-medium">
                      {entry.indexedFiles > 0 ? `${entry.indexedFiles} files` : '0 files'}
                    </div>
                    <div className="text-[#64748B] text-[11px]">{entry.analyzedAt}</div>
                  </div>

                  <div
                    className={`inline-flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-[0.12em] min-w-[96px] ${
                      isHealthy
                        ? 'text-emerald-700'
                        : isWarning
                          ? 'text-amber-700'
                          : 'text-red-700'
                    }`}
                  >
                    {isHealthy ? (
                      <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
                    ) : isWarning ? (
                      <AlertTriangle className="w-4 h-4 shrink-0 text-amber-500" />
                    ) : (
                      <XCircle className="w-4 h-4 shrink-0 text-red-600" />
                    )}
                    <span>{entry.status}</span>
                  </div>

                  <button
                    type="button"
                    onClick={() => onSelectHistoryEntry(entry)}
                    disabled={entry.status === 'Failed'}
                    className="hud-pill-btn px-5 py-2.5 text-[11px] font-mono uppercase tracking-[0.14em] inline-flex items-center gap-2 disabled:opacity-35 whitespace-nowrap"
                  >
                    <span>Load Preview</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
};
