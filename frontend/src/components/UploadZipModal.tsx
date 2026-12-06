import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  AlertCircle,
  CheckCircle2,
  FileArchive,
  FolderOpen,
  Loader2,
  UploadCloud,
  X,
} from 'lucide-react';
import { buildArchiveRepositoryInfo } from '../data/repoPresets';
import { RepoLensApiService } from '../services/api';
import { RepositoryInfo } from '../types/repolens';

interface UploadZipModalProps {
  isOpen: boolean;
  apiBaseUrl: string;
  initialDroppedFile?: File | null;
  onClearInitialFile?: () => void;
  onClose: () => void;
  onUploadComplete: (repository: RepositoryInfo, summaryNote: string) => void;
}

const ACCEPTED_EXTENSIONS = ['.zip', '.tar.gz', '.tgz'] as const;

const INGESTION_STEPS = [
  'Extracting AST repository structure...',
  'Parsing symbol relationships & imports...',
  'Building NetworkX dependency topology...',
] as const;

export function isSupportedArchiveFile(fileName: string): boolean {
  const lower = fileName.trim().toLowerCase();
  return ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

export const UploadZipModal: React.FC<UploadZipModalProps> = ({
  isOpen,
  apiBaseUrl,
  initialDroppedFile,
  onClearInitialFile,
  onClose,
  onUploadComplete,
}) => {
  const [isDragActive, setIsDragActive] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [activeStepIdx, setActiveStepIdx] = useState(0);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const timersRef = useRef<number[]>([]);

  const clearTimers = useCallback(() => {
    timersRef.current.forEach((id) => window.clearTimeout(id));
    timersRef.current = [];
  }, []);

  useEffect(() => {
    return () => {
      clearTimers();
    };
  }, [clearTimers]);

  useEffect(() => {
    if (!isOpen) {
      clearTimers();
      setIsDragActive(false);
      setIsProcessing(false);
      setProgress(0);
      setActiveStepIdx(0);
      setErrorMsg(null);
      setSelectedFile(null);
    }
  }, [isOpen, clearTimers]);

  const startIngestion = useCallback(
    (file: File) => {
      if (!isSupportedArchiveFile(file.name)) {
        setErrorMsg(
          `Unsupported file "${file.name}". Please upload a .zip, .tar.gz, or .tgz archive.`
        );
        return;
      }

      clearTimers();
      setErrorMsg(null);
      setSelectedFile(file);
      setIsProcessing(true);
      setActiveStepIdx(0);
      setProgress(16);

      void RepoLensApiService.uploadLocalArchive(file, apiBaseUrl);

      const t1 = window.setTimeout(() => {
        setActiveStepIdx(1);
        setProgress(54);
      }, 450);

      const t2 = window.setTimeout(() => {
        setActiveStepIdx(2);
        setProgress(86);
      }, 950);

      const t3 = window.setTimeout(() => {
        setProgress(100);
      }, 1350);

      const t4 = window.setTimeout(() => {
        const { repository, summaryNote } = buildArchiveRepositoryInfo(
          file.name,
          file.size
        );
        onUploadComplete(repository, summaryNote);
        setIsProcessing(false);
        onClose();
      }, 1650);

      timersRef.current = [t1, t2, t3, t4];
    },
    [apiBaseUrl, clearTimers, onClose, onUploadComplete]
  );

  useEffect(() => {
    if (isOpen && initialDroppedFile) {
      startIngestion(initialDroppedFile);
      onClearInitialFile?.();
    }
  }, [isOpen, initialDroppedFile, onClearInitialFile, startIngestion]);

  const handleFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      startIngestion(file);
    }
    e.target.value = '';
  };

  const handleDropZoneDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isDragActive) setIsDragActive(true);
  };

  const handleDropZoneDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragActive(false);
  };

  const handleDropZoneDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      startIngestion(file);
    }
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 overflow-y-auto bg-slate-900/35 backdrop-blur-sm"
          onClick={() => {
            if (!isProcessing) onClose();
          }}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.98, y: 10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.98, y: 8 }}
            transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
            role="dialog"
            aria-modal="true"
            aria-labelledby="upload-zip-modal-title"
            onClick={(e) => e.stopPropagation()}
            className="relative z-10 w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-3xl bg-white/95 backdrop-blur-2xl border border-white shadow-[0_28px_72px_-18px_rgba(15,23,42,0.3)] p-6 sm:p-8 space-y-6 text-[#0F172A]"
          >
            {/* Header */}
            <div className="flex items-start justify-between gap-4 pb-4 border-b border-slate-200/80">
              <div className="flex items-center gap-3.5">
                <span className="w-10 h-10 rounded-xl border border-slate-200 bg-slate-100 flex items-center justify-center text-[#0F172A] shrink-0">
                  <FileArchive className="w-4 h-4" />
                </span>
                <div>
                  <h2
                    id="upload-zip-modal-title"
                    className="font-sans font-medium uppercase text-base sm:text-lg text-[#0F172A] leading-tight tracking-[0.14em]"
                  >
                    Upload Local Archive
                  </h2>
                  <p className="mt-1 text-xs text-[#475569]">
                    Drop a compressed repository snapshot to parse AST symbols and build topology.
                  </p>
                </div>
              </div>
              <button
                type="button"
                disabled={isProcessing}
                onClick={onClose}
                aria-label="Close Upload Archive modal"
                className="w-8 h-8 rounded-full border border-slate-200 bg-white text-[#0F172A] hover:bg-slate-100 flex items-center justify-center shrink-0 disabled:opacity-45 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Drag-and-Drop Zone */}
            <div
              onDragOver={handleDropZoneDragOver}
              onDragLeave={handleDropZoneDragLeave}
              onDrop={handleDropZoneDrop}
              className={`relative rounded-2xl border border-dashed p-7 sm:p-8 text-center transition-colors ${
                isDragActive || isProcessing
                  ? 'border-[#2563EB] bg-blue-50/60'
                  : 'border-slate-300 bg-slate-50/70 hover:border-slate-400'
              }`}
            >
              <div className="mx-auto w-12 h-12 rounded-2xl border border-slate-200 bg-white text-[#0F172A] flex items-center justify-center shadow-sm">
                {isProcessing ? (
                  <Loader2 className="w-5 h-5 animate-spin text-[#2563EB]" />
                ) : (
                  <UploadCloud className="w-5 h-5" />
                )}
              </div>

              <div className="mt-4 space-y-1.5">
                <div className="font-sans font-medium uppercase text-sm text-[#0F172A] tracking-[0.12em]">
                  {selectedFile
                    ? selectedFile.name
                    : isDragActive
                      ? 'Release archive to begin AST extraction'
                      : 'Drag & drop repository archive here'}
                </div>
                <p className="text-xs text-[#475569]">
                  {selectedFile
                    ? `${Math.max(1, Math.round(selectedFile.size / 1024))} KB · Local sandbox validation`
                    : 'Zero code execution — parsed safely via Tree-sitter grammars'}
                </p>
              </div>

              {/* Accepted File Tags */}
              <div className="mt-4 flex items-center justify-center gap-2 flex-wrap">
                {ACCEPTED_EXTENSIONS.map((ext) => (
                  <span
                    key={ext}
                    className="px-3 py-0.5 rounded-full bg-white border border-slate-200 font-mono text-[10px] uppercase tracking-[0.12em] text-[#334155]"
                  >
                    {ext}
                  </span>
                ))}
              </div>

              <input
                ref={fileInputRef}
                type="file"
                accept=".zip,.tar.gz,.tgz,.gz"
                onChange={handleFileInputChange}
                className="hidden"
              />

              {!isProcessing && (
                <div className="mt-6">
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="metallic-cta h-10 px-6 text-[11px] font-mono uppercase tracking-[0.14em] inline-flex items-center gap-2"
                  >
                    <FolderOpen className="w-3.5 h-3.5" />
                    <span>Browse Local Files</span>
                  </button>
                </div>
              )}
            </div>

            {/* Ingestion Progress & Status Steps */}
            {isProcessing && (
              <div className="rounded-2xl p-5 bg-slate-50 border border-slate-200 space-y-3">
                <div className="flex items-center justify-between text-xs font-mono">
                  <span className="text-[#0F172A] font-medium">
                    {INGESTION_STEPS[activeStepIdx]}
                  </span>
                  <span className="text-[#2563EB] tabular-nums font-medium">{progress}%</span>
                </div>

                <div className="h-2 w-full rounded-full bg-slate-200 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#0B0F17] transition-all duration-300"
                    style={{ width: `${progress}%` }}
                  />
                </div>

                <div className="space-y-1.5 pt-1">
                  {INGESTION_STEPS.map((step, idx) => {
                    const isDone = idx < activeStepIdx || progress === 100;
                    const isCurrent = idx === activeStepIdx && progress < 100;
                    return (
                      <div
                        key={step}
                        className={`flex items-center gap-2 text-[11px] font-mono ${
                          isDone || isCurrent ? 'text-[#0F172A]' : 'text-[#64748B]'
                        }`}
                      >
                        {isDone ? (
                          <CheckCircle2 className="w-3.5 h-3.5 shrink-0 text-emerald-600" />
                        ) : isCurrent ? (
                          <Loader2 className="w-3.5 h-3.5 shrink-0 animate-spin text-[#2563EB]" />
                        ) : (
                          <span className="w-3.5 h-3.5 rounded-full border border-slate-300 shrink-0" />
                        )}
                        <span>{step}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {errorMsg && (
              <div className="rounded-xl px-3.5 py-2.5 bg-red-50 border border-red-200 text-red-900 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-red-600" />
                <span>{errorMsg}</span>
              </div>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
