import { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, Check, Copy, FileCode2, Loader2, X } from "lucide-react";
import type { RepoFileContent } from "../types/api";

interface SourceViewerProps {
  file: RepoFileContent | null;
  loading: boolean;
  error: string | null;
  startLine?: number;
  endLine?: number;
  onClose: () => void;
}

export function SourceViewer({
  file,
  loading,
  error,
  startLine,
  endLine,
  onClose,
}: SourceViewerProps) {
  const [copied, setCopied] = useState(false);
  const firstHighlightRef = useRef<HTMLDivElement | null>(null);

  const lines = useMemo(() => {
    if (!file) {
      return [];
    }
    return file.content.replace(/\r\n/g, "\n").split("\n");
  }, [file]);

  const highlightStart = startLine && startLine > 0 ? startLine : null;
  const highlightEnd =
    highlightStart !== null
      ? Math.max(highlightStart, endLine && endLine > 0 ? endLine : highlightStart)
      : null;

  useEffect(() => {
    if (highlightStart !== null && firstHighlightRef.current) {
      firstHighlightRef.current.scrollIntoView({
        block: "center",
        behavior: "smooth",
      });
    }
  }, [file?.path, highlightStart, highlightEnd]);

  async function handleCopy() {
    if (!file) {
      return;
    }
    try {
      await navigator.clipboard.writeText(file.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard may be unavailable in restricted contexts.
    }
  }

  return (
    <aside
      aria-label="Source Code Viewer"
      className="flex h-full flex-col border-l border-slate-200 bg-white"
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <FileCode2 className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
          <span
            className="truncate font-mono text-xs font-semibold text-slate-900"
            title={file?.path || ""}
          >
            {file?.path || "Source Viewer"}
          </span>
          {file && (
            <span className="hidden sm:inline-flex shrink-0 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[11px] text-slate-600">
              {file.language} · {file.line_count} lines
            </span>
          )}
          {highlightStart !== null && (
            <span className="shrink-0 rounded bg-amber-100 px-1.5 py-0.5 font-mono text-[11px] font-medium text-amber-900">
              L{highlightStart}
              {highlightEnd && highlightEnd !== highlightStart
                ? `–${highlightEnd}`
                : ""}
            </span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1">
          {file && (
            <button
              type="button"
              onClick={handleCopy}
              aria-label="Copy source code"
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  Copy
                </>
              )}
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="Close source viewer"
            className="rounded-md p-1 text-slate-500 hover:bg-slate-200 hover:text-slate-800"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-auto bg-white">
        {loading && (
          <div className="flex h-full items-center justify-center gap-2 p-6 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Loading source file...
          </div>
        )}

        {!loading && error && (
          <div className="m-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {!loading && !error && !file && (
          <div className="flex h-full items-center justify-center p-6 text-sm text-slate-500">
            Select a file from the explorer to inspect its source.
          </div>
        )}

        {!loading && !error && file && (
          <div className="min-w-max py-2 font-mono text-xs leading-5">
            {lines.map((lineText, idx) => {
              const lineNo = idx + 1;
              const isHighlighted =
                highlightStart !== null &&
                highlightEnd !== null &&
                lineNo >= highlightStart &&
                lineNo <= highlightEnd;
              const isFirstHighlight = lineNo === highlightStart;

              return (
                <div
                  key={lineNo}
                  ref={isFirstHighlight ? firstHighlightRef : undefined}
                  className={`flex px-3 ${
                    isHighlighted ? "bg-amber-100/80" : "hover:bg-slate-50"
                  }`}
                >
                  <span className="w-12 shrink-0 select-none pr-3 text-right text-slate-400">
                    {lineNo}
                  </span>
                  <span className="whitespace-pre text-slate-800">
                    {lineText || " "}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </aside>
  );
}
