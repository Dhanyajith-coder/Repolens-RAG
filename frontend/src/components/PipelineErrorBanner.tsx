import React, { useState } from 'react';
import {
  AlertTriangle,
  HardDrive,
  KeyRound,
  Lock,
  RotateCcw,
  ShieldAlert,
  X,
} from 'lucide-react';
import { PipelineErrorState } from '../types/repolens';

interface PipelineErrorBannerProps {
  error: PipelineErrorState;
  variant?: 'banner' | 'panel';
  onRetry?: (accessToken?: string) => void;
  onDismiss?: () => void;
  onSwitchRepo?: () => void;
}

export const PipelineErrorBanner: React.FC<PipelineErrorBannerProps> = ({
  error,
  variant = 'banner',
  onRetry,
  onDismiss,
  onSwitchRepo,
}) => {
  const [tokenInput, setTokenInput] = useState('');
  const [showTokenPrompt, setShowTokenPrompt] = useState(error.code === 'private_repo');

  const Icon =
    error.code === 'private_repo'
      ? Lock
      : error.code === 'repo_too_large'
        ? HardDrive
        : error.code === 'ssrf_blocked'
          ? ShieldAlert
          : AlertTriangle;

  const codeTag =
    error.code === 'private_repo'
      ? 'ERR · AUTH_REQUIRED'
      : error.code === 'repo_too_large'
        ? 'ERR · SIZE_LIMIT_EXCEEDED'
        : error.code === 'ssrf_blocked'
          ? 'ERR · SSRF_GUARD_BLOCKED'
          : 'ERR · INDEX_JOB_FAILED';

  const handleTokenSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!tokenInput.trim()) return;
    onRetry?.(tokenInput.trim());
    setTokenInput('');
  };

  return (
    <div
      role="alert"
      className={`relative border border-red-300 bg-white/90 backdrop-blur-xl text-[#0F172A] rounded-2xl shadow-sm ${
        variant === 'panel' ? 'p-8 sm:p-10 space-y-6' : 'p-4 sm:p-5 space-y-3'
      }`}
    >
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-3.5 min-w-0">
          <span className="w-10 h-10 rounded-xl border border-red-200 bg-red-50 text-red-600 flex items-center justify-center shrink-0">
            <Icon className="w-4 h-4" />
          </span>
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono">
              <span className="text-red-700 font-semibold uppercase tracking-[0.16em]">
                {codeTag}
              </span>
              {error.job_id && (
                <>
                  <span className="text-[#94A3B8]">·</span>
                  <span className="text-[#475569]">Job: {error.job_id}</span>
                </>
              )}
            </div>
            <h3
              className={`font-sans font-medium uppercase text-[#0F172A] tracking-[0.14em] ${
                variant === 'panel' ? 'text-lg sm:text-xl' : 'text-xs sm:text-sm'
              }`}
            >
              {error.title}
            </h3>
            <p className="text-xs font-normal text-[#334155] leading-relaxed">
              {error.message}
            </p>
            {error.details && (
              <p className="text-[11px] font-mono text-[#64748B]">{error.details}</p>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {onRetry && error.code !== 'ssrf_blocked' && (
            <button
              type="button"
              onClick={() => onRetry()}
              className="px-4 py-2 metallic-cta text-[10px] font-mono uppercase tracking-[0.14em] inline-flex items-center gap-1.5"
            >
              <RotateCcw className="w-3 h-3" />
              <span>Retry</span>
            </button>
          )}
          {onSwitchRepo && (
            <button
              type="button"
              onClick={onSwitchRepo}
              className="px-4 py-2 hud-pill-btn text-[10px] font-mono uppercase tracking-[0.14em]"
            >
              Switch Repo
            </button>
          )}
          {onDismiss && (
            <button
              type="button"
              onClick={onDismiss}
              aria-label="Dismiss error banner"
              className="w-8 h-8 rounded-full border border-slate-200 bg-white hover:bg-slate-100 text-[#0F172A] flex items-center justify-center transition-colors"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Private Repository Token Prompt */}
      {error.code === 'private_repo' && (
        <div className="pt-3 border-t border-red-200/80">
          {!showTokenPrompt ? (
            <button
              type="button"
              onClick={() => setShowTokenPrompt(true)}
              className="text-[11px] font-mono uppercase tracking-[0.14em] text-red-700 hover:underline inline-flex items-center gap-1.5"
            >
              <KeyRound className="w-3.5 h-3.5" />
              <span>Provide Ephemeral Access Token</span>
            </button>
          ) : (
            <form
              onSubmit={handleTokenSubmit}
              className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5"
            >
              <div className="relative flex-1">
                <KeyRound className="w-3.5 h-3.5 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="password"
                  value={tokenInput}
                  onChange={(e) => setTokenInput(e.target.value)}
                  placeholder="Fine-grained read-only token (sent ephemerally, never stored)"
                  aria-label="Repository access token"
                  className="w-full h-10 pl-10 pr-4 rounded-full bg-slate-50 border border-slate-300 text-xs font-mono text-[#0F172A] placeholder:text-[#64748B] focus:outline-none focus:border-[#0F172A]"
                />
              </div>
              <button
                type="submit"
                disabled={!tokenInput.trim()}
                className="h-10 px-5 metallic-cta text-[10px] font-mono uppercase tracking-[0.14em] disabled:opacity-45 whitespace-nowrap"
              >
                Authorize &amp; Retry
              </button>
            </form>
          )}
        </div>
      )}
    </div>
  );
};
