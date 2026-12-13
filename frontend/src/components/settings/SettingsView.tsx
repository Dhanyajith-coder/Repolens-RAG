import React, { useState } from 'react';
import { CheckCircle2, RefreshCw, Server, Sliders, XCircle } from 'lucide-react';
import { BackendHealthResponse, RepoLensApiService } from '../../services/api';
import { RepoLensSettings } from '../../types/repolens';

interface SettingsViewProps {
  settings: RepoLensSettings;
  onUpdateSettings: (next: RepoLensSettings) => void;
  backendHealth: BackendHealthResponse | null;
  onHealthChecked: (health: BackendHealthResponse) => void;
}

const FIXED_STACK_ITEMS = [
  { layer: 'API & Schemas', stack: 'Python · FastAPI · Pydantic' },
  { layer: 'Repository Ingestion', stack: 'GitPython (Commit-Scoped Checkout)' },
  { layer: 'AST & Symbol Parsing', stack: 'Tree-sitter Grammars' },
  { layer: 'Graph Engine', stack: 'NetworkX Directed Dependency Graph' },
  { layer: 'Metadata Persistence', stack: 'SQLite (WAL Mode)' },
  { layer: 'Hybrid Retrieval', stack: 'BM25 Lexical + ChromaDB Vector Store' },
  { layer: 'Reasoning', stack: 'Graph-Assisted RAG · LLM Citations' },
];

export const SettingsView: React.FC<SettingsViewProps> = ({
  settings,
  onUpdateSettings,
  backendHealth,
  onHealthChecked,
}) => {
  const [testing, setTesting] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);

  const handleTestConnection = async () => {
    setTesting(true);
    const result = await RepoLensApiService.checkBackendHealth(settings.apiBaseUrl);
    onHealthChecked(result);
    setTesting(false);
  };

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setSavedNotice(true);
    window.setTimeout(() => setSavedNotice(false), 2600);
  };

  return (
    <section
      aria-label="Settings Workspace"
      className="space-y-8 p-2 sm:p-4 text-[#0F172A]"
    >
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 pb-6 border-b border-slate-900/10">
        <div>
          <div className="text-[10px] font-mono uppercase tracking-[0.24em] text-[#475569]">
            Configuration · Neural Gateway Wiring
          </div>
          <h1 className="mt-2 font-sans font-light uppercase text-3xl sm:text-4xl lg:text-[40px] tracking-[0.22em] text-[#0F172A] leading-none">
            Settings
          </h1>
          <p className="mt-3 text-xs sm:text-sm text-[#475569]">
            Configure FastAPI endpoint wiring, hybrid retrieval weights, and AST indexing parameters.
          </p>
        </div>

        <div
          className={`inline-flex items-center gap-2 px-4 py-2 rounded-full border text-[11px] font-mono uppercase tracking-[0.14em] self-start sm:self-auto shadow-sm ${
            backendHealth?.connected
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-white/88 border-white text-[#0F172A]'
          }`}
        >
          <span
            className={`w-2 h-2 rounded-full shrink-0 ${
              backendHealth?.connected ? 'bg-emerald-500 bio-pulse-line' : 'bg-[#2563EB]'
            }`}
            aria-hidden="true"
          />
          <span>{backendHealth?.connected ? 'FastAPI Connected' : 'Local Preview Mode'}</span>
        </div>
      </div>

      <form onSubmit={handleSave} className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7 space-y-6">
          <section className="relative rounded-2xl bg-white/84 backdrop-blur-xl border border-white/95 shadow-[0_16px_40px_-18px_rgba(15,23,42,0.14)] p-6 sm:p-8 space-y-6">
            <span
              className="pointer-events-none select-none absolute top-5 right-6 text-xl text-slate-400 font-mono font-light leading-none tabular-nums"
              aria-hidden="true"
            >
              01
            </span>
            <div className="flex items-center justify-between pb-4 border-b border-slate-200 pr-12">
              <div className="flex items-center gap-2.5">
                <Server className="w-4 h-4 text-[#2563EB] shrink-0" />
                <h2 className="font-sans font-medium uppercase text-base sm:text-lg text-[#0F172A] tracking-[0.14em]">
                  FastAPI Backend Connection
                </h2>
              </div>
              <span className="hidden sm:inline font-mono text-[10px] uppercase tracking-[0.16em] text-[#64748B]">
                REST · JSON
              </span>
            </div>

            <div className="space-y-2.5">
              <label
                htmlFor="api-base-url"
                className="block text-[11px] font-mono uppercase tracking-[0.16em] text-[#475569]"
              >
                FastAPI Base URL
              </label>
              <div className="flex flex-col sm:flex-row gap-3">
                <input
                  id="api-base-url"
                  type="url"
                  value={settings.apiBaseUrl}
                  onChange={(e) =>
                    onUpdateSettings({ ...settings, apiBaseUrl: e.target.value })
                  }
                  placeholder="http://localhost:8000"
                  className="flex-1 h-11 px-4 rounded-full bg-slate-50 border border-slate-200 text-xs font-mono text-[#0F172A] placeholder:text-[#64748B] focus:outline-none focus:border-[#0B0F17] transition-colors"
                />
                <button
                  type="button"
                  onClick={handleTestConnection}
                  disabled={testing}
                  className="hud-pill-btn px-5 h-11 text-[11px] font-mono uppercase tracking-[0.14em] inline-flex items-center justify-center gap-2 whitespace-nowrap"
                >
                  <RefreshCw className={`w-3.5 h-3.5 text-[#2563EB] ${testing ? 'animate-spin' : ''}`} />
                  <span>{testing ? 'Checking…' : 'Test Connection'}</span>
                </button>
              </div>
            </div>

            {backendHealth && (
              <div
                className={`rounded-xl px-4 py-3 text-xs flex items-start gap-2.5 border ${
                  backendHealth.connected
                    ? 'bg-emerald-50 text-emerald-900 border-emerald-200'
                    : 'bg-slate-50 border-slate-200 text-[#334155]'
                }`}
              >
                {backendHealth.connected ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-600" />
                ) : (
                  <XCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
                )}
                <span>{backendHealth.message}</span>
              </div>
            )}
          </section>

          <section className="relative rounded-2xl bg-white/84 backdrop-blur-xl border border-white/95 shadow-[0_16px_40px_-18px_rgba(15,23,42,0.14)] p-6 sm:p-8 space-y-6">
            <span
              className="pointer-events-none select-none absolute top-5 right-6 text-xl text-slate-400 font-mono font-light leading-none tabular-nums"
              aria-hidden="true"
            >
              02
            </span>
            <div className="flex items-center gap-2.5 pb-4 border-b border-slate-200 pr-12">
              <Sliders className="w-4 h-4 text-[#2563EB] shrink-0" />
              <h2 className="font-sans font-medium uppercase text-base sm:text-lg text-[#0F172A] tracking-[0.14em]">
                Indexing &amp; Graph-Assisted RAG
              </h2>
            </div>

            <div className="space-y-3">
              <div className="flex items-center justify-between text-xs">
                <span className="text-[#334155]">
                  Hybrid Search Weight (BM25 ↔ ChromaDB)
                </span>
                <span className="font-mono font-medium text-[#0F172A] tabular-nums">
                  {Math.round((1 - settings.hybridAlpha) * 100)}% BM25 /{' '}
                  {Math.round(settings.hybridAlpha * 100)}% Vector
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={settings.hybridAlpha}
                onChange={(e) =>
                  onUpdateSettings({
                    ...settings,
                    hybridAlpha: parseFloat(e.target.value),
                  })
                }
                aria-label="Hybrid search alpha weight"
                className="w-full accent-[#0B0F17] cursor-pointer"
              />
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-3 border-t border-slate-200">
              <div>
                <div className="text-xs font-medium text-[#0F172A]">Graph Expansion Depth</div>
                <div className="text-[11px] text-[#64748B]">
                  NetworkX neighbor hops included in RAG context
                </div>
              </div>
              <div className="inline-flex p-1 rounded-full bg-slate-100 border border-slate-200">
                {([1, 2, 3] as const).map((depth) => (
                  <button
                    key={depth}
                    type="button"
                    onClick={() => onUpdateSettings({ ...settings, graphHopDepth: depth })}
                    className={`px-3.5 py-1.5 rounded-full text-[11px] font-mono uppercase tracking-[0.12em] transition-colors ${
                      settings.graphHopDepth === depth
                        ? 'bg-white text-[#0F172A] shadow-xs font-medium'
                        : 'text-[#475569] hover:text-[#0F172A]'
                    }`}
                  >
                    {depth}-Hop
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-3 border-t border-slate-200">
              <div>
                <div className="text-xs font-medium text-[#0F172A]">AST Chunk Token Target</div>
                <div className="text-[11px] text-[#64748B]">
                  Maximum tokens per Tree-sitter code chunk
                </div>
              </div>
              <select
                value={settings.chunkTokenLimit}
                onChange={(e) =>
                  onUpdateSettings({
                    ...settings,
                    chunkTokenLimit: Number(e.target.value),
                  })
                }
                aria-label="AST chunk token limit"
                className="h-10 px-4 rounded-full bg-slate-50 border border-slate-200 text-xs font-mono text-[#0F172A] focus:outline-none focus:border-[#0B0F17] transition-colors"
              >
                <option value={384}>384 tokens</option>
                <option value={512}>512 tokens</option>
                <option value={768}>768 tokens</option>
                <option value={1024}>1024 tokens</option>
              </select>
            </div>

            <div className="pt-4 border-t border-slate-200 flex items-center justify-between gap-4">
              <span className="text-xs font-mono text-emerald-700">
                {savedNotice ? 'Preferences saved locally in browser.' : ''}
              </span>
              <button
                type="submit"
                className="metallic-cta px-6 py-3 text-[11px] font-mono uppercase tracking-[0.16em]"
              >
                Save Preferences
              </button>
            </div>
          </section>
        </div>

        <aside className="lg:col-span-5 relative rounded-2xl bg-white/84 backdrop-blur-xl border border-white/95 shadow-[0_16px_40px_-18px_rgba(15,23,42,0.14)] p-6 sm:p-8 space-y-5">
          <span
            className="pointer-events-none select-none absolute top-5 right-6 text-xl text-slate-400 font-mono font-light leading-none tabular-nums"
            aria-hidden="true"
          >
            03
          </span>
          <div className="pb-4 border-b border-slate-200 pr-12">
            <h2 className="font-sans font-medium uppercase text-base sm:text-lg text-[#0F172A] tracking-[0.14em]">
              Target Backend Stack
            </h2>
            <p className="mt-1.5 text-xs text-[#64748B]">
              Current components used for public repository indexing and retrieval.
            </p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden">
            <table className="w-full text-left border-collapse text-xs">
              <tbody className="divide-y divide-slate-200/80">
                {FIXED_STACK_ITEMS.map((item) => (
                  <tr key={item.layer} className="hover:bg-slate-50 transition-colors">
                    <td className="py-3.5 px-4 text-[#475569]">{item.layer}</td>
                    <td className="py-3.5 px-4 font-mono font-medium text-[#0F172A] text-right">
                      {item.stack}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </aside>
      </form>
    </section>
  );
};
