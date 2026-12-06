import { AlertTriangle, Info, RefreshCw, Wrench } from "lucide-react";

interface ErrorBannerProps {
  error: string | null;
  insufficientContextMessage: string | null;
  canAutoFix: boolean;
  isLoading: boolean;
  onAutoFix: () => void;
  onRetry: () => void;
}

export function ErrorBanner({
  error,
  insufficientContextMessage,
  canAutoFix,
  isLoading,
  onAutoFix,
  onRetry,
}: ErrorBannerProps) {
  if (insufficientContextMessage) {
    return (
      <div
        role="status"
        className="mx-3 mt-3 flex items-start gap-2.5 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700"
      >
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
        <div>
          <p className="font-medium text-slate-900">Not enough context for this diagram</p>
          <p className="mt-0.5 text-xs text-slate-600">{insufficientContextMessage}</p>
        </div>
      </div>
    );
  }

  if (!error) {
    return null;
  }

  return (
    <div
      role="alert"
      className="mx-3 mt-3 flex flex-col gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <AlertTriangle
          className="mt-0.5 h-4 w-4 shrink-0 text-rose-600"
          aria-hidden="true"
        />
        <div className="min-w-0">
          <p className="font-semibold">Diagram syntax or generation issue</p>
          <p className="mt-0.5 break-words text-xs text-rose-800">{error}</p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        {canAutoFix && (
          <button
            type="button"
            disabled={isLoading}
            onClick={onAutoFix}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-100 disabled:opacity-50"
          >
            <Wrench className="h-3.5 w-3.5" aria-hidden="true" />
            Retry / Auto-Fix Syntax
          </button>
        )}
        <button
          type="button"
          disabled={isLoading}
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded-lg bg-rose-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-800 disabled:opacity-50"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </button>
      </div>
    </div>
  );
}
