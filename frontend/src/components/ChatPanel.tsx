import { useEffect, useRef } from "react";
import { MessageSquareCode, Trash2 } from "lucide-react";
import type { ChatMessageItem } from "../hooks/useChat";
import type { CheckUpdateResponse, RepoMeta } from "../types/api";
import { ChatInput } from "./ChatInput";
import { ChatMessage } from "./ChatMessage";
import { EmptyState } from "./EmptyState";
import { RepoStatsCard } from "./RepoStatsCard";

interface ChatPanelProps {
  currentRepo: RepoMeta | null;
  messages: ChatMessageItem[];
  isStreaming: boolean;
  onSend: (question: string) => void;
  onStop: () => void;
  onRetry: (assistantMsgId: string) => void;
  onRegenerate: () => void;
  onClear: () => void;
  onOpenSource: (filePath: string, startLine?: number, endLine?: number) => void;
  updateInfo: CheckUpdateResponse | null;
  checkingUpdate: boolean;
  updateError: string | null;
  isIngesting: boolean;
  onCheckUpdate: () => void;
  onReindex: (force: boolean) => void;
}

const STARTER_QUESTIONS = [
  "What does this project do?",
  "How is the code organized?",
  "Where is the entry point?",
];

export function ChatPanel({
  currentRepo,
  messages,
  isStreaming,
  onSend,
  onStop,
  onRetry,
  onRegenerate,
  onClear,
  onOpenSource,
  updateInfo,
  checkingUpdate,
  updateError,
  isIngesting,
  onCheckUpdate,
  onReindex,
}: ChatPanelProps) {
  const repoId = currentRepo?.repo_id ?? null;
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const userScrolledUpRef = useRef(false);

  function handleScroll() {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    userScrolledUpRef.current = distanceFromBottom > 64;
  }

  useEffect(() => {
    const el = scrollContainerRef.current;
    if (!el || userScrolledUpRef.current) {
      return;
    }
    el.scrollTop = el.scrollHeight;
  }, [messages]);

  useEffect(() => {
    userScrolledUpRef.current = false;
  }, [repoId]);

  if (!currentRepo) {
    return (
      <div className="flex h-full flex-col">
        <div className="flex-1">
          <EmptyState
            icon={MessageSquareCode}
            title="Enter a GitHub URL to begin"
            description="Once a repository is indexed, you can ask questions grounded in its source code with clickable file and line citations."
          />
        </div>
        <ChatInput
          disabled={true}
          isStreaming={false}
          onSend={() => {}}
          onStop={() => {}}
        />
      </div>
    );
  }

  let lastAssistantId: string | null = null;
  for (let i = messages.length - 1; i >= 0; i--) {
    if (messages[i].role === "assistant") {
      lastAssistantId = messages[i].id;
      break;
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto p-4 space-y-4"
      >
        <RepoStatsCard
          repo={currentRepo}
          updateInfo={updateInfo}
          checkingUpdate={checkingUpdate}
          updateError={updateError}
          isIngesting={isIngesting}
          onCheckUpdate={onCheckUpdate}
          onReindex={onReindex}
        />

        {messages.length > 0 && (
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">
              Conversation ({messages.length})
            </span>
            <button
              type="button"
              onClick={onClear}
              disabled={isStreaming}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-slate-500 hover:bg-slate-100 hover:text-slate-800 disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              Clear chat
            </button>
          </div>
        )}

        {messages.length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <p className="text-xs font-medium text-slate-600">
              Try asking about {currentRepo.repo_name}:
            </p>
            <div className="mt-2.5 flex flex-wrap gap-2">
              {STARTER_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={isStreaming}
                  onClick={() => {
                    userScrolledUpRef.current = false;
                    onSend(q);
                  }}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:border-slate-300 hover:bg-slate-100 disabled:opacity-50"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            {messages.map((msg) => (
              <ChatMessage
                key={msg.id}
                message={msg}
                isLastAssistant={msg.id === lastAssistantId}
                isStreamingAny={isStreaming}
                onOpenSource={(path, start, end) => {
                  onOpenSource(path, start, end);
                }}
                onRetry={onRetry}
                onRegenerate={onRegenerate}
              />
            ))}
          </div>
        )}
      </div>

      <ChatInput
        disabled={false}
        isStreaming={isStreaming}
        onSend={(q) => {
          userScrolledUpRef.current = false;
          onSend(q);
        }}
        onStop={onStop}
      />
    </div>
  );
}
