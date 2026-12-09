/**
 * TypeScript contracts matching backend/app/schemas.py and rag_chain.py SSE events.
 */

export interface ApiErrorDetail {
  code: string;
  message: string;
}

export interface ApiErrorBody {
  error: ApiErrorDetail;
}

export interface HealthResponse {
  status: string;
  version: string;
  embedding_loaded: boolean;
  llm_provider: string;
  llm_configured: boolean;
}

export type JobStatus =
  | "queued"
  | "cloning"
  | "filtering"
  | "chunking"
  | "embedding"
  | "done"
  | "error";

export interface RepoStats {
  total_files: number;
  total_chunks: number;
  languages: Record<string, number>;
  ingestion_seconds: number;
  commit_sha: string;
  truncated: boolean;
  cached: boolean;
}

export interface IngestAcceptedResponse {
  job_id: string;
}

export interface IngestJob {
  status: JobStatus;
  progress_message: string;
  repo_id: string | null;
  stats: RepoStats | null;
  error: ApiErrorDetail | null;
}

export interface RepoListItem {
  repo_id: string;
  repo_name: string;
  url: string;
  stats: Partial<RepoStats>;
  created_at: string;
}

export interface RepoFileEntry {
  path: string;
  language: string;
  size: number;
}

export interface RepoFileContent {
  path: string;
  language: string;
  content: string;
  line_count: number;
}

export interface RepoMeta {
  repo_id: string;
  repo_name: string;
  repo_url: string;
  commit_sha: string;
  created_at: string;
  stats: RepoStats;
  files: RepoFileEntry[];
}

export interface ChatSource {
  file_path: string;
  start_line: number;
  end_line: number;
  language: string;
  snippet: string;
}

export interface HistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export interface VerifiedCitation {
  file_path: string;
  start_line: number;
  end_line: number;
}

export type ChatEvent =
  | { type: "sources"; sources: ChatSource[] }
  | { type: "token"; text: string }
  | { type: "done"; cited: VerifiedCitation[] }
  | { type: "error"; code: string; message: string };

export type DiagramMode = "architecture" | "sequence" | "er" | "usecase";

export interface DiagramSource {
  file_path: string;
  start_line: number;
  end_line: number;
}

export interface DiagramAccuracyBreakdown {
  grounding?: number;
  coverage?: number;
  structure?: number;
}

export interface DiagramResponse {
  mode: DiagramMode;
  mermaid: string;
  sources: DiagramSource[];
  generation_seconds: number;
  repaired: boolean;
  warnings: string[];
  accuracy_percent?: number;
  accuracy_breakdown?: DiagramAccuracyBreakdown;
}

export interface FixMermaidResponse {
  mermaid: string;
  repaired: boolean;
}

export interface CheckUpdateResponse {
  up_to_date: boolean;
  indexed_sha: string;
  remote_sha: string | null;
}

export interface DeleteRepoResponse {
  deleted: boolean;
  repo_id: string;
}
