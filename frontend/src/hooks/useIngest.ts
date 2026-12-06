import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getIngestStatus, reindexRepo, startIngest } from "../services/api";
import type { JobStatus, RepoStats } from "../types/api";

const POLL_INTERVAL_MS = 1000;
const MAX_POLL_DURATION_MS = 5 * 60 * 1000; // 5 minutes

export interface IngestError {
  code: string;
  message: string;
}

export interface IngestResult {
  repoId: string;
  stats: RepoStats;
}

function mapErrorCodeToMessage(code: string, fallback: string): string {
  switch (code) {
    case "INVALID_URL":
      return "Please enter a valid public GitHub repository URL (https://github.com/owner/repo).";
    case "REPO_NOT_FOUND":
      return "Repository not found or is private. Only public GitHub repositories are supported.";
    case "REPO_TOO_LARGE":
      return fallback || "Repository exceeds the 50 MB size limit.";
    case "NO_SOURCE_FILES":
      return "No supported source files were found in this repository.";
    case "RATE_LIMITED":
      return "Too many requests. Please wait a moment and try again.";
    case "CLONE_TIMEOUT":
      return "Cloning this repository timed out. Try a smaller repository or retry.";
    default:
      return fallback || "Repository ingestion failed. Please try again.";
  }
}

export function useIngest(onComplete?: (result: IngestResult) => void) {
  const [status, setStatus] = useState<JobStatus | "idle">("idle");
  const [progressMessage, setProgressMessage] = useState<string>("");
  const [error, setError] = useState<IngestError | null>(null);
  const [result, setResult] = useState<IngestResult | null>(null);
  const [lastUrl, setLastUrl] = useState<string>("");

  const timerRef = useRef<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const onCompleteRef = useRef(onComplete);
  useEffect(() => {
    onCompleteRef.current = onComplete;
  }, [onComplete]);

  const stopPolling = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => stopPolling();
  }, [stopPolling]);

  const runJob = useCallback(
    async (starter: (signal: AbortSignal) => Promise<{ job_id: string }>) => {
      stopPolling();
      setError(null);
      setResult(null);
      setStatus("queued");
      setProgressMessage("Submitting repository...");

      const controller = new AbortController();
      abortRef.current = controller;
      const deadline = Date.now() + MAX_POLL_DURATION_MS;

      try {
        const { job_id: jobId } = await starter(controller.signal);

        const poll = async () => {
          if (controller.signal.aborted) {
            return;
          }
          if (Date.now() > deadline) {
            setStatus("error");
            setError({
              code: "CLONE_TIMEOUT",
              message: "Ingestion polling timed out after 5 minutes. Please retry.",
            });
            return;
          }

          try {
            const job = await getIngestStatus(jobId, controller.signal);
            if (controller.signal.aborted) {
              return;
            }

            setStatus(job.status);
            setProgressMessage(job.progress_message);

            if (job.status === "done" && job.repo_id && job.stats) {
              const finalResult: IngestResult = {
                repoId: job.repo_id,
                stats: job.stats,
              };
              setResult(finalResult);
              onCompleteRef.current?.(finalResult);
              return;
            }

            if (job.status === "error") {
              const code = job.error?.code || "INTERNAL";
              const msg = mapErrorCodeToMessage(
                code,
                job.error?.message || job.progress_message,
              );
              setError({ code, message: msg });
              return;
            }

            timerRef.current = window.setTimeout(poll, POLL_INTERVAL_MS);
          } catch (err) {
            if (err instanceof DOMException && err.name === "AbortError") {
              return;
            }
            const code = err instanceof ApiError ? err.code : "INTERNAL";
            const msg =
              err instanceof ApiError
                ? mapErrorCodeToMessage(code, err.message)
                : "Lost connection while checking ingestion status.";
            setStatus("error");
            setError({ code, message: msg });
          }
        };

        timerRef.current = window.setTimeout(poll, POLL_INTERVAL_MS);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        const code = err instanceof ApiError ? err.code : "INTERNAL";
        const msg =
          err instanceof ApiError
            ? mapErrorCodeToMessage(code, err.message)
            : "Could not reach backend server.";
        setStatus("error");
        setError({ code, message: msg });
      }
    },
    [stopPolling],
  );

  const submitUrl = useCallback(
    async (rawUrl: string) => {
      const url = rawUrl.trim();
      if (!url) {
        return;
      }
      setLastUrl(url);
      await runJob((signal) => startIngest(url, signal));
    },
    [runJob],
  );

  const triggerReindex = useCallback(
    async (repoId: string, force = false) => {
      await runJob((signal) => reindexRepo(repoId, force, signal));
    },
    [runJob],
  );

  const retry = useCallback(() => {
    if (lastUrl) {
      void submitUrl(lastUrl);
    }
  }, [lastUrl, submitUrl]);

  const reset = useCallback(() => {
    stopPolling();
    setStatus("idle");
    setProgressMessage("");
    setError(null);
    setResult(null);
  }, [stopPolling]);

  const isIngesting =
    status === "queued" ||
    status === "cloning" ||
    status === "filtering" ||
    status === "chunking" ||
    status === "embedding";

  return {
    status,
    progressMessage,
    error,
    result,
    lastUrl,
    isIngesting,
    submitUrl,
    triggerReindex,
    retry,
    reset,
  };
}
