import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Loader2,
  RotateCcw,
  Wrench,
  X,
} from "lucide-react";
import { validateMermaid } from "../lib/mermaidBridge";

interface MermaidCodeModalProps {
  open: boolean;
  mermaid: string;
  generatedMermaid: string;
  canvasEdited: boolean;
  onApplyMermaid: (nextCode: string) => void;
  onAutoFix: (brokenCode: string, parseError?: string) => Promise<string>;
  onReset: () => void;
  onClose: () => void;
}

const DEBOUNCE_MS = 600;

export function MermaidCodeModal({
  open,
  mermaid,
  generatedMermaid,
  canvasEdited,
  onApplyMermaid,
  onAutoFix,
  onReset,
  onClose,
}: MermaidCodeModalProps) {
  const [draft, setDraft] = useState(mermaid);
  const [validationState, setValidationState] = useState<
    "valid" | "validating" | "invalid"
  >("valid");
  const [parseError, setParseError] = useState<string | null>(null);
  const [pendingCode, setPendingCode] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [fixing, setFixing] = useState(false);
  const [fixError, setFixError] = useState<string | null>(null);

  // 600ms debounced validation + live canvas update (or overwrite warning).
  useEffect(() => {
    if (!open || draft === mermaid) {
      return;
    }

    const timer = window.setTimeout(async () => {
      setValidationState("validating");
      const check = await validateMermaid(draft);
      if (!check.valid) {
        setValidationState("invalid");
        setParseError(check.error);
        setPendingCode(null);
        return;
      }

      setValidationState("valid");
      setParseError(null);

      if (canvasEdited) {
        setPendingCode(draft);
      } else {
        onApplyMermaid(draft);
      }
    }, DEBOUNCE_MS);

    return () => window.clearTimeout(timer);
  }, [draft, mermaid, open, canvasEdited, onApplyMermaid]);

  if (!open) {
    return null;
  }

  const lineCount = draft ? draft.replace(/\r\n/g, "\n").split("\n").length : 0;

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(draft);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // Clipboard may be unavailable.
    }
  }

  async function handleAutoFix() {
    setFixing(true);
    setFixError(null);
    try {
      const fixed = await onAutoFix(draft, parseError ?? undefined);
      setDraft(fixed);
      const check = await validateMermaid(fixed);
      if (check.valid) {
        setValidationState("valid");
        setParseError(null);
        if (canvasEdited) {
          setPendingCode(fixed);
        } else {
          onApplyMermaid(fixed);
        }
      } else {
        setValidationState("invalid");
        setParseError(check.error);
      }
    } catch (err) {
      setFixError(
        err instanceof Error ? err.message : "Auto-fix request failed.",
      );
    } finally {
      setFixing(false);
    }
  }

  function handleReset() {
    if (canvasEdited && generatedMermaid !== mermaid) {
      setDraft(generatedMermaid);
      setPendingCode(generatedMermaid);
      return;
    }
    setDraft(generatedMermaid);
    onReset();
  }

  return (
    <aside
      aria-label="Mermaid Code Editor"
      className="fixed inset-y-0 right-0 z-40 flex w-full max-w-lg flex-col border-l border-slate-200 bg-white shadow-xl"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Mermaid Source Code
          </h2>
          <p className="text-xs text-slate-500">
            {lineCount} lines ·{" "}
            {validationState === "validating"
              ? "Validating..."
              : validationState === "invalid"
                ? "Syntax error (previous canvas preserved)"
                : "Valid Mermaid syntax"}
          </p>
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Close Mermaid code drawer"
          className="rounded-md p-1.5 text-slate-500 hover:bg-slate-200 hover:text-slate-800"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      {/* Action toolbar */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-4 py-2">
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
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

        <button
          type="button"
          disabled={fixing || !draft.trim()}
          onClick={handleAutoFix}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          {fixing ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          ) : (
            <Wrench className="h-3.5 w-3.5" aria-hidden="true" />
          )}
          Auto-Fix Syntax
        </button>

        <button
          type="button"
          disabled={!generatedMermaid || draft === generatedMermaid}
          onClick={handleReset}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          Reset
        </button>

        <span className="ml-auto inline-flex items-center gap-1 text-xs">
          {validationState === "valid" && (
            <span className="inline-flex items-center gap-1 text-emerald-700">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              Synced
            </span>
          )}
          {validationState === "validating" && (
            <span className="inline-flex items-center gap-1 text-slate-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              Checking
            </span>
          )}
        </span>
      </div>

      {/* In-page overwrite warning when manual canvas edits exist */}
      {pendingCode !== null && (
        <div
          role="alert"
          className="mx-4 mt-3 flex flex-col gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle
              className="mt-0.5 h-4 w-4 shrink-0 text-amber-600"
              aria-hidden="true"
            />
            <p>
              You have manual edits on the Excalidraw canvas. Applying this
              Mermaid code will replace your manual canvas changes.
            </p>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setPendingCode(null);
                setDraft(mermaid);
              }}
              className="rounded-md border border-amber-300 bg-white px-2.5 py-1 font-medium text-amber-900 hover:bg-amber-100"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => {
                const codeToApply = pendingCode;
                setPendingCode(null);
                onApplyMermaid(codeToApply);
              }}
              className="rounded-md bg-amber-700 px-2.5 py-1 font-medium text-white hover:bg-amber-800"
            >
              Apply
            </button>
          </div>
        </div>
      )}

      {/* Editor */}
      <div className="flex-1 p-4">
        <textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          spellCheck={false}
          aria-label="Mermaid diagram source editor"
          className="h-full w-full resize-none rounded-lg border border-slate-300 bg-slate-950 p-3 font-mono text-xs leading-relaxed text-slate-100 focus:border-slate-900 focus:outline-none"
        />
      </div>

      {/* Parser or Auto-Fix error */}
      {(parseError || fixError) && (
        <div
          role="alert"
          className="mx-4 mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-900"
        >
          <p className="font-semibold">Mermaid Parse Error</p>
          <p className="mt-0.5 break-words font-mono">{fixError || parseError}</p>
        </div>
      )}
    </aside>
  );
}
