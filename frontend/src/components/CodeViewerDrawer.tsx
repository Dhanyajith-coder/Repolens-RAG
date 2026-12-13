import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  FileCode2,
  Network,
  ShieldCheck,
  X,
} from 'lucide-react';
import { redactSecrets } from '../data/demoSourceFiles';
import { RepoLensApiService, type BackendFileContent } from '../services/api';
import { StructuredCitation } from '../types/repolens';

interface CodeViewerDrawerProps {
  citation: StructuredCitation | null;
  repoId: string;
  apiBaseUrl: string;
  commitSha: string;
  onClose: () => void;
  onInspectInGraph?: (nodeId: string) => void;
}

export function getValidCitationLineRange(
  lineRange: [number, number] | null | undefined,
  sourceContent: string | null
): [number, number] | null {
  if (
    sourceContent === null ||
    !Array.isArray(lineRange) ||
    lineRange.length !== 2
  ) {
    return null;
  }

  const [startLine, endLine] = lineRange;
  const sourceLineCount =
    sourceContent.length === 0
      ? 0
      : sourceContent.split(/\r?\n/).length - (/\r?\n$/.test(sourceContent) ? 1 : 0);

  return Number.isInteger(startLine) &&
    startLine > 0 &&
    Number.isInteger(endLine) &&
    endLine >= startLine &&
    endLine <= sourceLineCount
    ? lineRange
    : null;
}

export const CodeViewerDrawer: React.FC<CodeViewerDrawerProps> = ({
  citation,
  repoId,
  apiBaseUrl,
  commitSha,
  onClose,
  onInspectInGraph,
}) => {
  const firstHighlightedLineRef = useRef<HTMLDivElement>(null);
  const [loadedSource, setLoadedSource] = useState<
    (BackendFileContent & { repoId: string; filePath: string }) | null
  >(null);
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const loadedFileMatchesCitation =
    loadedSource?.repoId === repoId && loadedSource.filePath === citation?.file_path;
  const sourceAvailable = loadedFileMatchesCitation && loadedSource.source_available;
  const sourceContent = sourceAvailable ? loadedSource.content : null;
  const indexedChunks = loadedFileMatchesCitation ? loadedSource.chunks : [];
  const selectedChunkMatchesSource = indexedChunks.some(
    (chunk) => chunk.chunk_id === citation?.chunk_id && chunk.source_lines_match === true
  );
  const displayedCitationStatus = sourceAvailable && !selectedChunkMatchesSource
    ? 'invalid'
    : citation?.status;
  const validLineRange = selectedChunkMatchesSource
    ? getValidCitationLineRange(citation?.line_range, sourceContent)
    : null;

  useEffect(() => {
    if (!citation) return;
    let isCurrent = true;
    setLoadedSource(null);
    setLoadError(null);
    setIsLoading(true);
    RepoLensApiService.fetchRepositoryFile(repoId, citation.file_path, apiBaseUrl)
      .then((response) => {
        if (isCurrent) {
          setLoadedSource({
            ...response,
            repoId,
            filePath: citation.file_path,
          });
        }
      })
      .catch((error: unknown) => {
        if (isCurrent) {
          setLoadError(error instanceof Error ? error.message : 'File content could not be loaded.');
        }
      })
      .finally(() => {
        if (isCurrent) setIsLoading(false);
      });
    return () => {
      isCurrent = false;
    };
  }, [citation, repoId, apiBaseUrl]);

  const redactedSource = useMemo(
    () => (sourceContent === null ? null : redactSecrets(sourceContent)),
    [sourceContent]
  );
  const lines = redactedSource?.sanitized.split(/\r?\n/) || [];
  const language = citation?.file_path.split('.').pop()?.toUpperCase() || 'TEXT';

  useEffect(() => {
    if (!citation || !redactedSource) return;
    const timer = window.setTimeout(() => {
      firstHighlightedLineRef.current?.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      });
    }, 120);
    return () => window.clearTimeout(timer);
  }, [citation, redactedSource]);

  return (
    <AnimatePresence>
      {citation && (
        <motion.aside
          key={`${citation.chunk_id}-${citation.file_path}`}
          initial={{ x: 40, opacity: 0, filter: 'blur(3px)' }}
          animate={{ x: 0, opacity: 1, filter: 'blur(0px)' }}
          exit={{ x: 40, opacity: 0, filter: 'blur(2px)' }}
          transition={{ duration: 0.36, ease: [0.22, 1, 0.36, 1] }}
          role="dialog"
          aria-label="Grounded Code Viewer"
          className="fixed inset-y-4 right-4 left-4 sm:left-auto sm:w-[560px] lg:w-[640px] z-50 rounded-2xl bg-white/90 backdrop-blur-2xl border border-white/95 shadow-[0_24px_64px_-16px_rgba(15,23,42,0.28)] flex flex-col overflow-hidden text-[#0F172A]"
        >
          {/* Header */}
          <div className="px-6 py-5 bg-white/80 border-b border-slate-200/80 flex items-start justify-between gap-4 shrink-0">
            <div className="min-w-0 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono">
                <span className="px-2.5 py-0.5 rounded-full bg-slate-900 text-white uppercase tracking-[0.12em]">
                  {citation.chunk_id}
                </span>
                <span
                  className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full border uppercase tracking-[0.12em] ${
                    displayedCitationStatus === 'valid'
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : displayedCitationStatus === 'invalid'
                        ? 'border-red-200 bg-red-50 text-red-700'
                        : displayedCitationStatus === 'unreferenced'
                          ? 'border-slate-200 bg-slate-50 text-slate-600'
                          : 'border-amber-200 bg-amber-50 text-amber-800'
                  }`}
                >
                  {displayedCitationStatus === 'valid' ? (
                    <CheckCircle2 className="w-3 h-3" />
                  ) : displayedCitationStatus === 'invalid' ? (
                    <AlertTriangle className="w-3 h-3" />
                  ) : (
                    <Circle className="w-3 h-3" />
                  )}
                  <span>{displayedCitationStatus}</span>
                </span>
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-[#334155]">
                  <ShieldCheck className="w-3 h-3 text-[#2563EB]" />
                  <span>[REDACTED] Guard Active</span>
                </span>
              </div>

              <div className="flex items-center gap-2 font-mono text-sm font-medium text-[#0F172A] truncate">
                <FileCode2 className="w-4 h-4 text-[#2563EB] shrink-0" />
                <span className="truncate">{citation.file_path}</span>
              </div>

              <div className="text-[11px] font-mono text-[#475569]">
                {!isLoading && !loadError && loadedFileMatchesCitation && !sourceAvailable
                  ? 'Original source unavailable · indexed ranges are unverified'
                  : sourceAvailable && !selectedChunkMatchesSource
                    ? 'Indexed citation does not match source lines'
                    : validLineRange
                    ? `Highlighted Lines ${validLineRange[0]}–${validLineRange[1]}`
                    : sourceContent === null && !loadError
                      ? 'Checking line range…'
                      : 'Line range unavailable'}{' '}
                · Commit {commitSha.slice(0, 12)} ·{' '}
                {language}
                {(redactedSource?.redactedCount || 0) > 0 && (
                  <span className="ml-2 text-red-600 font-medium">
                    ({redactedSource?.redactedCount} secret
                    {redactedSource?.redactedCount === 1 ? '' : 's'} masked)
                  </span>
                )}
              </div>
            </div>

            <button
              type="button"
              onClick={onClose}
              aria-label="Close Code Viewer"
              className="w-8 h-8 rounded-full border border-slate-200 bg-white hover:bg-slate-100 text-[#0F172A] flex items-center justify-center shrink-0 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {displayedCitationStatus === 'invalid' && (
            <div className="px-6 py-3 bg-red-50 text-red-900 border-b border-red-200 text-xs flex items-center gap-2 shrink-0">
              <AlertTriangle className="w-4 h-4 text-red-600 shrink-0" />
              <span>
                <strong className="font-mono uppercase">{displayedCitationStatus}</strong>{' '}
                {sourceAvailable
                  ? 'The indexed citation does not match the verified source lines.'
                  : 'Verify the source directly before relying on it.'}
              </span>
            </div>
          )}

          {sourceAvailable && !selectedChunkMatchesSource && (
            <div
              role="alert"
              className="px-6 py-3 bg-amber-50 text-amber-950 border-b border-amber-200 text-xs"
            >
              The indexed chunk does not match this file at its recorded line range. The source is shown without a citation highlight.
            </div>
          )}

          {/* Line-Numbered Dark Slate Code Well for High Syntax Contrast */}
          <div className="flex-1 min-h-0 overflow-auto bg-[#0F172A] p-4 sm:p-5 font-mono text-xs leading-relaxed">
            <div className="rounded-xl border border-slate-700/80 bg-[#0B1220] overflow-hidden">
              {isLoading ? (
                <div className="p-5 text-slate-300">Loading file content…</div>
              ) : loadError ? (
                <div role="alert" className="p-5 text-red-300">{loadError}</div>
              ) : loadedFileMatchesCitation && !sourceAvailable ? (
                <div className="space-y-4 p-4">
                  <div
                    role="status"
                    className="rounded-lg border border-amber-700/70 bg-amber-950/60 p-3 text-amber-100"
                  >
                    The original source file is unavailable. These indexed excerpts do not verify the recorded line ranges.
                  </div>
                  {indexedChunks.map((chunk) => {
                    const excerpt = redactSecrets(chunk.content);
                    const storedLineCount =
                      chunk.content.length === 0
                        ? 0
                        : chunk.content.split(/\r?\n/).length -
                          (/\r?\n$/.test(chunk.content) ? 1 : 0);
                    const declaredLineCount = chunk.end_line - chunk.start_line + 1;
                    const isSelectedChunk = chunk.chunk_id === citation.chunk_id;

                    return (
                      <section
                        key={chunk.chunk_id}
                        className={`overflow-hidden rounded-lg border ${
                          isSelectedChunk
                            ? 'border-sky-500/80'
                            : 'border-slate-700/80'
                        }`}
                      >
                        <div className="border-b border-slate-700/80 bg-[#0B1220] px-3 py-2 text-[10px] text-slate-300">
                          {chunk.chunk_id} · recorded L{chunk.start_line}–{chunk.end_line} ·{' '}
                          {storedLineCount} stored lines for {declaredLineCount} declared lines
                        </div>
                        <pre className="overflow-x-auto p-3 text-slate-200">
                          <code>{excerpt.sanitized || ' '}</code>
                        </pre>
                      </section>
                    );
                  })}
                </div>
              ) : (
                lines.map((lineText, idx) => {
                const lineNumber = idx + 1;
                const isHighlighted = validLineRange !== null &&
                  lineNumber >= validLineRange[0] &&
                  lineNumber <= validLineRange[1];
                const isFirstHighlight = validLineRange !== null &&
                  lineNumber === validLineRange[0];

                return (
                  <div
                    key={lineNumber}
                    ref={isFirstHighlight ? firstHighlightedLineRef : undefined}
                    className={`flex items-stretch border-b border-slate-800/80 last:border-b-0 ${
                      isHighlighted
                        ? 'bg-[#2563EB]/20 text-white'
                        : 'text-slate-300 hover:bg-slate-800/45'
                    }`}
                  >
                    <span
                      className={`w-12 shrink-0 select-none text-right pr-3 py-1 border-r border-slate-800 tabular-nums ${
                        isHighlighted ? 'text-sky-300 font-semibold' : 'text-slate-500'
                      }`}
                    >
                      {lineNumber}
                    </span>
                    <pre className="flex-1 px-4 py-1 whitespace-pre overflow-x-auto">
                      <code>{lineText || ' '}</code>
                    </pre>
                  </div>
                );
                })
              )}
            </div>
          </div>

          {/* Footer Actions */}
          <div className="px-6 py-4 bg-white/85 border-t border-slate-200/80 flex items-center justify-between gap-3 shrink-0">
            <span className="text-[11px] font-normal text-[#475569]">
              Commit-scoped snapshot · Secret values masked before display
            </span>
            {citation.node_id && onInspectInGraph && (
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onInspectInGraph(citation.node_id!);
                }}
                className="px-4 py-2 metallic-cta text-[10px] font-mono uppercase tracking-[0.14em] inline-flex items-center gap-1.5"
              >
                <Network className="w-3.5 h-3.5" />
                <span>Inspect Node</span>
              </button>
            )}
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  );
};
