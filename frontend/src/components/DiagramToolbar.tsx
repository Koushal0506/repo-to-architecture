import type { FormEvent } from "react";
import {
  Code2,
  Download,
  FileJson,
  Image,
  Loader2,
  Play,
  RefreshCw,
  ShieldCheck,
  Square,
} from "lucide-react";
import type { DiagramStatus } from "../hooks/useDiagram";
import type { DiagramAccuracyBreakdown, DiagramMode } from "../types/api";

interface DiagramToolbarProps {
  hasRepo: boolean;
  hasDiagram: boolean;
  canExport: boolean;
  codeDrawerOpen: boolean;
  onToggleCodeDrawer: () => void;
  mode: DiagramMode;
  onModeChange: (mode: DiagramMode) => void;
  focus: string;
  onFocusChange: (focus: string) => void;
  status: DiagramStatus;
  isLoading: boolean;
  elapsedSeconds: number;
  accuracyPercent: number | null;
  accuracyBreakdown: DiagramAccuracyBreakdown | null;
  exportNotice: { ok: boolean; text: string } | null;
  onGenerate: () => void;
  onRegenerate: () => void;
  onCancel: () => void;
  onExportPng: () => void;
  onExportSvg: () => void;
  onExportExcalidraw: () => void;
}

const MODE_OPTIONS: { value: DiagramMode; label: string }[] = [
  { value: "architecture", label: "System Architecture" },
  { value: "sequence", label: "API Request Sequence" },
  { value: "er", label: "Database ER" },
  { value: "usecase", label: "User Roles & Use-Case Flow" },
];

export function DiagramToolbar({
  hasRepo,
  hasDiagram,
  canExport,
  codeDrawerOpen,
  onToggleCodeDrawer,
  mode,
  onModeChange,
  focus,
  onFocusChange,
  status,
  isLoading,
  elapsedSeconds,
  accuracyPercent,
  accuracyBreakdown,
  exportNotice,
  onGenerate,
  onRegenerate,
  onCancel,
  onExportPng,
  onExportSvg,
  onExportExcalidraw,
}: DiagramToolbarProps) {
  const needsFocus = mode === "sequence" && !focus.trim();

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!hasRepo || isLoading || needsFocus) {
      return;
    }
    onGenerate();
  }

  const loadingLabel =
    status === "repairing"
      ? `Fixing syntax (${elapsedSeconds}s)`
      : status === "validating"
        ? `Validating (${elapsedSeconds}s)`
        : `Generating (${elapsedSeconds}s)`;

  const exportDisabledTitle = canExport
    ? undefined
    : "Generate a diagram first to export";

  return (
    <div className="border-b border-slate-200 bg-white px-3 py-2.5">
      <form
        onSubmit={handleSubmit}
        className="flex flex-wrap items-center gap-2"
      >
        <select
          aria-label="Diagram mode"
          value={mode}
          disabled={!hasRepo || isLoading}
          onChange={(e) => onModeChange(e.target.value as DiagramMode)}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 focus:border-slate-900 focus:outline-none disabled:cursor-not-allowed disabled:bg-slate-100"
        >
          {MODE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>

        {mode === "sequence" && (
          <input
            type="text"
            value={focus}
            maxLength={300}
            disabled={!hasRepo || isLoading}
            onChange={(e) => onFocusChange(e.target.value)}
            placeholder="Focus (e.g. user login, create note)"
            aria-label="Sequence diagram focus"
            className="min-w-[180px] flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none disabled:cursor-not-allowed disabled:bg-slate-100"
          />
        )}

        {isLoading ? (
          <>
            <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white">
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              {loadingLabel}
            </span>
            <button
              type="button"
              onClick={onCancel}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-300 bg-rose-50 px-2.5 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-100"
            >
              <Square className="h-3 w-3 fill-current" aria-hidden="true" />
              Cancel
            </button>
          </>
        ) : (
          <>
            <button
              type="submit"
              disabled={!hasRepo || needsFocus}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-400 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              Generate
            </button>

            <button
              type="button"
              disabled={!hasRepo || !hasDiagram || needsFocus}
              onClick={onRegenerate}
              title={
                hasDiagram
                  ? "Regenerate diagram for this mode"
                  : "Generate a diagram first"
              }
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Regenerate
            </button>
          </>
        )}

        <button
          type="button"
          disabled={!hasDiagram || isLoading}
          onClick={onToggleCodeDrawer}
          aria-pressed={codeDrawerOpen}
          title={hasDiagram ? "View or edit Mermaid source" : "Generate a diagram first"}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
            codeDrawerOpen
              ? "border-slate-900 bg-slate-900 text-white"
              : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
          }`}
        >
          <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
          Mermaid Code
        </button>

        {hasDiagram && accuracyPercent !== null && !isLoading && (
          <span
            role="status"
            aria-label={`Architecture accuracy ${accuracyPercent} percent`}
            title={
              accuracyBreakdown
                ? `Code grounding: ${accuracyBreakdown.grounding ?? 0}/50 · Context coverage: ${accuracyBreakdown.coverage ?? 0}/25 · Syntax validity: ${accuracyBreakdown.structure ?? 0}/25`
                : `Estimated architecture accuracy: ${accuracyPercent}%`
            }
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold ${
              accuracyPercent >= 80
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : accuracyPercent >= 60
                  ? "border-amber-200 bg-amber-50 text-amber-800"
                  : "border-rose-200 bg-rose-50 text-rose-800"
            }`}
          >
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            Accuracy: {accuracyPercent}%
          </span>
        )}

        {/* Export buttons */}
        <div className="ml-auto flex items-center gap-1.5">
          <button
            type="button"
            disabled={!canExport || isLoading}
            onClick={onExportPng}
            title={exportDisabledTitle || "Export 2x PNG (white background)"}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Image className="h-3.5 w-3.5" aria-hidden="true" />
            PNG
          </button>

          <button
            type="button"
            disabled={!canExport || isLoading}
            onClick={onExportSvg}
            title={exportDisabledTitle || "Export SVG"}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            SVG
          </button>

          <button
            type="button"
            disabled={!canExport || isLoading}
            onClick={onExportExcalidraw}
            title={exportDisabledTitle || "Export .excalidraw JSON"}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <FileJson className="h-3.5 w-3.5" aria-hidden="true" />
            .excalidraw
          </button>
        </div>
      </form>

      {!hasRepo && (
        <p className="mt-1.5 text-xs text-slate-500">
          Index or select a repository to generate diagrams.
        </p>
      )}

      {exportNotice && (
        <p
          role="status"
          className={`mt-1.5 text-xs font-medium ${
            exportNotice.ok ? "text-emerald-700" : "text-rose-700"
          }`}
        >
          {exportNotice.text}
        </p>
      )}
    </div>
  );
}
