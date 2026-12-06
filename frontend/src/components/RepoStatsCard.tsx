import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Database,
  FileCode2,
  GitCommit,
  Loader2,
  RefreshCw,
  Zap,
} from "lucide-react";
import type { CheckUpdateResponse, RepoMeta } from "../types/api";

interface RepoStatsCardProps {
  repo: RepoMeta;
  updateInfo?: CheckUpdateResponse | null;
  checkingUpdate?: boolean;
  updateError?: string | null;
  isIngesting?: boolean;
  onCheckUpdate?: () => void;
  onReindex?: (force: boolean) => void;
}

export function RepoStatsCard({
  repo,
  updateInfo,
  checkingUpdate = false,
  updateError,
  isIngesting = false,
  onCheckUpdate,
  onReindex,
}: RepoStatsCardProps) {
  const { stats } = repo;
  const shortSha = (repo.commit_sha || stats.commit_sha || "").slice(0, 7);
  const languageEntries = Object.entries(stats.languages || {}).sort(
    (a, b) => b[1] - a[1],
  );

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <h2 className="truncate text-sm font-semibold text-slate-900">
            {repo.repo_name}
          </h2>
          {shortSha && (
            <span className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-600">
              <GitCommit className="h-3 w-3" aria-hidden="true" />
              {shortSha}
            </span>
          )}
          {stats.cached && (
            <span className="inline-flex items-center gap-1 rounded-full border border-sky-200 bg-sky-50 px-2.5 py-0.5 text-xs font-medium text-sky-800">
              <Zap className="h-3 w-3" aria-hidden="true" />
              Cached
            </span>
          )}
          {updateInfo && !updateInfo.up_to_date && (
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800">
              New commits available
            </span>
          )}
          {updateInfo && updateInfo.up_to_date && (
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-800">
              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
              Up to date
            </span>
          )}
        </div>

        <span className="inline-flex items-center gap-1 text-xs text-slate-500">
          <Clock className="h-3.5 w-3.5" aria-hidden="true" />
          {stats.ingestion_seconds.toFixed(2)}s
        </span>
      </div>

      {stats.truncated && (
        <div
          role="status"
          className="mt-3 flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
          Repository was truncated to 300 files (source code prioritized).
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5">
          <FileCode2 className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
          <strong className="font-semibold text-slate-900">
            {stats.total_files}
          </strong>{" "}
          files
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Database className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
          <strong className="font-semibold text-slate-900">
            {stats.total_chunks}
          </strong>{" "}
          chunks
        </span>
      </div>

      {languageEntries.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {languageEntries.map(([lang, count]) => (
            <span
              key={lang}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-700"
            >
              <span>{lang}</span>
              <span className="font-mono text-slate-500">{count}</span>
            </span>
          ))}
        </div>
      )}

      {(onCheckUpdate || onReindex) && (
        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
          {onCheckUpdate && (
            <button
              type="button"
              disabled={checkingUpdate || isIngesting}
              onClick={onCheckUpdate}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-slate-300 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {checkingUpdate ? (
                <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
              ) : (
                <RefreshCw className="h-3 w-3" aria-hidden="true" />
              )}
              Check for updates
            </button>
          )}

          {onReindex && (
            <button
              type="button"
              disabled={isIngesting}
              onClick={() => onReindex(Boolean(updateInfo && !updateInfo.up_to_date))}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:opacity-50 ${
                updateInfo && !updateInfo.up_to_date
                  ? "bg-amber-600 text-white hover:bg-amber-700 focus:ring-amber-300"
                  : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 focus:ring-slate-300"
              }`}
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              Re-index
            </button>
          )}

          {updateError && (
            <span className="text-xs text-rose-600">{updateError}</span>
          )}
        </div>
      )}
    </div>
  );
}
