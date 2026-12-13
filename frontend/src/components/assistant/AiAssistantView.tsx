import React, { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Circle,
  Code2,
  FileCode2,
  Loader2,
  Network,
  Sparkles,
} from 'lucide-react';
import { redactSecrets } from '../../data/demoSourceFiles';
import { RepoLensApiService } from '../../services/api';
import { ChatMessage, RepositoryInfo, StructuredCitation } from '../../types/repolens';
import { BrandLogo } from '../BrandLogo';
import { CodeViewerDrawer } from '../CodeViewerDrawer';

interface AiAssistantViewProps {
  activeRepo: RepositoryInfo;
  apiBaseUrl: string;
  graphHopDepth: 1 | 2 | 3;
  isFocusMode?: boolean;
  prefilledPrompt?: string | null;
  onClearPrefilledPrompt?: () => void;
  onJumpToGraphNode: (nodeId: string) => void;
}

function getCitationStatusStyle(status: StructuredCitation['status']): string {
  if (status === 'valid') return 'border-emerald-200 bg-emerald-50 text-emerald-700';
  if (status === 'invalid') return 'border-red-200 bg-red-50 text-red-700';
  if (status === 'unreferenced') return 'border-slate-200 bg-slate-50 text-slate-600';
  return 'border-amber-200 bg-amber-50 text-amber-800';
}

export const AiAssistantView: React.FC<AiAssistantViewProps> = ({
  activeRepo,
  apiBaseUrl,
  graphHopDepth,
  isFocusMode = false,
  prefilledPrompt,
  onClearPrefilledPrompt,
  onJumpToGraphNode,
}) => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputValue, setInputValue] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [expandedContextMap, setExpandedContextMap] = useState<Record<string, boolean>>({});
  const [activeViewerCitation, setActiveViewerCitation] = useState<StructuredCitation | null>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const conversationIdRef = useRef<string | undefined>(undefined);
  const requestGenerationRef = useRef(0);

  useEffect(() => {
    requestGenerationRef.current += 1;
    conversationIdRef.current = undefined;
    setMessages([]);
    setInputValue('');
    setIsLoading(false);
    setExpandedContextMap({});
    setActiveViewerCitation(null);
  }, [activeRepo.id]);

  useEffect(() => {
    if (prefilledPrompt) {
      setInputValue(prefilledPrompt);
      onClearPrefilledPrompt?.();
    }
  }, [prefilledPrompt, onClearPrefilledPrompt]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  const toggleGroundedContext = (messageId: string) => {
    setExpandedContextMap((prev) => ({
      ...prev,
      [messageId]: !prev[messageId],
    }));
  };

  const submitQuestion = async (questionText: string) => {
    const trimmed = questionText.trim();
    if (!trimmed || isLoading) return;

    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      content: trimmed,
      citations: [],
      is_streaming: false,
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputValue('');
    setIsLoading(true);
    const requestGeneration = ++requestGenerationRef.current;
    const requestedRepoId = activeRepo.id;

    const backendResp = await RepoLensApiService.queryCodeAssistant(
      {
        repo_id: requestedRepoId,
        query: trimmed,
        conversation_id: conversationIdRef.current,
        history: messages.slice(-10).map(({ role, content }) => ({ role, content })),
        top_k: 8,
        token_budget: 2048,
        use_graph: true,
        graph_hop_depth: graphHopDepth,
      },
      apiBaseUrl
    );
    if (requestGeneration !== requestGenerationRef.current) return;

    const responseData = backendResp.data;
    if (!backendResp.ok || !responseData) {
      setMessages((prev) => [
        ...prev,
        {
          id: `ai-error-${Date.now()}`,
          role: 'assistant',
          timestamp: 'Request failed',
          content: `The backend chat request failed: ${backendResp.error || 'Unknown error'}. No demo answer was substituted.`,
          citations: [],
          is_streaming: false,
        },
      ]);
      setIsLoading(false);
      return;
    }

    conversationIdRef.current = responseData.conversation_id;
    setMessages((prev) => [
      ...prev,
      {
        id: `ai-${Date.now()}`,
        role: 'assistant',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        content: responseData.answer,
        citations: responseData.citations,
        validation: responseData.validation,
        is_streaming: false,
        isDemoPreview: false,
      },
    ]);
    setIsLoading(false);
  };

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void submitQuestion(inputValue);
  };

  const hasUserConversation = messages.length > 0 || isLoading;
  const isEmptyState = !hasUserConversation;
  const showZenEmptyState = isFocusMode && isEmptyState;

  return (
    <section
      aria-label="AI Assistant Workspace"
      className={`relative flex-1 flex flex-col justify-between min-h-[480px] h-full overflow-hidden text-[#0F172A] transition-all duration-200 ease-out ${
        isFocusMode ? 'px-4 sm:px-8 py-6 sm:py-10' : 'p-7 sm:p-10 lg:p-12'
      }`}
    >
      {/* Centered Clean Conversation Column */}
      <div
        className={`relative z-10 flex-1 flex flex-col min-h-[480px] min-w-0 w-full max-w-3xl mx-auto transition-all duration-200 ease-out ${
          isEmptyState ? 'justify-center items-center' : 'justify-between'
        }`}
      >
        {/* Full Workspace Sub-Header (hidden in Focus / Zen Mode) */}
        {!isFocusMode && (
          <header className="w-full pb-6 border-b border-slate-900/5 flex flex-wrap items-end justify-between gap-4 shrink-0 transition-opacity duration-200">
            <div>
              <h1 className="font-sans font-light uppercase text-3xl sm:text-4xl text-[#0F172A] leading-none tracking-[0.22em]">
                AI Assistant
              </h1>
              <p className="mt-2 text-xs text-[#475569]">
                Citation-grounded codebase answers across AST symbols and dependency graphs.
              </p>
            </div>
            <span className="mt-2 inline-flex items-center gap-1.5 rounded-full text-xs font-mono text-[#0F172A] border border-white bg-white/85 shadow-sm px-4 py-1.5 shrink-0">
              <span className="truncate max-w-[200px]">
                {activeRepo.owner}/{activeRepo.name}
              </span>
              <span className="text-[#94A3B8]" aria-hidden="true">/</span>
              <span className="text-[#2563EB] font-medium">{activeRepo.selectedRef.value}</span>
            </span>
          </header>
        )}

        {/* Scrollable Chat Thread (rendered only after user submits a query) */}
        {hasUserConversation && (
          <div className="flex-1 min-h-0 overflow-y-auto py-7 pr-1 flex flex-col w-full">
            <div className="space-y-6">
              {messages.map((msg) => {
              const isUser = msg.role === 'user';
              const hasCitations = msg.citations && msg.citations.length > 0;
              const hasInvalidCitation = msg.citations?.some(
                (c) => c.status === 'invalid'
              );
              const hasNoCitationsWarning = msg.validation?.issues?.some(
                (issue) => issue.type === 'no_citations'
              );
              const hasValidationError = msg.validation?.issues?.some(
                (issue) => issue.severity === 'error'
              );
              const showCitationWarning =
                hasInvalidCitation || hasNoCitationsWarning || hasValidationError;
              const hasContext = Boolean(
                msg.codeSnippet ||
                  (msg.referencedSymbols && msg.referencedSymbols.length > 0)
              );
              const isContextExpanded = Boolean(expandedContextMap[msg.id]);
              const sanitizedSnippet = msg.codeSnippet
                ? redactSecrets(msg.codeSnippet.code).sanitized
                : '';

              return (
                <div
                  key={msg.id}
                  className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
                >
                  {isUser ? (
                    <div className="relative max-w-lg rounded-2xl rounded-br-sm px-6 py-4 bg-[#0B0F17] text-white shadow-md">
                      <p className="text-sm font-normal leading-relaxed text-white">
                        {msg.content}
                      </p>
                    </div>
                  ) : (
                    <div className="relative w-full rounded-2xl p-7 sm:p-8 bg-white/65 backdrop-blur-md border border-white/75 shadow-[0_18px_46px_-20px_rgba(15,23,42,0.14)] text-[#0F172A] space-y-5">
                      <div className="flex items-center justify-between gap-4 pb-3 border-b border-slate-900/5">
                        <span className="inline-flex items-center gap-2 font-sans font-medium uppercase text-xs text-[#0F172A] tracking-[0.16em]">
                          <Sparkles className="w-3.5 h-3.5 text-[#2563EB]" />
                          <span>RepoLens Assistant</span>
                          {msg.is_streaming && (
                            <span className="px-2.5 py-0.5 rounded-full bg-blue-50 border border-blue-200 text-[#2563EB] font-mono text-[9px] uppercase tracking-[0.12em]">
                              Streaming
                            </span>
                          )}
                        </span>
                        <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#64748B]">
                          {msg.timestamp || 'Grounded'}
                        </span>
                      </div>

                      <p className="text-sm font-normal leading-relaxed text-[#1E293B]">
                        {msg.content}
                        {msg.is_streaming && (
                          <span
                            className="inline-block w-1.5 h-4 ml-1 bg-[#2563EB] align-middle animate-pulse"
                            aria-hidden="true"
                          />
                        )}
                      </p>

                      {!msg.is_streaming && msg.sections && msg.sections.length > 0 && (
                        <div className="space-y-3 pt-3 border-t border-slate-200/80">
                          {msg.sections.map((sec) => (
                            <div key={sec.heading} className="space-y-1">
                              <div className="text-[11px] font-mono uppercase tracking-[0.14em] text-[#2563EB] font-medium">
                                {sec.heading}
                              </div>
                              <p className="text-xs text-[#334155] leading-relaxed">
                                {sec.body}
                              </p>
                            </div>
                          ))}
                        </div>
                      )}

                      {!msg.is_streaming && showCitationWarning && (
                        <div
                          role="status"
                          className="rounded-xl px-4 py-3 bg-red-50 border border-red-200 text-red-900 text-xs flex items-start gap-2.5"
                        >
                          <AlertTriangle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
                          <div>
                            <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-red-700 font-semibold">
                              Citation Warning
                            </span>
                            <p className="mt-0.5 text-red-800">
                              {hasNoCitationsWarning
                                ? 'The answer still has no citation markers after one retry. Retrieved sources remain unreferenced; verify claims independently.'
                                : 'One or more citations used in this answer failed validation. Inspect the source before relying on the claim.'}
                            </p>
                          </div>
                        </div>
                      )}

                      {/* Inline Structured Citation Chips */}
                      {!msg.is_streaming && hasCitations && (
                        <div className="pt-2 space-y-2">
                          <div className="text-[9px] font-mono uppercase tracking-[0.18em] text-[#64748B]">
                            Structured Citations ({msg.citations.length}) · Click to View Source
                          </div>
                          <div className="flex flex-wrap gap-2">
                            {msg.citations.map((cit) => (
                              <button
                                key={`${cit.chunk_id}-${cit.file_path}`}
                                type="button"
                                onClick={() => setActiveViewerCitation(cit)}
                                className="px-3.5 py-1.5 rounded-full bg-slate-50 hover:bg-white hover:border-[#0B0F17] border border-slate-200 text-[#0F172A] text-[11px] font-mono inline-flex items-center gap-2 transition-colors shadow-xs"
                              >
                                <FileCode2 className="w-3.5 h-3.5 text-[#2563EB] shrink-0" />
                                <span className="font-medium text-[#0F172A]">{cit.chunk_id}</span>
                                <span className="text-[#475569]">
                                  {cit.file_path}
                                  {cit.line_range
                                    ? ` · recorded L${cit.line_range[0]}–${cit.line_range[1]}`
                                    : ' · line range unavailable'}
                                </span>
                                <span
                                  className={`px-2 py-0.5 rounded-full text-[9px] uppercase tracking-[0.12em] inline-flex items-center gap-1 border ${getCitationStatusStyle(
                                    cit.status
                                  )}`}
                                >
                                  {cit.status === 'valid' ? (
                                    <CheckCircle2 className="w-2.5 h-2.5" />
                                  ) : cit.status === 'invalid' ? (
                                    <AlertTriangle className="w-2.5 h-2.5" />
                                  ) : (
                                    <Circle className="w-2.5 h-2.5" />
                                  )}
                                  <span>{cit.status}</span>
                                </span>
                              </button>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* Grounded Code Context Toggle */}
                      {!msg.is_streaming && hasContext && (
                        <div className="pt-2">
                          <button
                            type="button"
                            onClick={() => toggleGroundedContext(msg.id)}
                            aria-expanded={isContextExpanded}
                            className="hud-pill-btn inline-flex items-center gap-2 px-4 py-2 text-[10px] font-mono uppercase tracking-[0.14em]"
                          >
                            <Code2 className="w-3.5 h-3.5 text-[#2563EB]" />
                            <span>View Grounded Code Context</span>
                            <ChevronDown
                              className={`w-3.5 h-3.5 text-[#475569] transition-transform duration-200 ${
                                isContextExpanded ? 'rotate-180' : ''
                              }`}
                            />
                          </button>

                          <AnimatePresence initial={false}>
                            {isContextExpanded && (
                              <motion.div
                                initial={{ height: 0, opacity: 0 }}
                                animate={{ height: 'auto', opacity: 1 }}
                                exit={{ height: 0, opacity: 0 }}
                                transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
                                className="overflow-hidden"
                              >
                                <div className="mt-5 space-y-4">
                                  {msg.codeSnippet && (
                                    <div className="overflow-hidden rounded-xl border border-slate-800 bg-[#0F172A] text-slate-200">
                                      <div className="px-4 py-2.5 border-b border-slate-800 bg-[#0B1220] flex items-center justify-between text-[11px] font-mono text-slate-200">
                                        <span>{msg.codeSnippet.filePath}</span>
                                        <span className="text-slate-400">
                                          Line {msg.codeSnippet.startLine}+ · {msg.codeSnippet.language}
                                        </span>
                                      </div>
                                      <pre className="p-4 text-xs font-mono text-slate-100 overflow-x-auto leading-relaxed">
                                        <code>{sanitizedSnippet}</code>
                                      </pre>
                                    </div>
                                  )}

                                  {(msg.referencedSymbols || msg.relatedNodeIds) && (
                                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] pt-3 border-t border-slate-200">
                                      {msg.referencedSymbols && (
                                        <div className="text-[#475569] font-mono truncate">
                                          {msg.referencedSymbols.join(' · ')}
                                        </div>
                                      )}
                                      {msg.relatedNodeIds && msg.relatedNodeIds.length > 0 && (
                                        <button
                                          type="button"
                                          onClick={() => onJumpToGraphNode(msg.relatedNodeIds![0])}
                                          className="hud-pill-btn px-3.5 py-1.5 inline-flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-[0.14em]"
                                        >
                                          <Network className="w-3 h-3 text-[#2563EB]" />
                                          <span>Inspect in Architecture</span>
                                        </button>
                                      )}
                                    </div>
                                  )}
                                </div>
                              </motion.div>
                            )}
                          </AnimatePresence>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}

              {isLoading && !messages.some((m) => m.is_streaming) && (
                <div className="flex justify-start">
                  <div className="px-4 py-2.5 rounded-full bg-white/90 border border-white shadow-sm text-xs text-[#0F172A] inline-flex items-center gap-2">
                    <Loader2 className="w-3.5 h-3.5 text-[#2563EB] animate-spin" />
                    <span className="tracking-wide">Retrieving grounded AST chunks…</span>
                  </div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>
          </div>
        )}

        {/* Clean Centered Search / Prompt Input Bar */}
        <div
          className={`shrink-0 w-full transition-all duration-200 ease-out ${
            isEmptyState
              ? 'max-w-2xl my-auto'
              : 'pt-5 border-t border-slate-900/5'
          }`}
        >
          <form
            onSubmit={handleFormSubmit}
            className={`relative rounded-full bg-white/95 backdrop-blur-xl border border-white flex items-center gap-3.5 focus-within:border-[#0B0F17] transition-all duration-200 ${
              showZenEmptyState || isEmptyState
                ? 'px-6 py-3.5 shadow-[0_22px_54px_-16px_rgba(15,23,42,0.18)]'
                : 'px-5 py-2.5 shadow-[0_14px_36px_-14px_rgba(15,23,42,0.16)]'
            }`}
          >
            <span className="inline-flex items-center justify-center shrink-0" aria-hidden="true">
              <BrandLogo
                className={`${
                  showZenEmptyState || isEmptyState ? 'w-6 h-6' : 'w-5 h-5'
                } drop-shadow-[0_1px_3px_rgba(15,23,42,0.16)]`}
              />
            </span>
            <span className="w-px h-4 bg-slate-300 shrink-0" aria-hidden="true" />
            <input
              type="text"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              placeholder="Ask about module coupling, dependency cycles, or AST symbols…"
              aria-label="Ask a question about the codebase"
              className={`flex-1 min-w-0 bg-transparent text-[#0F172A] placeholder:text-[#64748B] focus:outline-none ${
                showZenEmptyState || isEmptyState ? 'text-sm sm:text-base' : 'text-sm'
              }`}
            />
            <button
              type="submit"
              disabled={!inputValue.trim() || isLoading}
              aria-label="Submit question"
              className={`rounded-full bg-[#0B0F17] hover:bg-[#1E293B] text-white flex items-center justify-center disabled:opacity-35 shrink-0 transition-colors cursor-pointer ${
                showZenEmptyState || isEmptyState ? 'w-10 h-10' : 'w-9 h-9'
              }`}
            >
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        </div>
      </div>

      {/* Code Viewer Slide-Over Drawer */}
      <CodeViewerDrawer
        citation={activeViewerCitation}
        repoId={activeRepo.id}
        apiBaseUrl={apiBaseUrl}
        commitSha={activeRepo.fullCommitSha || activeRepo.commitSha}
        onClose={() => setActiveViewerCitation(null)}
        onInspectInGraph={onJumpToGraphNode}
      />
    </section>
  );
};
