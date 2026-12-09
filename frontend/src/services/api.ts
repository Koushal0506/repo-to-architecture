/**
 * Typed API client for communicating with the Repo-to-Architecture FastAPI backend.
 */

import { readSseStream } from "../lib/sse";
import type {
  ApiErrorBody,
  ChatEvent,
  CheckUpdateResponse,
  DeleteRepoResponse,
  DiagramMode,
  DiagramResponse,
  FixMermaidResponse,
  HealthResponse,
  HistoryMessage,
  IngestAcceptedResponse,
  IngestJob,
  RepoFileContent,
  RepoFileEntry,
  RepoListItem,
  RepoMeta,
} from "../types/api";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL?.trim() ||
  "https://backend-production-24130fe7.up.railway.app"
).replace(/\/+$/, "");

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as Partial<ApiErrorBody>;
    if (body?.error && typeof body.error.message === "string") {
      return new ApiError(
        response.status,
        body.error.code || "HTTP_ERROR",
        body.error.message,
      );
    }
  } catch {
    // Non-JSON error body; fall through to generic status message.
  }
  return new ApiError(
    response.status,
    "HTTP_ERROR",
    `Request failed with status ${response.status}.`,
  );
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init.headers,
    },
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  return (await response.json()) as T;
}

export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/health", { method: "GET", signal });
}

export async function startIngest(
  url: string,
  signal?: AbortSignal,
): Promise<IngestAcceptedResponse> {
  return requestJson<IngestAcceptedResponse>("/api/ingest", {
    method: "POST",
    body: JSON.stringify({ url }),
    signal,
  });
}

export async function getIngestStatus(
  jobId: string,
  signal?: AbortSignal,
): Promise<IngestJob> {
  return requestJson<IngestJob>(`/api/ingest/${encodeURIComponent(jobId)}`, {
    method: "GET",
    signal,
  });
}

export async function listRepos(
  signal?: AbortSignal,
): Promise<RepoListItem[]> {
  return requestJson<RepoListItem[]>("/api/repos", { method: "GET", signal });
}

export async function getRepo(
  id: string,
  signal?: AbortSignal,
): Promise<RepoMeta> {
  return requestJson<RepoMeta>(`/api/repos/${encodeURIComponent(id)}`, {
    method: "GET",
    signal,
  });
}

export async function listRepoFiles(
  repoId: string,
  signal?: AbortSignal,
): Promise<RepoFileEntry[]> {
  return requestJson<RepoFileEntry[]>(
    `/api/repos/${encodeURIComponent(repoId)}/files`,
    { method: "GET", signal },
  );
}

export async function getRepoFile(
  repoId: string,
  path: string,
  signal?: AbortSignal,
): Promise<RepoFileContent> {
  const query = new URLSearchParams({ path }).toString();
  return requestJson<RepoFileContent>(
    `/api/repos/${encodeURIComponent(repoId)}/file?${query}`,
    { method: "GET", signal },
  );
}

export async function chatStream(
  repoId: string,
  question: string,
  history: HistoryMessage[],
  onEvent: (event: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_id: repoId, question, history }),
    signal,
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (!response.body) {
    throw new ApiError(502, "STREAM_ERROR", "Streaming response body missing.");
  }

  await readSseStream(response.body, onEvent);
}

export async function generateDiagram(
  repoId: string,
  mode: DiagramMode,
  focus?: string,
  signal?: AbortSignal,
): Promise<DiagramResponse> {
  const payload: { repo_id: string; mode: DiagramMode; focus?: string } = {
    repo_id: repoId,
    mode,
  };
  if (focus !== undefined) {
    payload.focus = focus;
  }

  return requestJson<DiagramResponse>("/api/generate-diagram", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function fixMermaid(
  mermaid: string,
  mode: DiagramMode,
  error?: string,
  signal?: AbortSignal,
): Promise<FixMermaidResponse> {
  const payload: { mermaid: string; mode: DiagramMode; error?: string } = {
    mermaid,
    mode,
  };
  if (error !== undefined) {
    payload.error = error;
  }

  return requestJson<FixMermaidResponse>("/api/fix-mermaid", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function checkRepoUpdate(
  repoId: string,
  signal?: AbortSignal,
): Promise<CheckUpdateResponse> {
  return requestJson<CheckUpdateResponse>(
    `/api/repos/${encodeURIComponent(repoId)}/check-update`,
    { method: "GET", signal },
  );
}

export async function reindexRepo(
  repoId: string,
  force = false,
  signal?: AbortSignal,
): Promise<IngestAcceptedResponse> {
  return requestJson<IngestAcceptedResponse>(
    `/api/repos/${encodeURIComponent(repoId)}/reindex`,
    {
      method: "POST",
      body: JSON.stringify({ force }),
      signal,
    },
  );
}

export async function deleteRepo(
  repoId: string,
  signal?: AbortSignal,
): Promise<DeleteRepoResponse> {
  return requestJson<DeleteRepoResponse>(
    `/api/repos/${encodeURIComponent(repoId)}`,
    { method: "DELETE", signal },
  );
}
