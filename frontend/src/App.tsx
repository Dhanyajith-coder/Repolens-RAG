import { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  Bell,
  Check,
  CheckCircle2,
  Copy,
  Eye,
  EyeOff,
  FileJson,
  FileText,
  FolderGit2,
  GitBranch,
  History,
  MoreHorizontal,
  Play,
  Search,
  Settings,
  UploadCloud,
} from 'lucide-react';
import { AtmosphericBackground } from './components/AtmosphericBackground';
import { BrandLogo } from './components/BrandLogo';
import { CommandPalette } from './components/CommandPalette';
import { HeroStage } from './components/HeroStage';
import { PipelineErrorBanner } from './components/PipelineErrorBanner';
import { Sidebar } from './components/Sidebar';
import { TargetRepoModal } from './components/TargetRepoModal';
import { UploadZipModal } from './components/UploadZipModal';
import {
  copyShareableSummary,
  downloadJsonSummary,
  downloadMarkdownReport,
} from './utils/exportReport';
import { RepositoryAnalysisView } from './components/analysis/RepositoryAnalysisView';
import { ArchitectureExplorerView } from './components/architecture/ArchitectureExplorerView';
import { AiAssistantView } from './components/assistant/AiAssistantView';
import { HistoryView } from './components/history/HistoryView';
import { OverviewView } from './components/overview/OverviewView';
import { SettingsView } from './components/settings/SettingsView';
import {
  DEMO_REF_OPTIONS,
  DEMO_REPOSITORY,
  OVERVIEW_PROGRESS_STAGES,
} from './data/demoData';
import { buildFallbackRepositoryInfo, normalizeGitHubUrl } from './data/repoPresets';
import { useKeyboardShortcuts } from './hooks/useKeyboardShortcuts';
import {
  BackendRequestError,
  BackendRepository,
  BackendHealthResponse,
  RepoLensApiService,
  validateRepoUrlSecurity,
} from './services/api';
import {
  HistoryEntry,
  IndexingJobState,
  NavigationSection,
  PipelineErrorCode,
  PipelineErrorState,
  PipelineStage,
  RefTargetType,
  RepoLensSettings,
  RepoRefOption,
  RepositoryInfo,
} from './types/repolens';

const SETTINGS_STORAGE_KEY = 'repolens_settings_v1';

const DEFAULT_SETTINGS: RepoLensSettings = {
  apiBaseUrl: RepoLensApiService.getDefaultBaseUrl(),
  defaultTargetMode: 'latest_default_branch',
  chunkTokenLimit: 512,
  hybridAlpha: 0.6,
  graphHopDepth: 2,
  enableTreeSitterStrictMode: true,
};

const TOP_NAV_TABS: { id: NavigationSection; label: string }[] = [
  { id: 'overview', label: 'Home' },
  { id: 'analysis', label: 'Analysis' },
  { id: 'architecture', label: 'Architecture' },
  { id: 'assistant', label: 'AI Assistant' },
];

function mapBackendRepository(repository: BackendRepository): RepositoryInfo {
  const [owner, ...nameParts] = repository.repo_id.split('/');
  const name = nameParts.join('/') || owner;
  const commitSha = repository.commit_sha || '';
  return {
    id: repository.repo_id,
    name,
    owner: nameParts.length > 0 ? owner : 'Backend',
    url: repository.url || '',
    defaultBranch: 'indexed',
    selectedRef: {
      type: 'commit',
      label: commitSha ? commitSha.slice(0, 7) : 'indexed',
      value: commitSha || 'indexed',
    },
    commitSha: commitSha ? commitSha.slice(0, 7) : 'unknown',
    fullCommitSha: commitSha,
    lastIndexed: 'Available in backend dataset',
    healthScore: null,
    totalFiles: repository.file_count,
    totalSymbols: repository.symbol_count,
    totalDependencies: repository.relationship_count,
    status: 'Preview Ready',
    isDemo: false,
    languages: [],
  };
}

function loadInitialSettings(): RepoLensSettings {
  try {
    const raw = window.localStorage.getItem(SETTINGS_STORAGE_KEY);
    if (!raw) return DEFAULT_SETTINGS;
    return { ...DEFAULT_SETTINGS, ...JSON.parse(raw) };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export default function App() {
  const [activeSection, setActiveSection] = useState<NavigationSection>('overview');
  const [isFocusMode, setIsFocusMode] = useState<boolean>(false);
  const [moreMenuOpen, setMoreMenuOpen] = useState(false);
  const [copiedSummaryRecently, setCopiedSummaryRecently] = useState(false);
  const [isPaletteOpen, setIsPaletteOpen] = useState(false);
  const [activeRepo, setActiveRepo] = useState<RepositoryInfo>(DEMO_REPOSITORY);
  const [backendRepositories, setBackendRepositories] = useState<BackendRepository[]>([]);
  const [repositoryListError, setRepositoryListError] = useState<string | null>(null);
  const [settings, setSettings] = useState<RepoLensSettings>(loadInitialSettings);
  const [backendHealth, setBackendHealth] = useState<BackendHealthResponse | null>(null);
  const [focusGraphNodeId, setFocusGraphNodeId] = useState<string | null>(null);
  const [prefilledAssistantPrompt, setPrefilledAssistantPrompt] = useState<string | null>(null);
  const [isOverviewFullScreen, setIsOverviewFullScreen] = useState<boolean>(false);
  const [isTargetModalOpen, setIsTargetModalOpen] = useState<boolean>(false);
  const [isUploadModalOpen, setIsUploadModalOpen] = useState<boolean>(false);
  const [droppedArchiveFile, setDroppedArchiveFile] = useState<File | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState<boolean>(false);
  const [closeInspectorSignal, setCloseInspectorSignal] = useState<number>(0);
  const [openInspectorSignal, setOpenInspectorSignal] = useState<number>(0);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const copyTimerRef = useRef<number | null>(null);
  const jobTimersRef = useRef<number[]>([]);
  const ingestionRequestRef = useRef(0);
  const moreMenuRef = useRef<HTMLDivElement>(null);

  const [pipelineStages, setPipelineStages] = useState<PipelineStage[]>(OVERVIEW_PROGRESS_STAGES);
  const [analysisSummaryNote, setAnalysisSummaryNote] = useState<string>(
    '1 circular import flagged (dep_builder.py ↔ hybrid_rag.py) · 96.4% AST indexed'
  );
  const [jobState, setJobState] = useState<IndexingJobState>({
    job_id: 'job_84f91c2a',
    status: 'ready',
    current_stage: 'Graph-Assisted RAG Ready',
    progress_pct: 100,
    commit_sha:
      DEMO_REPOSITORY.fullCommitSha || 'a84f91c9e2b4d8173e81a4c2f90e5b12d3c47a10',
    started_at: 'Nov 28, 2026 · 19:42 UTC',
    error: null,
  });

  const clearJobTimers = useCallback(() => {
    jobTimersRef.current.forEach((id) => window.clearTimeout(id));
    jobTimersRef.current = [];
  }, []);

  useEffect(() => {
    return () => {
      clearJobTimers();
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, [clearJobTimers]);

  useEffect(() => {
    if (!moreMenuOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (moreMenuRef.current && !moreMenuRef.current.contains(e.target as Node)) {
        setMoreMenuOpen(false);
      }
    };
    window.addEventListener('mousedown', handlePointerDown);
    return () => {
      window.removeEventListener('mousedown', handlePointerDown);
    };
  }, [moreMenuOpen]);

  const showToast = useCallback((message: string) => {
    setToastMessage(message);
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => {
      setToastMessage(null);
      toastTimerRef.current = null;
    }, 2800);
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings));
    } catch {
      // Ignore storage errors in restricted environments
    }
  }, [settings]);

  useEffect(() => {
    let isCurrent = true;
    RepoLensApiService.listRepositories(settings.apiBaseUrl)
      .then((repositories) => {
        if (!isCurrent) return;
        setBackendRepositories(repositories);
        setRepositoryListError(null);
        if (repositories.length > 0) {
          setActiveRepo((current) =>
            current.isDemo ? mapBackendRepository(repositories[0]) : current
          );
        }
      })
      .catch((error: unknown) => {
        if (!isCurrent) return;
        setRepositoryListError(
          error instanceof Error ? error.message : 'Repository listing failed.'
        );
      });
    return () => {
      isCurrent = false;
    };
  }, [settings.apiBaseUrl]);

  const handleTogglePalette = useCallback(() => {
    setIsPaletteOpen((prev) => !prev);
  }, []);

  const handleClosePalette = useCallback(() => {
    setIsPaletteOpen(false);
  }, []);

  const handleEscape = useCallback(() => {
    if (isUploadModalOpen) {
      setIsUploadModalOpen(false);
      return;
    }
    if (isTargetModalOpen) {
      setIsTargetModalOpen(false);
      return;
    }
    if (moreMenuOpen) {
      setMoreMenuOpen(false);
      return;
    }
    if (isOverviewFullScreen) {
      setIsOverviewFullScreen(false);
      return;
    }
    setCloseInspectorSignal((prev) => prev + 1);
  }, [isUploadModalOpen, isTargetModalOpen, moreMenuOpen, isOverviewFullScreen]);

  const handleSelectSection = useCallback((section: NavigationSection) => {
    setActiveSection(section);
    setMoreMenuOpen(false);
    setIsOverviewFullScreen(false);
    if (section !== 'assistant') {
      setIsFocusMode(false);
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  const { pendingPrefix } = useKeyboardShortcuts({
    isPaletteOpen,
    hasActiveModal: isTargetModalOpen || isUploadModalOpen || moreMenuOpen,
    onTogglePalette: handleTogglePalette,
    onClosePalette: handleClosePalette,
    onEscape: handleEscape,
    onNavigate: handleSelectSection,
  });

  const handleUpdateTarget = useCallback((url: string, refOption: RepoRefOption) => {
    ingestionRequestRef.current += 1;
    setIsAnalyzing(false);
    const normalized = normalizeGitHubUrl(url) || url;
    const { repository, summaryNote } = buildFallbackRepositoryInfo(
      normalized,
      refOption.value,
      refOption.type
    );
    const fullSha =
      repository.fullCommitSha ||
      `${repository.commitSha}e2b4d8173e81a4c2f90e5b12d3c47a10`.slice(0, 40);
    setActiveRepo({ ...repository, fullCommitSha: fullSha });
    setAnalysisSummaryNote(summaryNote);
    setJobState((prev) => ({
      ...prev,
      status: 'ready',
      current_stage: 'Graph-Assisted RAG Ready',
      progress_pct: 100,
      commit_sha: fullSha,
      error: null,
    }));
  }, []);

  const handleSelectBackendRepository = useCallback((repository: BackendRepository) => {
    ingestionRequestRef.current += 1;
    setIsAnalyzing(false);
    setActiveRepo(mapBackendRepository(repository));
    setAnalysisSummaryNote('Repository metadata and indexed files are loaded from the backend.');
    setJobState((current) => ({
      ...current,
      job_id: 'backend-indexed-repository',
      status: 'ready',
      current_stage: 'Backend indexed repository selected',
      progress_pct: 100,
      commit_sha: repository.commit_sha || 'unknown',
      error: null,
    }));
    setIsTargetModalOpen(false);
  }, []);

  const handleRunAnalysis = useCallback(
    async (
      rawOrNormalizedUrl: string,
      refValue: string,
      refType: RefTargetType = 'branch',
      options?: { accessToken?: string; simulateError?: PipelineErrorCode }
    ) => {
      if (!options?.simulateError) {
        clearJobTimers();
        const requestId = ++ingestionRequestRef.current;
        const jobId = `job_${Math.random().toString(16).slice(2, 10)}`;
        const securityCheck = validateRepoUrlSecurity(rawOrNormalizedUrl);
        if (!securityCheck.ok || !securityCheck.normalizedUrl) {
          if (requestId === ingestionRequestRef.current) setIsAnalyzing(false);
          setJobState({
            job_id: jobId,
            status: 'failed',
            current_stage: 'GitHub URL validation failed',
            progress_pct: 0,
            commit_sha: 'Not available',
            started_at: 'Just now',
            error: securityCheck.error
              ? { ...securityCheck.error, job_id: jobId }
              : {
                  code: 'ssrf_blocked',
                  title: 'Invalid GitHub URL',
                  message: 'Enter a public https://github.com/owner/repository URL.',
                  job_id: jobId,
                },
          });
          return;
        }

        const cleanRef = refValue.trim() || undefined;
        setIsAnalyzing(true);
        setJobState({
          job_id: jobId,
          status: 'pending',
          current_stage: 'Validating repository and resolving ref',
          progress_pct: 10,
          commit_sha: 'Resolving...',
          started_at: 'Just now',
          error: null,
        });

        try {
          const response = await RepoLensApiService.ingestRepository(
            securityCheck.normalizedUrl,
            cleanRef,
            settings.apiBaseUrl
          );
          if (requestId !== ingestionRequestRef.current) return;
          const indexedRepository = response.repository;
          const mappedRepository = mapBackendRepository(indexedRepository);
          const fullCommitSha = indexedRepository.commit_sha || '';

          setBackendRepositories((current) => [
            indexedRepository,
            ...current.filter((item) => item.repo_id !== indexedRepository.repo_id),
          ]);
          setActiveRepo({
            ...mappedRepository,
            url: indexedRepository.url || securityCheck.normalizedUrl,
            selectedRef: {
              type: 'commit',
              label: fullCommitSha.slice(0, 7) || 'indexed',
              value: fullCommitSha || 'indexed',
            },
            commitSha: fullCommitSha.slice(0, 7) || 'unknown',
            fullCommitSha,
            lastIndexed: 'Indexed just now',
            status: 'Indexed',
          });
          setPipelineStages(
            OVERVIEW_PROGRESS_STAGES.map((stage) => ({
              ...stage,
              previewProgress: 100,
              status: 'preview',
            }))
          );
          setAnalysisSummaryNote(response.message);
          setJobState({
            job_id: response.job_id || jobId,
            status: 'ready',
            current_stage: 'Repository indexed and ready',
            progress_pct: 100,
            commit_sha: fullCommitSha,
            started_at: 'Just now',
            error: null,
          });
          setIsTargetModalOpen(false);
          showToast(response.message);
        } catch (error) {
          if (requestId !== ingestionRequestRef.current) return;
          const status = error instanceof BackendRequestError ? error.status : undefined;
          const code: PipelineErrorCode = status === 413 ? 'repo_too_large' : 'job_failed';
          const message = error instanceof Error ? error.message : 'Repository ingestion failed.';
          setJobState({
            job_id: jobId,
            status: 'failed',
            current_stage: 'Repository ingestion failed',
            progress_pct: 0,
            commit_sha: 'Not available',
            started_at: 'Just now',
            error: {
              code,
              title: code === 'repo_too_large' ? 'Repository exceeds indexing limits' : 'Repository ingestion failed',
              message,
              details: status ? `HTTP ${status}` : undefined,
              job_id: jobId,
            },
          });
        } finally {
          if (requestId === ingestionRequestRef.current) setIsAnalyzing(false);
        }
        return;
      }

      clearJobTimers();
      ingestionRequestRef.current += 1;
      const cleanRef = refValue.trim() || 'main';
      const jobId = `job_${Math.random().toString(16).slice(2, 10)}`;

      if (options?.simulateError === 'ssrf_blocked') {
        setJobState((prev) => ({
          ...prev,
          job_id: jobId,
          status: 'failed',
          current_stage: 'Security URL Guard Blocked',
          progress_pct: 0,
          started_at: 'Just now',
          error: {
            code: 'ssrf_blocked',
            title: 'SSRF / Invalid Protocol Blocked',
            message:
              'Blocked non-HTTPS or internal network locator prior to GitPython sandbox checkout.',
            details:
              'Step 3 security validator permits only public https://github.com/owner/repo URLs.',
            job_id: jobId,
          },
        }));
        setIsAnalyzing(false);
        return;
      }

      const securityCheck = validateRepoUrlSecurity(rawOrNormalizedUrl);
      if (!securityCheck.ok || !securityCheck.normalizedUrl) {
        setJobState((prev) => ({
          ...prev,
          job_id: jobId,
          status: 'failed',
          current_stage: 'Security URL Guard Blocked',
          progress_pct: 0,
          started_at: 'Just now',
          error: securityCheck.error
            ? { ...securityCheck.error, job_id: jobId }
            : {
                code: 'ssrf_blocked',
                title: 'SSRF / Invalid Protocol Blocked',
                message: 'Enter a valid public https://github.com/owner/repository URL.',
                job_id: jobId,
              },
        }));
        setIsAnalyzing(false);
        return;
      }

      const normalizedUrl = securityCheck.normalizedUrl;
      const fallback = buildFallbackRepositoryInfo(normalizedUrl, cleanRef, refType);
      const targetFullSha =
        fallback.repository.fullCommitSha ||
        (refType === 'commit' && cleanRef.length >= 12
          ? cleanRef.padEnd(40, '0').slice(0, 40)
          : `${fallback.repository.commitSha}e2b4d8173e81a4c2f90e5b12d3c47a10`.slice(0, 40));

      setIsAnalyzing(true);
      setActiveRepo((prev) => ({
        ...prev,
        owner: fallback.repository.owner,
        name: fallback.repository.name,
        url: normalizedUrl,
        selectedRef: {
          type: refType,
          label: cleanRef,
          value: cleanRef,
        },
      }));

      setJobState({
        job_id: jobId,
        status: 'pending',
        current_stage: 'Queued · URL & Ref Validation',
        progress_pct: 15,
        commit_sha: targetFullSha,
        started_at: 'Just now',
        error: null,
      });

      const t1 = window.setTimeout(() => {
        setJobState((prev) =>
          prev.job_id === jobId
            ? {
                ...prev,
                status: 'indexing',
                current_stage: 'Cloning & Checkout (GitPython)',
                progress_pct: 42,
              }
            : prev
        );
      }, 170);

      const t2 = window.setTimeout(() => {
        setJobState((prev) =>
          prev.job_id === jobId
            ? {
                ...prev,
                status: 'indexing',
                current_stage: 'Tree-sitter AST & Secret Scan',
                progress_pct: 74,
              }
            : prev
        );
      }, 360);
      jobTimersRef.current.push(t1, t2);

      await new Promise((resolve) => window.setTimeout(resolve, 620));

      clearJobTimers();

      const inferredErrorCode = options.simulateError;

      if (inferredErrorCode) {
        const errorCatalog: Record<PipelineErrorCode, PipelineErrorState> = {
          private_repo: {
            code: 'private_repo',
            title: 'Private Repository Access Required',
            message: `Authentication failed for ${fallback.repository.owner}/${fallback.repository.name}. Provide an ephemeral read-only token to retry.`,
            details:
              'HTTP 401/403 · Tokens are forwarded once in memory for checkout and never stored.',
            job_id: jobId,
          },
          repo_too_large: {
            code: 'repo_too_large',
            title: 'Repository Size Exceeds Limits',
            message: `${fallback.repository.owner}/${fallback.repository.name} exceeds the 250 MB / 5,000-file sandbox AST budget.`,
            details:
              'HTTP 413 · Scope down via branch/sub-archive ZIP upload or exclude generated artifacts.',
            job_id: jobId,
          },
          job_failed: {
            code: 'job_failed',
            title: 'Indexing Job Failed',
            message: `AST & NetworkX indexing failed for ${fallback.repository.owner}/${fallback.repository.name}@${cleanRef}.`,
            details: 'Retry the indexing job or switch to another repository snapshot.',
            job_id: jobId,
          },
          ssrf_blocked: {
            code: 'ssrf_blocked',
            title: 'SSRF / Invalid Protocol Blocked',
            message: 'Only public https://github.com/owner/repo URLs are allowed.',
            job_id: jobId,
          },
        };

        setJobState({
          job_id: jobId,
          status: 'failed',
          current_stage: 'Pipeline Halted',
          progress_pct: 42,
          commit_sha: targetFullSha,
          started_at: 'Just now',
          error: errorCatalog[inferredErrorCode],
        });
        setIsAnalyzing(false);
        return;
      }
    },
    [clearJobTimers, settings.apiBaseUrl, showToast]
  );

  const handleRefDropdownChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const selectedValue = e.target.value;
    if (selectedValue === '__switch_repo__') {
      setIsTargetModalOpen(true);
      return;
    }
    const matched = DEMO_REF_OPTIONS.find((opt) => opt.value === selectedValue);
    const refType: RefTargetType = matched?.type || 'branch';
    void handleRunAnalysis(activeRepo.url, selectedValue, refType);
  };

  const handleJumpToGraphNode = useCallback(
    (nodeId: string) => {
      setFocusGraphNodeId(nodeId);
      handleSelectSection('architecture');
    },
    [handleSelectSection]
  );

  const handleAskAssistantAboutNode = useCallback(
    (nodeLabel: string, filePath: string) => {
      setPrefilledAssistantPrompt(
        `Explain the architectural role and dependencies of ${nodeLabel} in ${filePath}.`
      );
      handleSelectSection('assistant');
    },
    [handleSelectSection]
  );

  const handleAskQuestionFromPalette = useCallback(
    (question: string) => {
      setPrefilledAssistantPrompt(question);
      handleSelectSection('assistant');
    },
    [handleSelectSection]
  );

  const handleSelectHistoryEntry = useCallback(
    (entry: HistoryEntry) => {
      ingestionRequestRef.current += 1;
      setIsAnalyzing(false);
      const [owner, name] = entry.repoName.includes('/')
        ? entry.repoName.split('/')
        : ['github', entry.repoName];

      const fullSha = `${entry.commitSha}e2b4d8173e81a4c2f90e5b12d3c47a10`.slice(0, 40);
      setActiveRepo((prev) => ({
        ...prev,
        owner,
        name,
        id: entry.id,
        url: entry.githubUrl,
        commitSha: entry.commitSha,
        fullCommitSha: fullSha,
        lastIndexed: entry.analyzedAt,
        healthScore: entry.healthScore || prev.healthScore,
        totalFiles: entry.indexedFiles || prev.totalFiles,
        totalSymbols: entry.symbolsCount || prev.totalSymbols,
        selectedRef: {
          type: 'branch',
          label: entry.branch,
          value: entry.branch,
        },
        status: entry.status === 'Warning' ? 'Warning' : 'Preview Ready',
      }));
      setJobState({
        job_id: `job_${entry.commitSha.slice(0, 7)}`,
        status: entry.status === 'Failed' ? 'failed' : 'ready',
        current_stage:
          entry.status === 'Failed' ? 'Pipeline Halted' : 'Graph-Assisted RAG Ready',
        progress_pct: entry.status === 'Failed' ? 42 : 100,
        commit_sha: fullSha,
        started_at: entry.analyzedAt,
        error: null,
      });
      handleSelectSection('overview');
    },
    [handleSelectSection]
  );

  const backendConnected = Boolean(backendHealth?.connected);
  const hasCycleFlag =
    activeRepo.status === 'Warning' || activeRepo.name === 'neural-gateway';

  const handleCopyShareable = async () => {
    const result = await copyShareableSummary(activeRepo, analysisSummaryNote);
    if (result.ok) {
      setCopiedSummaryRecently(true);
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = window.setTimeout(() => {
        setCopiedSummaryRecently(false);
      }, 2000);
    }
    showToast(result.message);
  };

  const availableRefOptions = DEMO_REF_OPTIONS.some(
    (opt) => opt.value === activeRepo.selectedRef.value
  )
    ? DEMO_REF_OPTIONS
    : [activeRepo.selectedRef, ...DEMO_REF_OPTIONS];

  const handleWorkspaceDragOver = useCallback(
    (e: React.DragEvent<HTMLDivElement>) => {
      if (e.dataTransfer?.types && Array.from(e.dataTransfer.types).includes('Files')) {
        e.preventDefault();
        if (!isUploadModalOpen) {
          setIsUploadModalOpen(true);
        }
      }
    },
    [isUploadModalOpen]
  );

  const handleWorkspaceDrop = useCallback((e: React.DragEvent<HTMLDivElement>) => {
    const file = e.dataTransfer?.files?.[0];
    if (file) {
      e.preventDefault();
      setDroppedArchiveFile(file);
      setIsUploadModalOpen(true);
    }
  }, []);

  return (
    <div
      onDragOver={handleWorkspaceDragOver}
      onDrop={handleWorkspaceDrop}
      className="relative min-h-screen w-full overflow-x-hidden bg-transparent text-[#0F172A]"
    >
      <AtmosphericBackground />

      {/* FLOATING FROSTED CAPSULE TOP NAVIGATION BAR */}
      <div className="fixed top-4 sm:top-5 inset-x-3 sm:inset-x-8 z-40 pointer-events-none">
        <header className="pointer-events-auto max-w-[1440px] mx-auto frosted-pill-bar rounded-full px-3 sm:px-5 h-14 sm:h-16 flex items-center justify-between gap-2 sm:gap-4">
          {/* Left: Brand Logo + Wide-Tracked REPOLENS */}
          <button
            type="button"
            onClick={() => handleSelectSection('overview')}
            className="flex items-center gap-2.5 pl-1.5 pr-2 py-1 rounded-full hover:bg-white/60 transition-colors shrink-0 cursor-pointer"
            title="Go to Home"
          >
            <BrandLogo className="w-7 h-7 shrink-0" />
            <span className="font-sans font-light uppercase tracking-[0.28em] text-xs sm:text-sm text-[#0F172A] leading-none">
              RepoLens
            </span>
          </button>

          {/* Center: Single-Line Navigation Pills */}
          <nav
            aria-label="Primary navigation"
            className="flex items-center gap-1 sm:gap-1.5 overflow-x-auto no-scrollbar touch-pan-x min-w-0 px-1"
          >
            {TOP_NAV_TABS.map((tab) => {
              const isActive = activeSection === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  aria-current={isActive ? 'page' : undefined}
                  onClick={() => handleSelectSection(tab.id)}
                  className={`spatial-nav-tab rounded-full px-3.5 sm:px-4 py-1.5 sm:py-2 whitespace-nowrap shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0B0F17] text-xs tracking-[0.04em] border transition-all duration-150 cursor-pointer ${
                    isActive
                      ? 'bg-white text-[#0F172A] font-semibold border-[#0F172A]/15 shadow-[0_2px_10px_rgba(15,23,42,0.10)]'
                      : 'border-transparent text-[#475569] hover:text-[#0F172A] hover:bg-white/45 font-normal'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </nav>

          {/* Right: Repo/Branch Dropdown (Expanded) + Search + Analyze Repo + Focus/Zen Toggle + Options */}
          <div className="flex items-center gap-2 shrink-0 relative">
            {/* Simple Repo / Branch Dropdown (hidden in Focus/Zen Mode to keep top bar minimal) */}
            {!isFocusMode && (
              <div className="hidden md:flex items-center h-9 rounded-full bg-white/75 border border-slate-200/80 px-3 gap-1.5 transition-all duration-200">
                <GitBranch className="w-3.5 h-3.5 text-[#2563EB] shrink-0" />
                <select
                  aria-label="Switch repository branch, tag, or commit"
                  value={activeRepo.selectedRef.value}
                  onChange={handleRefDropdownChange}
                  className="bg-transparent text-xs font-mono text-[#0F172A] focus:outline-none max-w-[165px] cursor-pointer"
                >
                  {availableRefOptions.map((opt) => (
                    <option
                      key={`${opt.type}-${opt.value}`}
                      value={opt.value}
                      className="bg-white text-[#0F172A]"
                    >
                      {activeRepo.name} · {opt.label}
                    </option>
                  ))}
                  <option value="__switch_repo__" className="bg-white text-[#2563EB]">
                    Switch repository…
                  </option>
                </select>
              </div>
            )}

            {/* Search / Command Palette Trigger */}
            <button
              type="button"
              onClick={() => setIsPaletteOpen(true)}
              title="Search & Command Palette (Ctrl+K)"
              aria-label="Open Command Palette"
              className="h-9 px-3 rounded-full bg-white/75 hover:bg-white border border-slate-200/80 inline-flex items-center gap-2 text-xs text-[#0F172A] whitespace-nowrap shrink-0 transition-colors cursor-pointer"
            >
              <Search className="w-3.5 h-3.5 text-[#475569] shrink-0" />
              <span className="hidden md:inline text-[11px] font-medium">Search</span>
              <kbd className="hidden lg:inline-flex px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 text-[#475569] font-mono text-[9px]">
                ⌘K
              </kbd>
            </button>

            {/* Primary High-Contrast Obsidian Pill CTA ("Analyze Repo") */}
            <button
              type="button"
              onClick={() => {
                setMoreMenuOpen(false);
                setIsTargetModalOpen(true);
              }}
              className="h-9 sm:h-10 px-4 sm:px-5 rounded-full bg-[#0B0F17] hover:bg-[#1E293B] text-white inline-flex items-center gap-2 text-[11px] font-medium tracking-[0.06em] whitespace-nowrap shadow-sm transition-colors cursor-pointer"
            >
              <Play className="w-3 h-3 fill-current shrink-0" />
              <span className="hidden sm:inline">Analyze Repo</span>
              <span className="sm:hidden">Analyze</span>
            </button>

            {/* Focus / Zen Mode Toggle Button */}
            <button
              type="button"
              onClick={() => {
                setMoreMenuOpen(false);
                setIsFocusMode((prev) => {
                  const next = !prev;
                  if (next) {
                    setActiveSection('assistant');
                  }
                  return next;
                });
              }}
              aria-pressed={isFocusMode}
              title={
                isFocusMode
                  ? 'Expand telemetry sidebar and workspace cards'
                  : 'Collapse into minimal Focus / Zen Mode'
              }
              aria-label={isFocusMode ? 'Exit Zen Mode' : 'Enter Zen Mode'}
              className={`h-9 px-3 rounded-full border inline-flex items-center gap-1.5 text-[11px] font-medium whitespace-nowrap shrink-0 transition-all duration-200 cursor-pointer ${
                isFocusMode
                  ? 'border-[#0B0F17]/15 bg-white/95 text-[#0F172A] shadow-xs hover:bg-white'
                  : 'border-slate-200/80 bg-white/75 text-[#475569] hover:bg-white hover:text-[#0F172A]'
              }`}
            >
              {isFocusMode ? (
                <Eye className="w-3.5 h-3.5 text-[#2563EB] shrink-0" />
              ) : (
                <EyeOff className="w-3.5 h-3.5 text-[#475569] shrink-0" />
              )}
              <span className="hidden sm:inline">{isFocusMode ? 'Zen Mode' : 'Focus'}</span>
            </button>

            {/* More Options Menu */}
            <div ref={moreMenuRef} className="relative">
              <button
                type="button"
                onClick={() => {
                  setMoreMenuOpen((prev) => !prev);
                }}
                title="Workspace Options"
                aria-label="More workspace options"
                aria-expanded={moreMenuOpen}
                aria-haspopup="menu"
                className={`w-9 h-9 rounded-full flex items-center justify-center transition-colors shrink-0 relative border cursor-pointer ${
                  moreMenuOpen
                    ? 'border-[#0B0F17] bg-[#0B0F17] text-white'
                    : 'border-slate-200/80 bg-white/75 text-[#0F172A] hover:bg-white'
                }`}
              >
                <MoreHorizontal className="w-4 h-4" />
                {hasCycleFlag && (
                  <span
                    className="absolute top-1.5 right-1.5 w-1.5 h-1.5 rounded-full bg-red-600"
                    aria-hidden="true"
                  />
                )}
              </button>

              {moreMenuOpen && (
                <div
                  role="menu"
                  aria-label="Workspace options"
                  className="fixed inset-x-4 top-20 sm:inset-x-auto sm:absolute sm:right-0 sm:top-12 sm:w-72 rounded-2xl bg-white/95 backdrop-blur-2xl border border-white shadow-[0_24px_60px_-16px_rgba(15,23,42,0.24)] p-2 z-50 space-y-1 text-[#0F172A]"
                >
                  <div className="px-3 py-2 text-[9px] font-mono uppercase tracking-[0.18em] text-[#64748B] border-b border-slate-200">
                    Repository &amp; Actions
                  </div>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setMoreMenuOpen(false);
                      setIsTargetModalOpen(true);
                    }}
                    className="w-full px-3 py-2.5 rounded-xl hover:bg-slate-100 text-left flex items-center justify-between gap-2 text-xs text-[#0F172A] transition-colors"
                  >
                    <span className="flex items-center gap-2.5 min-w-0">
                      <FolderGit2 className="w-4 h-4 text-[#2563EB] shrink-0" />
                      <span className="truncate font-medium">
                        {activeRepo.owner}/{activeRepo.name}
                      </span>
                    </span>
                    <span className="font-mono text-[10px] uppercase text-[#2563EB] shrink-0">
                      Switch
                    </span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setMoreMenuOpen(false);
                      setIsUploadModalOpen(true);
                    }}
                    className="w-full px-3 py-2.5 rounded-xl hover:bg-slate-100 text-left flex items-center gap-2.5 text-xs text-[#0F172A] transition-colors"
                  >
                    <UploadCloud className="w-4 h-4 text-[#2563EB] shrink-0" />
                    <span>Upload Local ZIP</span>
                  </button>

                  <div className="my-1 border-t border-slate-200" />
                  <div className="px-3 py-1.5 text-[9px] font-mono uppercase tracking-[0.18em] text-[#64748B]">
                    Export Report
                  </div>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      const msg = downloadJsonSummary(activeRepo, analysisSummaryNote);
                      setMoreMenuOpen(false);
                      showToast(msg);
                    }}
                    className="w-full px-3 py-2 rounded-xl hover:bg-slate-100 text-left flex items-center gap-2.5 text-xs text-[#0F172A] transition-colors"
                  >
                    <FileJson className="w-4 h-4 text-[#475569] shrink-0" />
                    <span>Download JSON Summary</span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      const msg = downloadMarkdownReport(activeRepo, analysisSummaryNote);
                      setMoreMenuOpen(false);
                      showToast(msg);
                    }}
                    className="w-full px-3 py-2 rounded-xl hover:bg-slate-100 text-left flex items-center gap-2.5 text-xs text-[#0F172A] transition-colors"
                  >
                    <FileText className="w-4 h-4 text-[#475569] shrink-0" />
                    <span>Download Markdown Report</span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      void handleCopyShareable();
                    }}
                    className="w-full px-3 py-2 rounded-xl hover:bg-slate-100 text-left flex items-center justify-between gap-2 text-xs text-[#0F172A] transition-colors"
                  >
                    <span className="flex items-center gap-2.5">
                      {copiedSummaryRecently ? (
                        <Check className="w-4 h-4 text-emerald-600 shrink-0" />
                      ) : (
                        <Copy className="w-4 h-4 text-[#475569] shrink-0" />
                      )}
                      <span>Copy Shareable Summary</span>
                    </span>
                    {copiedSummaryRecently && (
                      <span className="font-mono text-[10px] uppercase rounded-full border border-emerald-200 bg-emerald-50 text-emerald-700 px-2 py-0.5">
                        Copied
                      </span>
                    )}
                  </button>

                  <div className="my-1 border-t border-slate-200" />

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => handleSelectSection('history')}
                    className="w-full px-3 py-2 rounded-xl hover:bg-slate-100 text-left flex items-center gap-2.5 text-xs text-[#0F172A] transition-colors"
                  >
                    <History className="w-4 h-4 text-[#475569] shrink-0" />
                    <span>Analysis History</span>
                  </button>

                  {hasCycleFlag && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => handleSelectSection('architecture')}
                      className="w-full px-3 py-2 rounded-xl hover:bg-slate-100 text-left flex items-center justify-between gap-2 text-xs text-[#0F172A] transition-colors"
                    >
                      <span className="flex items-center gap-2.5">
                        <Bell className="w-4 h-4 text-red-600 shrink-0" />
                        <span>Alerts · 1 Cycle Flagged</span>
                      </span>
                      <span className="font-mono text-[10px] uppercase text-red-600 font-medium">
                        View
                      </span>
                    </button>
                  )}

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => handleSelectSection('settings')}
                    className="w-full px-3 py-2 rounded-xl hover:bg-slate-100 text-left flex items-center gap-2.5 text-xs text-[#0F172A] transition-colors"
                  >
                    <Settings className="w-4 h-4 text-[#475569] shrink-0" />
                    <span>Settings</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>
      </div>

      {/* HERO STAGE: Shown only when expanded on Home/Overview */}
      {!isFocusMode && activeSection === 'overview' && (
        <div className="relative z-10">
          <HeroStage />
        </div>
      )}

      {/* MAIN REPOLENS WORKSPACE */}
      <div
        className={`relative z-10 w-full max-w-[1540px] mx-auto px-4 sm:px-8 lg:px-12 scroll-mt-4 transition-all duration-200 ease-out ${
          isFocusMode
            ? 'pt-20 sm:pt-24 pb-8'
            : activeSection === 'overview'
              ? 'pt-6 sm:pt-10 pb-16'
              : 'pt-24 sm:pt-28 pb-16'
        }`}
      >
        <div className="flex flex-col lg:flex-row items-stretch min-h-[calc(100vh-8rem)] transition-all duration-200 ease-out">
          {/* LEFT REPOSITORY TELEMETRY SIDEBAR: Rendered ONLY on Home (overview) view when not collapsed */}
          {activeSection === 'overview' && !isFocusMode && (
            <Sidebar
              collapsed={false}
              activeRepo={activeRepo}
              jobState={jobState}
              isAnalyzing={isAnalyzing}
              onOpenTargetModal={() => setIsTargetModalOpen(true)}
              onReRunAnalysis={() =>
                void handleRunAnalysis(
                  activeRepo.url,
                  activeRepo.selectedRef.value,
                  activeRepo.selectedRef.type
                )
              }
            />
          )}

          {/* MAIN WORKSPACE CONTENT (Full-width centered on inner views) */}
          <div className="w-full flex-1 min-w-0 flex flex-col gap-5 sm:gap-6 transition-all duration-200 ease-out">
            {/* GLOBAL PIPELINE ERROR BANNER */}
            {!isTargetModalOpen && jobState.status === 'failed' && jobState.error && (
              <PipelineErrorBanner
                error={jobState.error}
                onRetry={(token) =>
                  void handleRunAnalysis(
                    activeRepo.url,
                    activeRepo.selectedRef.value,
                    activeRepo.selectedRef.type,
                    token ? { accessToken: token } : undefined
                  )
                }
                onSwitchRepo={() => setIsTargetModalOpen(true)}
                onDismiss={() =>
                  setJobState((prev) => ({
                    ...prev,
                    status: 'ready',
                    current_stage: 'Graph-Assisted RAG Ready',
                    progress_pct: 100,
                    error: null,
                  }))
                }
              />
            )}

            {/* MAIN VIEWPORT SHELL (borderless in Zen Mode, frosted shell when expanded) */}
            <main
              className={`relative overflow-hidden flex flex-col transition-all duration-200 ease-out ${
                isOverviewFullScreen && activeSection === 'overview'
                  ? 'spatial-viewport-shell fixed inset-4 sm:inset-8 z-50'
                  : isFocusMode && activeSection === 'assistant'
                    ? 'flex-1 min-w-0 bg-transparent border-transparent shadow-none'
                    : 'spatial-viewport-shell flex-1 min-w-0'
              }`}
            >
              <AnimatePresence mode="wait" initial={false}>
                <motion.div
                  key={activeSection}
                  initial={{ opacity: 0, y: 10, scale: 0.994 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: -8, scale: 0.996 }}
                  transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
                  className="flex-1 h-full flex flex-col"
                >
                  {activeSection === 'overview' && (
                    <OverviewView
                      activeRepo={activeRepo}
                      apiBaseUrl={settings.apiBaseUrl}
                      backendConnected={backendConnected}
                      isAnalyzing={isAnalyzing}
                      analysisSummaryNote={analysisSummaryNote}
                      pipelineStages={pipelineStages}
                      jobState={jobState}
                      isFullScreen={isOverviewFullScreen}
                      closeInspectorSignal={closeInspectorSignal}
                      openInspectorSignal={openInspectorSignal}
                      onToggleFullScreen={() => setIsOverviewFullScreen((prev) => !prev)}
                      onOpenTargetModal={() => setIsTargetModalOpen(true)}
                      onRetryJob={(token) =>
                        void handleRunAnalysis(
                          activeRepo.url,
                          activeRepo.selectedRef.value,
                          activeRepo.selectedRef.type,
                          token ? { accessToken: token } : undefined
                        )
                      }
                      onDismissJobError={() =>
                        setJobState((prev) => ({
                          ...prev,
                          status: 'ready',
                          current_stage: 'Graph-Assisted RAG Ready',
                          progress_pct: 100,
                          error: null,
                        }))
                      }
                      onNavigate={handleSelectSection}
                      onInspectGraphNode={handleJumpToGraphNode}
                      onUpdateTarget={handleUpdateTarget}
                    />
                  )}

                  {activeSection === 'analysis' && (
                    <div className="p-7 sm:p-10 lg:p-12 h-full flex flex-col min-w-0">
                      <RepositoryAnalysisView
                        activeRepo={activeRepo}
                        apiBaseUrl={settings.apiBaseUrl}
                        isAnalyzing={isAnalyzing}
                        analysisSummaryNote={analysisSummaryNote}
                        onOpenTargetModal={() => setIsTargetModalOpen(true)}
                        onInspectNodeInGraph={handleJumpToGraphNode}
                      />
                    </div>
                  )}

                  {activeSection === 'architecture' && (
                    <div className="h-full flex-1 flex flex-col min-w-0">
                      <ArchitectureExplorerView
                        activeRepo={activeRepo}
                        apiBaseUrl={settings.apiBaseUrl}
                        isAnalyzing={isAnalyzing}
                        closeInspectorSignal={closeInspectorSignal}
                        openInspectorSignal={openInspectorSignal}
                        onOpenTargetModal={() => setIsTargetModalOpen(true)}
                        initialFocusNodeId={focusGraphNodeId}
                        onClearInitialFocus={() => setFocusGraphNodeId(null)}
                        onAskAssistantAboutNode={handleAskAssistantAboutNode}
                      />
                    </div>
                  )}

                  {activeSection === 'assistant' && (
                    <div className="h-full flex-1 flex flex-col min-w-0">
                      <AiAssistantView
                        activeRepo={activeRepo}
                        apiBaseUrl={settings.apiBaseUrl}
                        graphHopDepth={settings.graphHopDepth}
                        isFocusMode={isFocusMode}
                        prefilledPrompt={prefilledAssistantPrompt}
                        onClearPrefilledPrompt={() => setPrefilledAssistantPrompt(null)}
                        onJumpToGraphNode={handleJumpToGraphNode}
                      />
                    </div>
                  )}

                  {activeSection === 'history' && (
                    <div className="p-7 sm:p-10 lg:p-12 min-w-0">
                      <HistoryView onSelectHistoryEntry={handleSelectHistoryEntry} />
                    </div>
                  )}

                  {activeSection === 'settings' && (
                    <div className="p-7 sm:p-10 lg:p-12 min-w-0">
                      <SettingsView
                        settings={settings}
                        onUpdateSettings={setSettings}
                        backendHealth={backendHealth}
                        onHealthChecked={setBackendHealth}
                      />
                    </div>
                  )}
                </motion.div>
              </AnimatePresence>
            </main>
          </div>
        </div>
      </div>

      <TargetRepoModal
        isOpen={isTargetModalOpen}
        activeRepo={activeRepo}
        jobState={jobState}
        isAnalyzing={isAnalyzing}
        backendRepositories={backendRepositories}
        repositoryListError={repositoryListError}
        onSelectBackendRepository={handleSelectBackendRepository}
        onDismissJobError={() =>
          setJobState((current) => ({ ...current, status: 'ready', error: null }))
        }
        onClose={() => setIsTargetModalOpen(false)}
        onOpenUploadZip={() => setIsUploadModalOpen(true)}
        onRunAnalysis={handleRunAnalysis}
      />

      <UploadZipModal
        isOpen={isUploadModalOpen}
        initialDroppedFile={droppedArchiveFile}
        onClearInitialFile={() => setDroppedArchiveFile(null)}
        onClose={() => setIsUploadModalOpen(false)}
      />

      <CommandPalette
        isOpen={isPaletteOpen}
        pendingPrefix={pendingPrefix}
        activeSection={activeSection}
        onClose={handleClosePalette}
        onNavigate={handleSelectSection}
        onJumpToGraphNode={handleJumpToGraphNode}
        onRunRepositoryScan={() => {
          void handleRunAnalysis(
            activeRepo.url,
            activeRepo.selectedRef.value,
            activeRepo.selectedRef.type
          );
        }}
        onOpenTargetRepo={() => setIsTargetModalOpen(true)}
        onOpenUploadZip={() => setIsUploadModalOpen(true)}
        onToggleFullCanvas={() => {
          handleSelectSection('overview');
          setIsOverviewFullScreen((prev) => !prev);
        }}
        onOpenNodeInspector={() => {
          if (activeSection !== 'overview' && activeSection !== 'architecture') {
            handleSelectSection('overview');
          }
          setOpenInspectorSignal((prev) => prev + 1);
        }}
        onAskQuestion={handleAskQuestionFromPalette}
      />

      {/* Confirmation Toast */}
      <AnimatePresence>
        {toastMessage && (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            transition={{ duration: 0.25 }}
            role="status"
            aria-live="polite"
            className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 px-5 py-2.5 rounded-full bg-[#0B0F17] text-white text-xs inline-flex items-center gap-2.5 max-w-[90vw] shadow-lg"
          >
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
            <span className="truncate tracking-wide">{toastMessage}</span>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
