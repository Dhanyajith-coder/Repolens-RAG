import React, { useEffect, useRef, useState } from 'react';
import { Check, Copy, Download, FileJson, FileText } from 'lucide-react';
import { RepositoryInfo } from '../types/repolens';
import {
  copyShareableSummary,
  downloadJsonSummary,
  downloadMarkdownReport,
} from '../utils/exportReport';

interface ExportReportMenuProps {
  activeRepo: RepositoryInfo;
  analysisSummaryNote: string;
  onFeedback?: (message: string) => void;
}

export const ExportReportMenu: React.FC<ExportReportMenuProps> = ({
  activeRepo,
  analysisSummaryNote,
  onFeedback,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [copiedRecently, setCopiedRecently] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsOpen(false);
      }
    };
    window.addEventListener('mousedown', handlePointerDown);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('mousedown', handlePointerDown);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen]);

  const handleDownloadJson = () => {
    const msg = downloadJsonSummary(activeRepo, analysisSummaryNote);
    setIsOpen(false);
    onFeedback?.(msg);
  };

  const handleDownloadMarkdown = () => {
    const msg = downloadMarkdownReport(activeRepo, analysisSummaryNote);
    setIsOpen(false);
    onFeedback?.(msg);
  };

  const handleCopySummary = async () => {
    const result = await copyShareableSummary(activeRepo, analysisSummaryNote);
    if (result.ok) {
      setCopiedRecently(true);
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = window.setTimeout(() => {
        setCopiedRecently(false);
      }, 2000);
    }
    onFeedback?.(result.message);
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        aria-haspopup="menu"
        title="Export Repository Report"
        className="h-10 px-4 hud-pill-btn inline-flex items-center gap-2 text-xs font-mono uppercase tracking-[0.14em]"
      >
        {copiedRecently ? (
          <>
            <Check className="w-3.5 h-3.5 text-emerald-600" />
            <span>Copied</span>
          </>
        ) : (
          <>
            <Download className="w-3.5 h-3.5 text-[#0F172A]" />
            <span>Export</span>
          </>
        )}
      </button>

      {isOpen && (
        <div
          role="menu"
          aria-label="Export report options"
          className="fixed inset-x-4 top-28 sm:inset-x-auto sm:absolute sm:right-0 sm:top-12 sm:w-64 rounded-2xl bg-white/95 backdrop-blur-2xl border border-white shadow-[0_20px_50px_-14px_rgba(15,23,42,0.22)] p-2 z-50 space-y-1 text-[#0F172A]"
        >
          <div className="px-3 py-1.5 text-[10px] font-mono uppercase tracking-[0.16em] text-[#64748B] border-b border-slate-200/80 mb-1">
            Export {activeRepo.name}
          </div>

          <button
            type="button"
            role="menuitem"
            onClick={handleDownloadJson}
            className="w-full px-3 py-2.5 rounded-xl hover:bg-slate-100 text-left flex items-center gap-2.5 text-xs text-[#0F172A] transition-colors"
          >
            <FileJson className="w-4 h-4 text-[#2563EB] shrink-0" />
            <div>
              <div className="font-medium">Download JSON Summary</div>
              <div className="text-[10px] text-[#64748B]">Metadata, metrics &amp; AST nodes</div>
            </div>
          </button>

          <button
            type="button"
            role="menuitem"
            onClick={handleDownloadMarkdown}
            className="w-full px-3 py-2.5 rounded-xl hover:bg-slate-100 text-left flex items-center gap-2.5 text-xs text-[#0F172A] transition-colors"
          >
            <FileText className="w-4 h-4 text-[#475569] shrink-0" />
            <div>
              <div className="font-medium">Download Markdown Report</div>
              <div className="text-[10px] text-[#64748B]">Formatted .md architecture brief</div>
            </div>
          </button>

          <button
            type="button"
            role="menuitem"
            onClick={handleCopySummary}
            className="w-full px-3 py-2.5 rounded-xl hover:bg-slate-100 text-left flex items-center justify-between gap-2 text-xs text-[#0F172A] transition-colors"
          >
            <span className="flex items-center gap-2.5">
              <Copy className="w-4 h-4 text-[#0F172A] shrink-0" />
              <span>
                <span className="block font-medium">Copy Shareable Summary</span>
                <span className="block text-[10px] text-[#64748B]">Clipboard text snapshot</span>
              </span>
            </span>
            {copiedRecently && (
              <span className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 font-mono text-[10px] text-emerald-700">
                Copied
              </span>
            )}
          </button>
        </div>
      )}
    </div>
  );
};
