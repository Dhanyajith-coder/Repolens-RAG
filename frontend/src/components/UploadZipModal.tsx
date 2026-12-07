import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  AlertCircle,
  FileArchive,
  FolderOpen,
  UploadCloud,
  X,
} from 'lucide-react';

interface UploadZipModalProps {
  isOpen: boolean;
  initialDroppedFile?: File | null;
  onClearInitialFile?: () => void;
  onClose: () => void;
}

const ACCEPTED_EXTENSIONS = ['.zip', '.tar.gz', '.tgz'] as const;

export function isSupportedArchiveFile(fileName: string): boolean {
  const lower = fileName.trim().toLowerCase();
  return ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

export const UploadZipModal: React.FC<UploadZipModalProps> = ({
  isOpen,
  initialDroppedFile,
  onClearInitialFile,
  onClose,
}) => {
  const [isDragActive, setIsDragActive] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!isOpen) {
      setIsDragActive(false);
      setErrorMsg(null);
      setSelectedFile(null);
    }
  }, [isOpen]);

  const startIngestion = useCallback((file: File) => {
    if (!isSupportedArchiveFile(file.name)) {
      setErrorMsg(
        `Unsupported file "${file.name}". Please choose a .zip, .tar.gz, or .tgz archive.`
      );
      return;
    }
    setSelectedFile(file);
    setErrorMsg('Archive upload is unavailable in the shared backend. No file was uploaded.');
  }, []);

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
            onClose();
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
                    ZIP upload is a demo-only feature and is not supported by the shared backend.
                  </p>
                </div>
              </div>
              <button
                type="button"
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
                isDragActive
                  ? 'border-[#2563EB] bg-blue-50/60'
                  : 'border-slate-300 bg-slate-50/70 hover:border-slate-400'
              }`}
            >
              <div className="mx-auto w-12 h-12 rounded-2xl border border-slate-200 bg-white text-[#0F172A] flex items-center justify-center shadow-sm">
                <UploadCloud className="w-5 h-5" />
              </div>

              <div className="mt-4 space-y-1.5">
                <div className="font-sans font-medium uppercase text-sm text-[#0F172A] tracking-[0.12em]">
                  {selectedFile
                    ? selectedFile.name
                    : isDragActive
                      ? 'Release to select archive'
                      : 'Drag & drop repository archive here'}
                </div>
                <p className="text-xs text-[#475569]">
                  {selectedFile
                    ? `${Math.max(1, Math.round(selectedFile.size / 1024))} KB · selected locally only`
                    : 'Files remain on your device; no upload endpoint is available'}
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

              <div className="mt-6">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="metallic-cta h-10 px-6 text-[11px] font-mono uppercase tracking-[0.14em] inline-flex items-center gap-2"
                >
                  <FolderOpen className="w-3.5 h-3.5" />
                  <span>Select Archive (Demo)</span>
                </button>
              </div>
            </div>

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
