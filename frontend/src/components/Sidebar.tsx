import React, { useEffect, useRef, useState } from 'react';
import { GitBranch, RotateCcw, ShieldCheck, X } from 'lucide-react';
import { IndexingJobState, RepositoryInfo } from '../types/repolens';

interface SidebarProps {
  collapsed: boolean;
  activeRepo: RepositoryInfo;
  jobState: IndexingJobState;
  isAnalyzing: boolean;
  onOpenTargetModal: () => void;
  onReRunAnalysis: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  collapsed,
  activeRepo,
  jobState,
  isAnalyzing,
  onOpenTargetModal,
  onReRunAnalysis,
}) => {
  const [isJobDetailsOpen, setIsJobDetailsOpen] = useState(false);
  const jobPopoverRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (collapsed) {
      setIsJobDetailsOpen(false);
    }
  }, [collapsed]);

  useEffect(() => {
    if (!isJobDetailsOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (jobPopoverRef.current && !jobPopoverRef.current.contains(e.target as Node)) {
        setIsJobDetailsOpen(false);
      }
    };
    window.addEventListener('mousedown', handlePointerDown);
    return () => window.removeEventListener('mousedown', handlePointerDown);
  }, [isJobDetailsOpen]);

  const score =
    activeRepo.healthScore === null
      ? null
      : Math.max(0, Math.min(100, activeRepo.healthScore));

  const statusLabel =
    jobState.status === 'pending' || jobState.status === 'indexing' || isAnalyzing
      ? `Indexing · ${jobState.progress_pct}%`
      : jobState.status === 'failed'
        ? 'Error'
        : 'Ready';

  const statusBadgeClass =
    jobState.status === 'failed'
      ? 'border-red-200 bg-red-50 text-red-700'
      : jobState.status === 'pending' || jobState.status === 'indexing' || isAnalyzing
        ? 'border-blue-200 bg-blue-50 text-[#2563EB]'
        : 'border-emerald-200 bg-emerald-50 text-emerald-700';

  const statusDotClass =
    jobState.status === 'failed'
      ? 'bg-red-600'
      : jobState.status === 'pending' || jobState.status === 'indexing' || isAnalyzing
        ? 'bg-[#2563EB] animate-pulse'
        : 'bg-emerald-500';

  return (
    <aside
      id="repolens-telemetry-sidebar"
      aria-label="RepoLens repository summary sidebar"
      aria-hidden={collapsed}
      className={`shrink-0 transition-all duration-200 ease-out ${
        collapsed
          ? 'w-0 max-w-0 max-h-0 lg:max-h-none opacity-0 pointer-events-none overflow-hidden lg:mr-0'
          : 'w-full lg:w-[272px] lg:max-w-[272px] opacity-100 mb-6 lg:mb-0 lg:mr-8'
      }`}
    >
      <div className="w-full lg:w-[272px] lg:sticky lg:top-24">
        <section className="sidebar-teal-card relative p-6 space-y-5">
          {/* Active Repository & Branch */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs text-[#64748B]">Active Repository</span>
              <div ref={jobPopoverRef} className="relative">
                <button
                  type="button"
                  onClick={() => setIsJobDetailsOpen((prev) => !prev)}
                  aria-expanded={isJobDetailsOpen}
                  title="View indexing job, commit SHA, and secret-scan status"
                  className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border transition-colors cursor-pointer ${statusBadgeClass}`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${statusDotClass}`} />
                  <span>{statusLabel}</span>
                </button>

                {isJobDetailsOpen && (
                  <div
                    role="dialog"
                    aria-label="Job progress, commit SHA, and security status"
                    className="absolute left-0 lg:left-auto lg:right-0 top-8 w-72 rounded-2xl bg-white/95 backdrop-blur-2xl border border-white shadow-[0_24px_60px_-16px_rgba(15,23,42,0.24)] p-4 z-50 space-y-3 text-xs text-[#0F172A]"
                  >
                    <div className="flex items-center justify-between gap-2 pb-2 border-b border-slate-200/80">
                      <span className="font-mono font-medium text-[#0F172A]">
                        {jobState.job_id}
                      </span>
                      <button
                        type="button"
                        onClick={() => setIsJobDetailsOpen(false)}
                        aria-label="Close job details"
                        className="w-6 h-6 rounded-full hover:bg-slate-100 flex items-center justify-center text-[#475569]"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between text-[11px]">
                        <span className="text-[#475569] truncate">{jobState.current_stage}</span>
                        <span className="font-mono text-[#2563EB] tabular-nums">
                          {jobState.progress_pct}%
                        </span>
                      </div>
                      <div className="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all duration-500 ${
                            jobState.status === 'failed' ? 'bg-red-500' : 'bg-[#0B0F17]'
                          }`}
                          style={{ width: `${jobState.progress_pct}%` }}
                        />
                      </div>
                    </div>

                    <div className="rounded-xl bg-slate-50 border border-slate-200 px-3 py-2 space-y-1">
                      <div className="text-[10px] font-mono uppercase tracking-[0.14em] text-[#64748B]">
                        Full Commit SHA
                      </div>
                      <div className="font-mono text-[10px] text-[#0F172A] break-all leading-snug">
                        {jobState.commit_sha}
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-2 pt-1">
                      <span className="inline-flex items-center gap-1.5 text-[11px] text-[#334155]">
                        <ShieldCheck className="w-3.5 h-3.5 text-[#2563EB]" />
                        <span>[REDACTED] Guard</span>
                      </span>
                      <button
                        type="button"
                        disabled={isAnalyzing}
                        onClick={() => {
                          setIsJobDetailsOpen(false);
                          onReRunAnalysis();
                        }}
                        className="px-3 py-1 rounded-full bg-slate-100 hover:bg-[#0B0F17] text-[#0F172A] hover:text-white text-[10px] font-mono uppercase tracking-[0.12em] inline-flex items-center gap-1 transition-colors disabled:opacity-50"
                      >
                        <RotateCcw className={`w-3 h-3 ${isAnalyzing ? 'animate-spin' : ''}`} />
                        <span>Re-run</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>

            <div
              className="text-sm font-mono font-medium text-[#0F172A] truncate max-w-[200px]"
              title={`${activeRepo.owner}/${activeRepo.name}`}
            >
              {activeRepo.owner}/{activeRepo.name}
            </div>

            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white/80 border border-slate-200/80 text-xs font-mono text-[#334155]">
              <GitBranch className="w-3 h-3 text-[#2563EB] shrink-0" />
              <span className="truncate max-w-[160px]">{activeRepo.selectedRef.value}</span>
            </div>

            {(isAnalyzing || jobState.status === 'pending' || jobState.status === 'indexing') && (
              <div className="pt-1 space-y-1">
                <div className="h-1 w-full rounded-full bg-slate-200 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#2563EB] transition-all duration-300"
                    style={{ width: `${jobState.progress_pct}%` }}
                  />
                </div>
                <div className="text-[11px] text-[#475569] truncate">{jobState.current_stage}</div>
              </div>
            )}
          </div>

          {/* Clean Essential Metrics: Files, Symbols, Health Score */}
          <div className="grid grid-cols-3 gap-3 pt-5 border-t border-slate-900/10">
            <div>
              <div className="font-sans font-light text-2xl text-[#0F172A] tabular-nums leading-none">
                {activeRepo.totalFiles}
              </div>
              <div className="mt-1.5 text-[11px] text-[#64748B]">Files</div>
            </div>
            <div>
              <div className="font-sans font-light text-2xl text-[#0F172A] tabular-nums leading-none">
                {activeRepo.totalSymbols}
              </div>
              <div className="mt-1.5 text-[11px] text-[#64748B]">Symbols</div>
            </div>
            <div>
              <div className="font-sans font-light text-2xl text-[#0F172A] tabular-nums leading-none">
                {score ?? '—'}
              </div>
              <div className="mt-1.5 text-[11px] text-[#64748B]">Health</div>
            </div>
          </div>

          {/* Quiet Switch Action */}
          <div className="pt-4 border-t border-slate-900/10 flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={onOpenTargetModal}
              className="text-xs font-medium text-[#2563EB] hover:text-[#0F172A] transition-colors cursor-pointer"
            >
              Switch repository
            </button>
            <button
              type="button"
              onClick={() => setIsJobDetailsOpen((prev) => !prev)}
              className="text-xs text-[#64748B] hover:text-[#0F172A] transition-colors cursor-pointer"
            >
              Job &amp; SHA
            </button>
          </div>
        </section>
      </div>
    </aside>
  );
};
