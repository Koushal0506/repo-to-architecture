import { AlertCircle, CheckCircle2, Loader2, RotateCcw } from "lucide-react";
import type { IngestError } from "../hooks/useIngest";
import type { JobStatus } from "../types/api";

interface IngestProgressProps {
  status: JobStatus | "idle";
  progressMessage: string;
  error: IngestError | null;
  onRetry: () => void;
}

const STAGES: { key: JobStatus; label: string }[] = [
  { key: "cloning", label: "Cloning" },
  { key: "filtering", label: "Filtering" },
  { key: "chunking", label: "Chunking" },
  { key: "embedding", label: "Embedding" },
  { key: "done", label: "Ready" },
];

function getStageIndex(status: JobStatus | "idle"): number {
  if (status === "queued") return -1;
  return STAGES.findIndex((s) => s.key === status);
}

export function IngestProgress({
  status,
  progressMessage,
  error,
  onRetry,
}: IngestProgressProps) {
  if (status === "idle") {
    return null;
  }

  if (status === "error" && error) {
    return (
      <div
        role="alert"
        className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900"
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2.5">
            <AlertCircle
              className="mt-0.5 h-4 w-4 shrink-0 text-rose-600"
              aria-hidden="true"
            />
            <div>
              <p className="font-semibold">
                Ingestion failed{" "}
                <span className="font-mono text-xs font-normal text-rose-700">
                  ({error.code})
                </span>
              </p>
              <p className="mt-0.5 text-rose-800">{error.message}</p>
            </div>
          </div>

          <button
            type="button"
            onClick={onRetry}
            className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-100 focus:outline-none focus:ring-2 focus:ring-rose-300 sm:self-center"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        </div>
      </div>
    );
  }

  const activeIndex = getStageIndex(status);

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center gap-2">
        {STAGES.map((stage, idx) => {
          const isDone = status === "done" || (activeIndex >= 0 && idx < activeIndex);
          const isCurrent = status !== "done" && idx === activeIndex;

          return (
            <div key={stage.key} className="flex items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium border ${
                  isDone
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : isCurrent
                      ? "border-slate-900 bg-slate-900 text-white"
                      : "border-slate-200 bg-slate-50 text-slate-500"
                }`}
              >
                {isDone ? (
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                ) : isCurrent ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : null}
                {stage.label}
              </span>
              {idx < STAGES.length - 1 && (
                <span className="text-slate-300" aria-hidden="true">
                  /
                </span>
              )}
            </div>
          );
        })}
      </div>

      {progressMessage && (
        <p className="mt-2.5 text-xs text-slate-600">{progressMessage}</p>
      )}
    </div>
  );
}
