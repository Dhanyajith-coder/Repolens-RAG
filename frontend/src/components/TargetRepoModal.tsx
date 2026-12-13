import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  FolderGit2,
  GitBranch,
  GitCommit,
  Loader2,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Tag,
  UploadCloud,
  X,
} from 'lucide-react';
import { RepoPreset, SAMPLE_REPO_PRESETS } from '../data/repoPresets';
import { BackendRepository, validateRepoUrlSecurity } from '../services/api';
import {
  IndexingJobState,
  PipelineErrorCode,
  PipelineErrorState,
  RefTargetType,
  RepositoryInfo,
} from '../types/repolens';
import { PipelineErrorBanner } from './PipelineErrorBanner';

interface TargetRepoModalProps {
  isOpen: boolean;
  activeRepo: RepositoryInfo;
  jobState?: IndexingJobState;
  isAnalyzing: boolean;
  onClose: () => void;
  backendRepositories: BackendRepository[];
  repositoryListError: string | null;
  onSelectBackendRepository: (repository: BackendRepository) => void;
  onDismissJobError: () => void;
  onOpenUploadZip?: () => void;
  onRunAnalysis: (
    normalizedUrl: string,
    refValue: string,
    refType: RefTargetType,
    options?: { accessToken?: string; simulateError?: PipelineErrorCode }
  ) => Promise<void> | void;
}

export const TargetRepoModal: React.FC<TargetRepoModalProps> = ({
  isOpen,
  activeRepo,
  jobState,
  isAnalyzing,
  onClose,
  backendRepositories,
  repositoryListError,
  onSelectBackendRepository,
  onDismissJobError,
  onOpenUploadZip,
  onRunAnalysis,
}) => {
  const [urlInput, setUrlInput] = useState(activeRepo.url);
  const [branchInput, setBranchInput] = useState(activeRepo.selectedRef.value || 'main');
  const [refType, setRefType] = useState<RefTargetType>(activeRepo.selectedRef.type || 'branch');
  const [validationError, setValidationError] = useState<PipelineErrorState | null>(null);

  useEffect(() => {
    if (isOpen) {
      setUrlInput(activeRepo.url);
      setBranchInput(activeRepo.url ? activeRepo.selectedRef.value || 'main' : 'main');
      setRefType(activeRepo.url ? activeRepo.selectedRef.type || 'branch' : 'branch');
      setValidationError(null);
    }
  }, [isOpen, activeRepo]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setValidationError(null);

    const check = validateRepoUrlSecurity(urlInput);
    if (!check.ok || !check.normalizedUrl) {
      setValidationError(
        check.error || {
          code: 'ssrf_blocked',
          title: 'SSRF / Invalid Protocol Blocked',
          message: 'Enter a valid public https://github.com/owner/repository URL.',
        }
      );
      return;
    }

    const cleanRef = branchInput.trim() || 'main';
    await onRunAnalysis(check.normalizedUrl, cleanRef, refType);
  };

  const handleSelectPreset = (preset: RepoPreset) => {
    setValidationError(null);
    setUrlInput(preset.url);
    setBranchInput(preset.branch);
    setRefType('branch');
  };

  const handleSimulateError = async (code: PipelineErrorCode) => {
    if (code === 'ssrf_blocked') {
      const check = validateRepoUrlSecurity('http://127.0.0.1:8080/internal/repo');
      if (check.error) {
        setUrlInput('http://127.0.0.1:8080/internal/repo');
        setValidationError(check.error);
      }
      return;
    }
    onClose();
    await onRunAnalysis(activeRepo.url, branchInput.trim() || 'main', refType, {
      simulateError: code,
    });
  };

  const activeCommitSha =
    jobState?.commit_sha || activeRepo.fullCommitSha || activeRepo.commitSha;

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 overflow-y-auto bg-slate-900/35 backdrop-blur-sm"
          onClick={onClose}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.98, y: 10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.98, y: 8 }}
            transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
            role="dialog"
            aria-modal="true"
            aria-labelledby="target-repo-modal-title"
            onClick={(e) => e.stopPropagation()}
            className="relative z-10 w-full max-w-xl max-h-[90vh] overflow-y-auto rounded-3xl bg-white/95 backdrop-blur-2xl border border-white shadow-[0_28px_72px_-18px_rgba(15,23,42,0.3)] p-6 sm:p-8 space-y-6 text-[#0F172A]"
          >
            {/* Header */}
            <div className="flex items-start justify-between gap-4 pb-4 border-b border-slate-200/80">
              <div className="flex items-center gap-3.5">
                <span className="w-10 h-10 rounded-xl border border-slate-200 bg-slate-100 flex items-center justify-center text-[#0F172A] shrink-0">
                  <FolderGit2 className="w-4 h-4" />
                </span>
                <div>
                  <h2
                    id="target-repo-modal-title"
                    className="font-sans font-medium uppercase text-base sm:text-lg text-[#0F172A] leading-tight tracking-[0.14em]"
                  >
                    Analyze Repository
                  </h2>
                  <p className="mt-1 text-xs text-[#475569]">
                    Enter a public GitHub HTTPS URL and optional branch, tag, or commit SHA.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close Analyze Repository modal"
                className="w-8 h-8 rounded-full border border-slate-200 bg-white text-[#0F172A] hover:bg-slate-100 flex items-center justify-center shrink-0 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Active Job Progress, Commit SHA & Secret Redaction Summary */}
            {jobState && (
              <div className="rounded-2xl bg-slate-50/90 border border-slate-200/90 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-mono">
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-[10px] uppercase tracking-[0.12em] border ${
                        jobState.status === 'failed'
                          ? 'border-red-200 bg-red-50 text-red-700'
                          : jobState.status === 'indexing' || jobState.status === 'pending'
                            ? 'border-blue-200 bg-blue-50 text-[#2563EB]'
                            : 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      }`}
                    >
                      {jobState.status}
                    </span>
                    <span className="font-medium text-[#0F172A]">{jobState.job_id}</span>
                    <span className="text-[#475569] tabular-nums">{jobState.progress_pct}%</span>
                  </div>

                  <div className="flex items-center gap-2">
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-white border border-slate-200 text-[10px] font-mono text-[#0F172A]">
                      <ShieldCheck className="w-3 h-3 text-[#2563EB]" />
                      <span>[REDACTED] Active</span>
                    </span>
                    <button
                      type="button"
                      disabled={isAnalyzing}
                      onClick={() => {
                        onClose();
                        void onRunAnalysis(
                          activeRepo.url,
                          activeRepo.selectedRef.value,
                          activeRepo.selectedRef.type
                        );
                      }}
                      className="px-2.5 py-1 rounded-full bg-white hover:bg-[#0B0F17] text-[#0F172A] hover:text-white border border-slate-200 text-[10px] font-mono uppercase tracking-[0.12em] inline-flex items-center gap-1 transition-colors disabled:opacity-50"
                    >
                      <RotateCcw className={`w-3 h-3 ${isAnalyzing ? 'animate-spin' : ''}`} />
                      <span>Re-run</span>
                    </button>
                  </div>
                </div>

                <div className="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${
                      jobState.status === 'failed' ? 'bg-red-500' : 'bg-[#0B0F17]'
                    }`}
                    style={{ width: `${jobState.progress_pct}%` }}
                  />
                </div>

                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1.5 text-[11px]">
                  <span className="text-[#334155]">{jobState.current_stage}</span>
                  <span
                    className="font-mono text-[10px] text-[#475569] break-all"
                    title={activeCommitSha}
                  >
                    SHA: {activeCommitSha}
                  </span>
                </div>
                {jobState.error && (
                  <PipelineErrorBanner
                    error={jobState.error}
                    onDismiss={onDismissJobError}
                    onRetry={() => void onRunAnalysis(urlInput, branchInput, refType)}
                  />
                )}
              </div>
            )}

            <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              Public GitHub repositories with Python source are supported. Clones are temporary;
              the generated code index is retained for browsing and chat.
            </div>

            <div className="space-y-2.5">
              <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-[0.16em] text-[#64748B]">
                <span className="text-[#0F172A]">Indexed backend repositories</span>
                <span>{backendRepositories.length} available</span>
              </div>
              {repositoryListError ? (
                <p className="text-xs text-amber-800">{repositoryListError}</p>
              ) : backendRepositories.length === 0 ? (
                <p className="text-xs text-[#64748B]">No indexed repositories are available.</p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {backendRepositories.map((repository) => (
                    <button
                      key={repository.repo_id}
                      type="button"
                      onClick={() => onSelectBackendRepository(repository)}
                      className="px-3.5 py-2 rounded-full text-xs font-mono transition-colors inline-flex items-center gap-2 border border-emerald-200 bg-emerald-50 text-emerald-900 hover:bg-emerald-100"
                    >
                      <span>{repository.repo_id}</span>
                      <span className="text-[10px] opacity-75">
                        {repository.file_count} files
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Quick-Select Preset Chips */}
            <div className="space-y-2.5">
              <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-[0.16em] text-[#64748B]">
                <span className="inline-flex items-center gap-1.5 text-[#0F172A]">
                  <Sparkles className="w-3.5 h-3.5 text-[#2563EB]" />
                  <span>Demo Repository Presets</span>
                </span>
                <span>Preview only</span>
              </div>

              <div className="flex flex-wrap gap-2">
                {SAMPLE_REPO_PRESETS.map((preset) => {
                  const isCurrent =
                    `${activeRepo.owner}/${activeRepo.name}`.toLowerCase() ===
                    preset.slug.toLowerCase();
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      disabled={isAnalyzing}
                      onClick={() => handleSelectPreset(preset)}
                      className={`px-3.5 py-2 rounded-full text-xs font-mono transition-colors inline-flex items-center gap-2 border ${
                        isCurrent
                          ? 'bg-[#0B0F17] border-[#0B0F17] text-white'
                          : 'bg-slate-50 border-slate-200 text-[#334155] hover:border-slate-400 hover:text-[#0F172A]'
                      }`}
                    >
                      <span
                        className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                          preset.status === 'Warning'
                            ? 'bg-amber-500'
                            : isCurrent
                              ? 'bg-sky-400'
                              : 'bg-slate-400'
                        }`}
                      />
                      <span>{preset.slug}</span>
                      <span className="text-[10px] opacity-75">@{preset.branch}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Repository URL + Branch/Tag/SHA Input Form */}
            <form onSubmit={handleSubmit} className="space-y-4 pt-4 border-t border-slate-200/80">
              <div className="space-y-1.5">
                <label
                  htmlFor="target-repo-url-input"
                  className="block text-[10px] font-mono uppercase tracking-[0.16em] text-[#475569]"
                >
                  GitHub HTTPS Repository URL
                </label>
                <div className="relative">
                  <FolderGit2 className="w-4 h-4 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="target-repo-url-input"
                    type="text"
                    value={urlInput}
                    onChange={(e) => {
                      if (e.target.value.trim() !== urlInput.trim()) {
                        setBranchInput('main');
                        setRefType('branch');
                      }
                      setUrlInput(e.target.value);
                      if (validationError) setValidationError(null);
                    }}
                    placeholder="https://github.com/owner/repository"
                    className="w-full h-11 pl-10 pr-4 rounded-xl bg-slate-50 border border-slate-200 text-xs font-mono text-[#0F172A] placeholder:text-[#64748B] focus:outline-none focus:border-[#0F172A] transition-colors"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end">
                <div className="sm:col-span-6 space-y-1.5">
                  <label
                    htmlFor="target-repo-branch-input"
                    className="block text-[10px] font-mono uppercase tracking-[0.16em] text-[#475569]"
                  >
                    Branch / Tag / Commit SHA
                  </label>
                  <div className="relative">
                    {refType === 'tag' ? (
                      <Tag className="w-3.5 h-3.5 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                    ) : refType === 'commit' ? (
                      <GitCommit className="w-3.5 h-3.5 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                    ) : (
                      <GitBranch className="w-3.5 h-3.5 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                    )}
                    <input
                      id="target-repo-branch-input"
                      type="text"
                      value={branchInput}
                      onChange={(e) => setBranchInput(e.target.value)}
                      placeholder="main"
                      className="w-full h-11 pl-10 pr-4 rounded-xl bg-slate-50 border border-slate-200 text-xs font-mono text-[#0F172A] placeholder:text-[#64748B] focus:outline-none focus:border-[#0F172A] transition-colors"
                    />
                  </div>
                </div>

                <div className="sm:col-span-6 space-y-1.5">
                  <span className="block text-[10px] font-mono uppercase tracking-[0.16em] text-[#475569]">
                    Ref Type
                  </span>
                  <div className="h-11 p-1 rounded-xl bg-slate-100 border border-slate-200 grid grid-cols-3 gap-1">
                    {(['branch', 'tag', 'commit'] as const).map((kind) => {
                      const active = refType === kind;
                      return (
                        <button
                          key={kind}
                          type="button"
                          onClick={() => setRefType(kind)}
                          className={`rounded-lg text-[10px] font-mono uppercase tracking-[0.14em] transition-colors ${
                            active
                              ? 'bg-white text-[#0F172A] shadow-sm font-medium'
                              : 'text-[#475569] hover:text-[#0F172A]'
                          }`}
                        >
                          {kind}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              {validationError && (
                <PipelineErrorBanner
                  error={validationError}
                  onDismiss={() => setValidationError(null)}
                />
              )}

              <div className="flex flex-col-reverse sm:flex-row sm:flex-wrap sm:items-center justify-between gap-3 pt-2">
                {onOpenUploadZip ? (
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      onOpenUploadZip();
                    }}
                    className="h-10 px-4 hud-pill-btn text-[11px] font-mono uppercase tracking-[0.14em] inline-flex items-center justify-center gap-2 w-full sm:w-auto"
                  >
                    <UploadCloud className="w-3.5 h-3.5 text-[#2563EB]" />
                    <span>Upload Local ZIP</span>
                  </button>
                ) : (
                  <span className="hidden sm:inline" />
                )}

                <div className="flex items-center justify-end gap-2.5 w-full sm:w-auto">
                  <button
                    type="button"
                    onClick={onClose}
                    className="flex-1 sm:flex-initial h-10 px-4 hud-pill-btn text-[11px] font-mono uppercase tracking-[0.14em]"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isAnalyzing || !urlInput.trim()}
                    className="flex-1 sm:flex-initial h-10 px-5 metallic-cta text-[11px] font-mono uppercase tracking-[0.16em] inline-flex items-center justify-center gap-2 disabled:opacity-60"
                  >
                    {isAnalyzing ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Play className="w-3.5 h-3.5 fill-current" />
                    )}
                    <span>{isAnalyzing ? 'Indexing repository…' : 'Index repository'}</span>
                  </button>
                </div>
              </div>
            </form>

            {/* Pipeline Security & Error State Test Triggers */}
            <div className="pt-4 border-t border-slate-200/80 space-y-2">
              <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-[#64748B]">
                Error State Previews
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    { code: 'private_repo', label: 'Private Repo' },
                    { code: 'repo_too_large', label: 'Size Exceeded' },
                    { code: 'job_failed', label: 'Job Failed' },
                    { code: 'ssrf_blocked', label: 'SSRF Guard' },
                  ] as const
                ).map((item) => (
                  <button
                    key={item.code}
                    type="button"
                    onClick={() => void handleSimulateError(item.code)}
                    className="px-3 py-1 rounded-full border border-slate-200 bg-slate-50 hover:border-slate-400 hover:bg-slate-100 text-[10px] font-mono uppercase tracking-[0.12em] text-[#475569] hover:text-[#0F172A] transition-colors"
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
