import { useCallback, useEffect, useRef, useState } from "react";
import type { ExcalidrawImperativeAPI } from "@excalidraw/excalidraw/types";
import { AlertTriangle, FolderTree, Layers, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { ChatPanel } from "./components/ChatPanel";
import { DiagramToolbar } from "./components/DiagramToolbar";
import { EmptyState } from "./components/EmptyState";
import { ErrorBanner } from "./components/ErrorBanner";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { ExcalidrawCanvas } from "./components/ExcalidrawCanvas";
import { FileExplorer } from "./components/FileExplorer";
import { Header, type ConnectionState } from "./components/Header";
import { IngestProgress } from "./components/IngestProgress";
import { MermaidCodeModal } from "./components/MermaidCodeModal";
import { RepoInputBar } from "./components/RepoInputBar";
import { RepoSwitcher } from "./components/RepoSwitcher";
import { SampleRepos } from "./components/SampleRepos";
import { SourceViewer } from "./components/SourceViewer";
import { WorkspaceLayout } from "./components/WorkspaceLayout";
import { useChat } from "./hooks/useChat";
import { useDiagram } from "./hooks/useDiagram";
import { useIngest, type IngestResult } from "./hooks/useIngest";
import {
  exportExcalidraw,
  exportPng,
  exportSvg,
} from "./lib/exporters";
import {
  ApiError,
  checkRepoUpdate,
  deleteRepo,
  getHealth,
  getRepo,
  getRepoFile,
  listRepos,
} from "./services/api";
import type {
  CheckUpdateResponse,
  HealthResponse,
  RepoFileContent,
  RepoListItem,
  RepoMeta,
} from "./types/api";

const LAST_REPO_STORAGE_KEY = "repo_to_arch_last_repo_id";

function readStoredRepoId(): string {
  try {
    return window.localStorage.getItem(LAST_REPO_STORAGE_KEY) || "";
  } catch {
    return "";
  }
}

function writeStoredRepoId(repoId: string): void {
  try {
    window.localStorage.setItem(LAST_REPO_STORAGE_KEY, repoId);
  } catch {
    // Ignore storage errors.
  }
}

function clearStoredRepoId(): void {
  try {
    window.localStorage.removeItem(LAST_REPO_STORAGE_KEY);
  } catch {
    // Ignore storage errors.
  }
}

interface SourceTarget {
  path: string;
  startLine?: number;
  endLine?: number;
}

export function App() {
  const [connectionStatus, setConnectionStatus] =
    useState<ConnectionState>("loading");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [repos, setRepos] = useState<RepoListItem[]>([]);
  const [currentRepo, setCurrentRepo] = useState<RepoMeta | null>(null);
  const [switchError, setSwitchError] = useState<string | null>(null);

  // Update check state
  const [updateInfo, setUpdateInfo] = useState<CheckUpdateResponse | null>(null);
  const [checkingUpdate, setCheckingUpdate] = useState(false);
  const [updateError, setUpdateError] = useState<string | null>(null);

  // File explorer + non-destructive source viewer state
  const [filesOpen, setFilesOpen] = useState(true);
  const [sourceTarget, setSourceTarget] = useState<SourceTarget | null>(null);
  const [sourceFile, setSourceFile] = useState<RepoFileContent | null>(null);
  const [sourceLoading, setSourceLoading] = useState(false);
  const [sourceError, setSourceError] = useState<string | null>(null);
  const sourceAbortRef = useRef<AbortController | null>(null);

  const chat = useChat(currentRepo?.repo_id ?? null);
  const diagram = useDiagram(currentRepo?.repo_id ?? null);

  const [excalidrawAPI, setExcalidrawAPI] =
    useState<ExcalidrawImperativeAPI | null>(null);
  const [canvasError, setCanvasError] = useState<string | null>(null);
  const [isImageFallback, setIsImageFallback] = useState(false);
  const [codeDrawerOpen, setCodeDrawerOpen] = useState(false);
  const [canvasEdited, setCanvasEdited] = useState(false);
  const [confirmRegenerate, setConfirmRegenerate] = useState(false);
  const [exportNotice, setExportNotice] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);

  const reindexOriginRepoIdRef = useRef<string | null>(null);

  const closeSource = useCallback(() => {
    sourceAbortRef.current?.abort();
    setSourceTarget(null);
    setSourceFile(null);
    setSourceError(null);
    setSourceLoading(false);
  }, []);

  const openSource = useCallback(
    async (filePath: string, startLine?: number, endLine?: number) => {
      if (!currentRepo) {
        return;
      }
      sourceAbortRef.current?.abort();
      const controller = new AbortController();
      sourceAbortRef.current = controller;

      setSourceTarget({ path: filePath, startLine, endLine });
      setSourceLoading(true);
      setSourceError(null);

      try {
        const data = await getRepoFile(
          currentRepo.repo_id,
          filePath,
          controller.signal,
        );
        setSourceFile(data);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setSourceFile(null);
        setSourceError(
          err instanceof ApiError ? err.message : "Could not load source file.",
        );
      } finally {
        setSourceLoading(false);
      }
    },
    [currentRepo],
  );

  const refreshRepoList = useCallback(async () => {
    try {
      const items = await listRepos();
      setRepos(items);
      return items;
    } catch {
      return [];
    }
  }, []);

  const handleIngestComplete = useCallback(
    async (res: IngestResult) => {
      closeSource();
      setUpdateInfo(null);
      setUpdateError(null);
      setCanvasError(null);
      setCanvasEdited(false);
      setConfirmRegenerate(false);

      const wasReindex = reindexOriginRepoIdRef.current === res.repoId;
      reindexOriginRepoIdRef.current = null;

      try {
        const meta = await getRepo(res.repoId);
        setCurrentRepo({ ...meta, stats: res.stats });
        writeStoredRepoId(res.repoId);
        diagram.clearAllForRepo(res.repoId);
        if (wasReindex) {
          chat.addSystemNote(
            res.repoId,
            "Repository was re-indexed. Subsequent answers reflect the updated codebase.",
          );
        }
      } catch {
        setSwitchError("Repository was indexed, but metadata failed to load.");
      }
      await refreshRepoList();
    },
    [closeSource, refreshRepoList, diagram, chat],
  );

  const ingest = useIngest(handleIngestComplete);

  const loadRepoById = useCallback(
    async (repoId: string) => {
      setSwitchError(null);
      setUpdateInfo(null);
      setUpdateError(null);
      setCanvasError(null);
      setCanvasEdited(false);
      setConfirmRegenerate(false);
      closeSource();
      try {
        const meta = await getRepo(repoId);
        setCurrentRepo(meta);
        writeStoredRepoId(repoId);
        diagram.switchRepo(repoId);
      } catch {
        setSwitchError("Could not load the selected repository.");
      }
    },
    [closeSource, diagram],
  );

  useEffect(() => {
    const controller = new AbortController();

    async function init() {
      try {
        const healthData = await getHealth(controller.signal);
        setHealth(healthData);
        setConnectionStatus("connected");

        const items = await listRepos(controller.signal);
        setRepos(items);

        const storedId = readStoredRepoId();
        if (storedId && items.some((r) => r.repo_id === storedId)) {
          const meta = await getRepo(storedId, controller.signal);
          setCurrentRepo(meta);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setHealth(null);
        setConnectionStatus("offline");
      }
    }

    init();
    return () => {
      controller.abort();
      sourceAbortRef.current?.abort();
    };
  }, []);

  async function handleCheckUpdate() {
    if (!currentRepo) return;
    setCheckingUpdate(true);
    setUpdateError(null);
    try {
      const info = await checkRepoUpdate(currentRepo.repo_id);
      setUpdateInfo(info);
    } catch (err) {
      setUpdateError(
        err instanceof ApiError ? err.message : "Could not check for updates.",
      );
    } finally {
      setCheckingUpdate(false);
    }
  }

  function handleReindex(force: boolean) {
    if (!currentRepo) return;
    setSwitchError(null);
    reindexOriginRepoIdRef.current = currentRepo.repo_id;
    void ingest.triggerReindex(currentRepo.repo_id, force);
  }

  async function handleDeleteRepo(repoId: string) {
    setSwitchError(null);
    try {
      await deleteRepo(repoId);
      diagram.clearAllForRepo(repoId);
      const updated = await refreshRepoList();
      if (currentRepo?.repo_id === repoId) {
        closeSource();
        setCodeDrawerOpen(false);
        setUpdateInfo(null);
        if (updated.length > 0) {
          await loadRepoById(updated[0].repo_id);
        } else {
          setCurrentRepo(null);
          clearStoredRepoId();
          diagram.switchRepo(null);
        }
      }
    } catch (err) {
      setSwitchError(
        err instanceof ApiError ? err.message : "Failed to delete repository.",
      );
    }
  }

  const handleCanvasRenderError = useCallback((msg: string) => {
    setCanvasError(msg);
  }, []);

  const handleConversionInfo = useCallback(
    (info: { isImageFallback: boolean }) => {
      setCanvasError(null);
      setIsImageFallback(info.isImageFallback);
    },
    [],
  );

  const handleCanvasEdited = useCallback(() => {
    setCanvasEdited(true);
  }, []);

  function runRegenerate() {
    setConfirmRegenerate(false);
    setCanvasError(null);
    setCanvasEdited(false);
    void diagram.generate();
  }

  function handleRegenerateClick() {
    if (canvasEdited) {
      setConfirmRegenerate(true);
      return;
    }
    runRegenerate();
  }

  async function handleExport(kind: "png" | "svg" | "excalidraw") {
    if (!excalidrawAPI || !currentRepo) {
      return;
    }
    setExportNotice(null);
    try {
      const repoLabel = currentRepo.repo_name;
      const filename =
        kind === "png"
          ? await exportPng(excalidrawAPI, repoLabel, diagram.mode)
          : kind === "svg"
            ? await exportSvg(excalidrawAPI, repoLabel, diagram.mode)
            : await exportExcalidraw(excalidrawAPI, repoLabel, diagram.mode);
      setExportNotice({ ok: true, text: `Exported ${filename}` });
      window.setTimeout(() => setExportNotice(null), 3000);
    } catch (err) {
      setExportNotice({
        ok: false,
        text: err instanceof Error ? err.message : "Export failed.",
      });
    }
  }

  function handleSelectRepo(repoId: string) {
    ingest.reset();
    void loadRepoById(repoId);
  }

  function handleSubmitUrl(url: string) {
    setSwitchError(null);
    reindexOriginRepoIdRef.current = null;
    void ingest.submitUrl(url);
  }

  const leftPanel = (
    <ChatPanel
      currentRepo={currentRepo}
      messages={chat.messages}
      isStreaming={chat.isStreaming}
      onSend={(q) => {
        void chat.send(q);
      }}
      onStop={chat.stop}
      onRetry={(id) => {
        void chat.retry(id);
      }}
      onRegenerate={() => {
        void chat.regenerate();
      }}
      onClear={chat.clear}
      onOpenSource={(path, start, end) => {
        void openSource(path, start, end);
      }}
      updateInfo={updateInfo}
      checkingUpdate={checkingUpdate}
      updateError={updateError}
      isIngesting={ingest.isIngesting}
      onCheckUpdate={() => {
        void handleCheckUpdate();
      }}
      onReindex={handleReindex}
    />
  );

  const rightPanel = (
    <div className="flex h-full flex-col overflow-hidden">
      <DiagramToolbar
        hasRepo={Boolean(currentRepo)}
        hasDiagram={Boolean(diagram.mermaid)}
        canExport={Boolean(diagram.mermaid && excalidrawAPI)}
        codeDrawerOpen={codeDrawerOpen}
        onToggleCodeDrawer={() => setCodeDrawerOpen((prev) => !prev)}
        mode={diagram.mode}
        onModeChange={(nextMode) => {
          setCanvasError(null);
          setConfirmRegenerate(false);
          setCanvasEdited(false);
          diagram.setMode(nextMode);
        }}
        focus={diagram.focus}
        onFocusChange={diagram.setFocus}
        status={diagram.status}
        isLoading={diagram.isLoading}
        elapsedSeconds={diagram.elapsedSeconds}
        accuracyPercent={diagram.accuracyPercent}
        accuracyBreakdown={diagram.accuracyBreakdown}
        exportNotice={exportNotice}
        onGenerate={runRegenerate}
        onRegenerate={handleRegenerateClick}
        onCancel={diagram.cancel}
        onExportPng={() => {
          void handleExport("png");
        }}
        onExportSvg={() => {
          void handleExport("svg");
        }}
        onExportExcalidraw={() => {
          void handleExport("excalidraw");
        }}
      />

      {confirmRegenerate && (
        <div
          role="alert"
          className="mx-3 mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900"
        >
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
            <span>
              You have manual edits on the canvas. Regenerating will replace them.
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setConfirmRegenerate(false)}
              className="rounded-md border border-amber-300 bg-white px-2.5 py-1 font-medium text-amber-900 hover:bg-amber-100"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={runRegenerate}
              className="rounded-md bg-amber-700 px-2.5 py-1 font-medium text-white hover:bg-amber-800"
            >
              Confirm Regenerate
            </button>
          </div>
        </div>
      )}

      <ErrorBanner
        error={diagram.error || canvasError}
        insufficientContextMessage={diagram.insufficientContextMessage}
        canAutoFix={Boolean(diagram.mermaid.trim())}
        isLoading={diagram.isLoading}
        onAutoFix={() => {
          setCanvasError(null);
          void diagram.autoFixCurrent();
        }}
        onRetry={() => {
          setCanvasError(null);
          void diagram.generate();
        }}
      />

      {isImageFallback && diagram.mermaid && (
        <p className="mx-3 mt-2 rounded-lg border border-sky-200 bg-sky-50 px-3 py-1.5 text-xs text-sky-900">
          Note: This diagram type rendered as an image on the canvas because native element conversion is not supported for it.
        </p>
      )}

      <div className="flex-1 overflow-hidden">
        {!currentRepo ? (
          <EmptyState
            icon={Layers}
            title="Enter a GitHub URL to begin"
            description="Architecture, sequence, ER, and use-case diagrams will appear here on an editable Excalidraw canvas."
          />
        ) : diagram.mermaid ? (
          <ExcalidrawCanvas
            mermaid={diagram.mermaid}
            onApiReady={setExcalidrawAPI}
            onRenderError={handleCanvasRenderError}
            onConversionInfo={handleConversionInfo}
            onCanvasEdited={handleCanvasEdited}
          />
        ) : (
          <EmptyState
            icon={Layers}
            title={`Ready to diagram ${currentRepo.repo_name}`}
            description="Choose a diagram mode above and click Generate to render it on the editable Excalidraw canvas."
          />
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50 text-slate-900">
      <Header
        connectionStatus={connectionStatus}
        health={health}
        currentRepo={currentRepo}
      />

      <section
        aria-label="Repository selection"
        className="shrink-0 border-b border-slate-200 bg-slate-50 px-4 py-3 lg:px-6"
      >
        <div className="flex flex-col gap-2.5">
          <div className="flex flex-col gap-2 lg:flex-row lg:items-start">
            <div className="flex-1">
              <RepoInputBar
                key={ingest.lastUrl}
                initialUrl={ingest.lastUrl}
                onSubmit={handleSubmitUrl}
                disabled={ingest.isIngesting}
              />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <RepoSwitcher
                repos={repos}
                selectedRepoId={currentRepo?.repo_id || ""}
                onSelectRepo={handleSelectRepo}
                onDeleteRepo={(id) => {
                  void handleDeleteRepo(id);
                }}
                disabled={ingest.isIngesting}
              />
              {currentRepo && (
                <button
                  type="button"
                  onClick={() => setFilesOpen((prev) => !prev)}
                  aria-label="Toggle file explorer"
                  aria-expanded={filesOpen}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-slate-300"
                >
                  {filesOpen ? (
                    <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
                  )}
                  <FolderTree className="h-4 w-4" aria-hidden="true" />
                  <span className="hidden sm:inline">Files</span>
                </button>
              )}
            </div>
          </div>

          <SampleRepos
            onSelect={handleSubmitUrl}
            disabled={ingest.isIngesting}
          />

          <IngestProgress
            status={ingest.status}
            progressMessage={ingest.progressMessage}
            error={ingest.error}
            onRetry={ingest.retry}
          />

          {switchError && (
            <p role="alert" className="text-xs font-medium text-rose-600">
              {switchError}
            </p>
          )}
        </div>
      </section>

      <ErrorBoundary>
        <div className="relative flex flex-1 overflow-hidden">
          {currentRepo && filesOpen && (
            <aside
              aria-label="Repository File Explorer"
              className="w-64 shrink-0 border-r border-slate-200 bg-white overflow-hidden"
            >
              <FileExplorer
                files={currentRepo.files || []}
                activePath={sourceTarget?.path || null}
                onSelectFile={(path) => {
                  void openSource(path);
                }}
              />
            </aside>
          )}

          <WorkspaceLayout leftPanel={leftPanel} rightPanel={rightPanel} />

          {sourceTarget && (
            <div className="w-full max-w-2xl shrink-0 shadow-lg lg:w-[44%]">
              <SourceViewer
                file={sourceFile}
                loading={sourceLoading}
                error={sourceError}
                startLine={sourceTarget.startLine}
                endLine={sourceTarget.endLine}
                onClose={closeSource}
              />
            </div>
          )}
        </div>
      </ErrorBoundary>

      <MermaidCodeModal
        key={diagram.mermaid}
        open={codeDrawerOpen && Boolean(diagram.mermaid)}
        mermaid={diagram.mermaid}
        generatedMermaid={diagram.generatedMermaid}
        canvasEdited={canvasEdited}
        onApplyMermaid={(nextCode) => {
          setCanvasEdited(false);
          diagram.applyMermaid(nextCode);
        }}
        onAutoFix={diagram.fixMermaidText}
        onReset={() => {
          setCanvasEdited(false);
          diagram.resetMermaid();
        }}
        onClose={() => setCodeDrawerOpen(false)}
      />
    </div>
  );
}

export default App;
