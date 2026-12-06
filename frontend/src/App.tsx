import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, WifiOff } from "lucide-react";
import { getHealth, type HealthResponse } from "./services/api";

type ConnectionState = "loading" | "connected" | "offline";

export function App() {
  const [status, setStatus] = useState<ConnectionState>("loading");
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function checkBackend() {
      try {
        const data = await getHealth(controller.signal);
        setHealth(data);
        setStatus("connected");
      } catch (err) {
        // Ignore abort errors when the component unmounts
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        // Gracefully show "Backend offline" instead of crashing
        setHealth(null);
        setStatus("offline");
      }
    }

    checkBackend();

    return () => controller.abort();
  }, []);

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900 flex items-center justify-center p-6">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              Repo-to-Architecture
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Phase 1 — Backend &amp; Frontend Connection Check
            </p>
          </div>

          {/* Live Backend Status Badge */}
          {status === "loading" && (
            <span className="inline-flex items-center gap-2 self-start rounded-full border border-amber-200 bg-amber-50 px-3 py-1.5 text-sm font-medium text-amber-800">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Loading
            </span>
          )}

          {status === "connected" && (
            <span className="inline-flex items-center gap-2 self-start rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-sm font-medium text-emerald-800">
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              Connected
            </span>
          )}

          {status === "offline" && (
            <span className="inline-flex items-center gap-2 self-start rounded-full border border-rose-200 bg-rose-50 px-3 py-1.5 text-sm font-medium text-rose-800">
              <WifiOff className="h-4 w-4" aria-hidden="true" />
              Backend offline
            </span>
          )}
        </div>

        <div className="mt-6 rounded-xl bg-slate-50 p-4 text-sm text-slate-600 border border-slate-100">
          {status === "loading" && <p>Checking FastAPI server at /api/health...</p>}
          {status === "connected" && health && (
            <p>
              FastAPI backend is healthy (status:{" "}
              <code className="font-mono text-slate-800">{health.status}</code>,
              version:{" "}
              <code className="font-mono text-slate-800">{health.version}</code>).
            </p>
          )}
          {status === "offline" && (
            <p>
              Could not reach the FastAPI backend. Start uvicorn on port 8000 and
              refresh this page.
            </p>
          )}
        </div>
      </div>
    </main>
  );
}

export default App;
