import { useMemo, useState, type ReactNode } from "react";
import Markdown from "react-markdown";
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Info,
  RefreshCw,
  RotateCcw,
} from "lucide-react";
import type { ChatMessageItem } from "../hooks/useChat";
import type { VerifiedCitation } from "../types/api";
import { CitationBadge } from "./CitationBadge";

interface ChatMessageProps {
  message: ChatMessageItem;
  isLastAssistant: boolean;
  isStreamingAny: boolean;
  onOpenSource: (filePath: string, startLine?: number, endLine?: number) => void;
  onRetry: (assistantMsgId: string) => void;
  onRegenerate: () => void;
}

const NOT_FOUND_TEXT = "Not found in the indexed repository";
const INLINE_CITATION_RE = /\[([A-Za-z0-9_.\-/]+):(\d+)(?:\s*-\s*(\d+))?\]/g;

function findMatchingCitation(
  path: string,
  start: number,
  end: number,
  cited: VerifiedCitation[],
): VerifiedCitation | null {
  for (const c of cited) {
    if (c.file_path === path && start <= c.end_line && end >= c.start_line) {
      return { file_path: path, start_line: start, end_line: end };
    }
  }
  return null;
}

function CodeBlock({ children }: { children: ReactNode }) {
  const [copied, setCopied] = useState(false);

  function extractText(node: ReactNode): string {
    if (typeof node === "string") return node;
    if (Array.isArray(node)) return node.map(extractText).join("");
    if (node && typeof node === "object" && "props" in node) {
      const props = (node as { props?: { children?: ReactNode } }).props;
      return extractText(props?.children);
    }
    return "";
  }

  async function handleCopy() {
    const raw = extractText(children).replace(/\n$/, "");
    try {
      await navigator.clipboard.writeText(raw);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // Ignore clipboard errors.
    }
  }

  return (
    <div className="group relative my-2 overflow-hidden rounded-lg border border-slate-200 bg-slate-900 text-slate-100">
      <button
        type="button"
        onClick={handleCopy}
        aria-label="Copy code block"
        className="absolute right-2 top-2 inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 hover:bg-slate-700"
      >
        {copied ? (
          <>
            <Check className="h-3 w-3 text-emerald-400" aria-hidden="true" />
            Copied
          </>
        ) : (
          <>
            <Copy className="h-3 w-3" aria-hidden="true" />
            Copy
          </>
        )}
      </button>
      <pre className="overflow-x-auto p-3 pr-16 font-mono text-xs leading-relaxed">
        {children}
      </pre>
    </div>
  );
}

export function ChatMessage({
  message,
  isLastAssistant,
  isStreamingAny,
  onOpenSource,
  onRetry,
  onRegenerate,
}: ChatMessageProps) {
  const [copiedAnswer, setCopiedAnswer] = useState(false);
  const [sourcesExpanded, setSourcesExpanded] = useState(false);

  const isUser = message.role === "user";
  const isNotFound =
    !isUser &&
    !message.isStreaming &&
    message.content.trim() === NOT_FOUND_TEXT;

  const verifiedCitations = useMemo(() => message.cited ?? [], [message.cited]);
  const retrievedSources = message.sources ?? [];

  // Replace verified inline [path:start-end] markers with safe #cite-i links.
  const { markdownText, inlineCitations } = useMemo(() => {
    if (isUser || isNotFound || verifiedCitations.length === 0) {
      return { markdownText: message.content, inlineCitations: [] as VerifiedCitation[] };
    }
    const found: VerifiedCitation[] = [];
    const replaced = message.content.replace(
      INLINE_CITATION_RE,
      (full, path: string, s: string, e?: string) => {
        const start = Number.parseInt(s, 10);
        const end = e ? Number.parseInt(e, 10) : start;
        const matched = findMatchingCitation(path, start, end, verifiedCitations);
        if (!matched) {
          return full;
        }
        const idx = found.length;
        found.push(matched);
        return `[cite](#cite-${idx})`;
      },
    );
    return { markdownText: replaced, inlineCitations: found };
  }, [isUser, isNotFound, message.content, verifiedCitations]);

  async function handleCopyAnswer() {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopiedAnswer(true);
      window.setTimeout(() => setCopiedAnswer(false), 1600);
    } catch {
      // Ignore clipboard errors.
    }
  }

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-slate-900 px-4 py-2.5 text-sm text-white whitespace-pre-wrap break-words">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start">
      <div
        className={`w-full max-w-[95%] rounded-2xl rounded-bl-sm border px-4 py-3 text-sm ${
          isNotFound
            ? "border-slate-200 bg-slate-100 text-slate-700"
            : "border-slate-200 bg-white text-slate-800 shadow-xs"
        }`}
      >
        {isNotFound ? (
          <div className="flex items-center gap-2 text-slate-700">
            <Info className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
            <span>{NOT_FOUND_TEXT}</span>
          </div>
        ) : (
          <div className="prose prose-sm max-w-none break-words text-slate-800 [&_p]:my-1.5 [&_ul]:my-1.5 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:my-1.5 [&_ol]:list-decimal [&_ol]:pl-5 [&_code]:rounded [&_code]:bg-slate-100 [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-xs [&_pre_code]:bg-transparent [&_pre_code]:p-0">
            <Markdown
              components={{
                pre({ children }) {
                  return <CodeBlock>{children}</CodeBlock>;
                },
                a({ href, children }) {
                  if (href?.startsWith("#cite-")) {
                    const idx = Number.parseInt(href.slice(6), 10);
                    const cite = inlineCitations[idx];
                    if (cite) {
                      return (
                        <CitationBadge
                          filePath={cite.file_path}
                          startLine={cite.start_line}
                          endLine={cite.end_line}
                          onOpenSource={onOpenSource}
                        />
                      );
                    }
                  }
                  return (
                    <a
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sky-700 underline hover:text-sky-900"
                    >
                      {children}
                    </a>
                  );
                },
              }}
            >
              {markdownText}
            </Markdown>
            {message.isStreaming && (
              <span
                aria-label="Streaming"
                className="ml-1 inline-block h-4 w-1.5 animate-pulse bg-slate-700 align-middle"
              />
            )}
          </div>
        )}

        {/* Inline error + Retry */}
        {message.error && (
          <div
            role="alert"
            className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-900"
          >
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" aria-hidden="true" />
              <span>
                {message.error.message}{" "}
                <span className="font-mono text-rose-700">
                  ({message.error.code})
                </span>
              </span>
            </div>
            {message.questionForRetry && (
              <button
                type="button"
                disabled={isStreamingAny}
                onClick={() => onRetry(message.id)}
                className="inline-flex items-center gap-1 rounded-md border border-rose-300 bg-white px-2.5 py-1 font-medium text-rose-800 hover:bg-rose-100 disabled:opacity-50"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                Retry
              </button>
            )}
          </div>
        )}

        {/* Verified Citation Chips */}
        {!isNotFound && verifiedCitations.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-2.5">
            <span className="text-[11px] font-medium text-slate-500 mr-1">
              Citations:
            </span>
            {verifiedCitations.map((cite) => (
              <CitationBadge
                key={`${cite.file_path}:${cite.start_line}-${cite.end_line}`}
                filePath={cite.file_path}
                startLine={cite.start_line}
                endLine={cite.end_line}
                onOpenSource={onOpenSource}
              />
            ))}
          </div>
        )}

        {/* Collapsible Retrieved Sources */}
        {!isNotFound && retrievedSources.length > 0 && (
          <div className="mt-2 border-t border-slate-100 pt-2">
            <button
              type="button"
              onClick={() => setSourcesExpanded((prev) => !prev)}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-slate-800"
            >
              {sourcesExpanded ? (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Retrieved sources ({retrievedSources.length})
            </button>

            {sourcesExpanded && (
              <ul className="mt-1.5 space-y-1">
                {retrievedSources.map((src) => (
                  <li
                    key={`${src.file_path}:${src.start_line}-${src.end_line}`}
                    className="flex items-center justify-between gap-2 rounded bg-slate-50 px-2 py-1 text-[11px] text-slate-600"
                  >
                    <button
                      type="button"
                      onClick={() =>
                        onOpenSource(src.file_path, src.start_line, src.end_line)
                      }
                      className="truncate font-mono text-sky-700 hover:underline text-left"
                      title={src.file_path}
                    >
                      {src.file_path}:{src.start_line}-{src.end_line}
                    </button>
                    <span className="shrink-0 text-slate-400">{src.language}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {/* Message Actions (Copy, Regenerate) */}
        {!message.isStreaming && message.content && (
          <div className="mt-2 flex items-center gap-3 text-[11px] text-slate-500">
            <button
              type="button"
              onClick={handleCopyAnswer}
              className="inline-flex items-center gap-1 hover:text-slate-800"
            >
              {copiedAnswer ? (
                <>
                  <Check className="h-3 w-3 text-emerald-600" aria-hidden="true" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" aria-hidden="true" />
                  Copy
                </>
              )}
            </button>

            {isLastAssistant && !isStreamingAny && (
              <button
                type="button"
                onClick={onRegenerate}
                className="inline-flex items-center gap-1 hover:text-slate-800"
              >
                <RefreshCw className="h-3 w-3" aria-hidden="true" />
                Regenerate
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
