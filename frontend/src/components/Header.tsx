import { CheckCircle2, GitBranch, Loader2, WifiOff } from "lucide-react";
import type { HealthResponse, RepoMeta } from "../types/api";

export type ConnectionState = "loading" | "connected" | "offline";

interface HeaderProps {
  connectionStatus: ConnectionState;
  health: HealthResponse | null;
  currentRepo: RepoMeta | null;
}

export function Header({
  connectionStatus,
  health,
  currentRepo,
}: HeaderProps) {
  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-6">
      <div className="flex items-center gap-3 min-w-0">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-900 text-white">
          <GitBranch className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <h1 className="truncate text-base font-semibold tracking-tight text-slate-900">
            Repo-to-Architecture
          </h1>
        </div>
        {currentRepo && (
          <span className="hidden sm:inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700 truncate max-w-[260px]">
            {currentRepo.repo_name}
          </span>
        )}
      </div>

      <div className="flex items-center gap-3 shrink-0">
        {connectionStatus === "loading" && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800">
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            Connecting
          </span>
        )}
        {connectionStatus === "connected" && (
          <span
            className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800"
            title={
              health
                ? `Provider: ${health.llm_provider} (${health.llm_configured ? "configured" : "key missing"})`
                : "Backend connected"
            }
          >
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            Backend ready
          </span>
        )}
        {connectionStatus === "offline" && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-800">
            <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
            Backend offline
          </span>
        )}
      </div>
    </header>
  );
}
