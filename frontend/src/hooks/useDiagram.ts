import { useCallback, useEffect, useRef, useState } from "react";
import { validateMermaid } from "../lib/mermaidBridge";
import { ApiError, fixMermaid, generateDiagram } from "../services/api";
import type { DiagramAccuracyBreakdown, DiagramMode, DiagramSource } from "../types/api";

const MAX_AUTO_FIX_ATTEMPTS = 2;
const DIAGRAM_MODE_STORAGE_KEY = "repo_to_arch_diagram_mode";

function readStoredMode(): DiagramMode {
  try {
    const val = window.localStorage.getItem(DIAGRAM_MODE_STORAGE_KEY);
    if (
      val === "architecture" ||
      val === "sequence" ||
      val === "er" ||
      val === "usecase"
    ) {
      return val;
    }
  } catch {
    // Ignore storage errors.
  }
  return "architecture";
}

function writeStoredMode(mode: DiagramMode): void {
  try {
    window.localStorage.setItem(DIAGRAM_MODE_STORAGE_KEY, mode);
  } catch {
    // Ignore storage errors.
  }
}

export type DiagramStatus =
  | "idle"
  | "generating"
  | "validating"
  | "repairing"
  | "ready"
  | "insufficient_context"
  | "error";

interface CachedModeState {
  mermaid: string;
  generatedMermaid: string;
  sources: DiagramSource[];
  status: DiagramStatus;
  error: string | null;
  insufficientContextMessage: string | null;
  warnings: string[];
  repaired: boolean;
  accuracyPercent: number | null;
  accuracyBreakdown: DiagramAccuracyBreakdown | null;
  focus?: string;
}

export function useDiagram(repoId: string | null) {
  const [mode, setModeState] = useState<DiagramMode>(readStoredMode);
  const [focus, setFocus] = useState("");
  const [mermaid, setMermaid] = useState<string>("");
  const [generatedMermaid, setGeneratedMermaid] = useState<string>("");
  const [sources, setSources] = useState<DiagramSource[]>([]);
  const [status, setStatus] = useState<DiagramStatus>("idle");
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [insufficientContextMessage, setInsufficientContextMessage] = useState<
    string | null
  >(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [repaired, setRepaired] = useState(false);
  const [accuracyPercent, setAccuracyPercent] = useState<number | null>(null);
  const [accuracyBreakdown, setAccuracyBreakdown] =
    useState<DiagramAccuracyBreakdown | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const cacheRef = useRef<
    Record<string, Partial<Record<DiagramMode, CachedModeState>>>
  >({});

  // Abort any in-flight generation when switching repositories.
  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, [repoId]);

  const isLoading =
    status === "generating" ||
    status === "validating" ||
    status === "repairing";

  // Live elapsed timer while generating/repairing.
  useEffect(() => {
    if (!isLoading) {
      return;
    }
    const startedAt = Date.now();
    const id = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - startedAt) / 1000));
    }, 500);
    return () => window.clearInterval(id);
  }, [isLoading]);

  const saveModeCache = useCallback(
    (targetRepoId: string, targetMode: DiagramMode, entry: CachedModeState) => {
      if (!cacheRef.current[targetRepoId]) {
        cacheRef.current[targetRepoId] = {};
      }
      cacheRef.current[targetRepoId][targetMode] = entry;
    },
    [],
  );

  const loadModeFromCache = useCallback(
    (targetRepoId: string | null, targetMode: DiagramMode) => {
      const cached = targetRepoId
        ? cacheRef.current[targetRepoId]?.[targetMode]
        : undefined;
      if (cached) {
        setMermaid(cached.mermaid);
        setGeneratedMermaid(cached.generatedMermaid);
        setSources(cached.sources);
        setStatus(cached.status);
        setError(cached.error);
        setInsufficientContextMessage(cached.insufficientContextMessage);
        setWarnings(cached.warnings);
        setRepaired(cached.repaired);
        setAccuracyPercent(cached.accuracyPercent);
        setAccuracyBreakdown(cached.accuracyBreakdown);
        if (targetMode === "sequence" && cached.focus) {
          setFocus(cached.focus);
        }
      } else {
        setMermaid("");
        setGeneratedMermaid("");
        setSources([]);
        setStatus("idle");
        setError(null);
        setInsufficientContextMessage(null);
        setWarnings([]);
        setRepaired(false);
        setAccuracyPercent(null);
        setAccuracyBreakdown(null);
      }
    },
    [],
  );

  const setMode = useCallback(
    (nextMode: DiagramMode) => {
      setModeState(nextMode);
      writeStoredMode(nextMode);
      loadModeFromCache(repoId, nextMode);
    },
    [repoId, loadModeFromCache],
  );

  const clearAllForRepo = useCallback(
    (targetRepoId: string) => {
      abortRef.current?.abort();
      delete cacheRef.current[targetRepoId];
      if (targetRepoId === repoId) {
        loadModeFromCache(targetRepoId, mode);
      }
    },
    [repoId, mode, loadModeFromCache],
  );

  const switchRepo = useCallback(
    (nextRepoId: string | null) => {
      abortRef.current?.abort();
      setElapsedSeconds(0);
      loadModeFromCache(nextRepoId, mode);
    },
    [mode, loadModeFromCache],
  );

  const validateAndAutoRepair = useCallback(
    async (
      initialCode: string,
      targetMode: DiagramMode,
      signal: AbortSignal,
    ): Promise<{ code: string; parseError: string | null; repaired: boolean }> => {
      let currentCode = initialCode;
      let didRepair = false;

      setStatus("validating");
      let check = await validateMermaid(currentCode);
      if (check.valid) {
        return { code: currentCode, parseError: null, repaired: false };
      }

      for (let attempt = 1; attempt <= MAX_AUTO_FIX_ATTEMPTS; attempt++) {
        if (signal.aborted) {
          throw new DOMException("Aborted", "AbortError");
        }
        setStatus("repairing");
        const fixed = await fixMermaid(
          currentCode,
          targetMode,
          check.error,
          signal,
        );
        currentCode = fixed.mermaid;
        didRepair = didRepair || fixed.repaired;

        setStatus("validating");
        check = await validateMermaid(currentCode);
        if (check.valid) {
          return { code: currentCode, parseError: null, repaired: didRepair };
        }
      }

      return {
        code: currentCode,
        parseError: check.error,
        repaired: didRepair,
      };
    },
    [],
  );

  const generate = useCallback(
    async (overrideMode?: DiagramMode, overrideFocus?: string) => {
      if (!repoId) {
        return;
      }
      const activeMode = overrideMode ?? mode;
      const activeFocus = (overrideFocus ?? focus).trim();
      if (activeMode === "sequence" && !activeFocus) {
        setStatus("error");
        setError("Enter a feature or endpoint focus for sequence diagrams.");
        return;
      }

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setElapsedSeconds(0);
      setError(null);
      setInsufficientContextMessage(null);
      setWarnings([]);
      setRepaired(false);
      setAccuracyPercent(null);
      setAccuracyBreakdown(null);
      setStatus("generating");

      try {
        const res = await generateDiagram(
          repoId,
          activeMode,
          activeMode === "sequence" ? activeFocus : undefined,
          controller.signal,
        );

        const validated = await validateAndAutoRepair(
          res.mermaid,
          activeMode,
          controller.signal,
        );

        const nextStatus: DiagramStatus = validated.parseError
          ? "error"
          : "ready";
        const nextRepaired = res.repaired || validated.repaired;
        const nextAccuracy =
          typeof res.accuracy_percent === "number" ? res.accuracy_percent : null;
        const nextBreakdown = res.accuracy_breakdown ?? null;

        setMermaid(validated.code);
        setGeneratedMermaid(validated.code);
        setSources(res.sources);
        setWarnings(res.warnings);
        setRepaired(nextRepaired);
        setAccuracyPercent(nextAccuracy);
        setAccuracyBreakdown(nextBreakdown);
        setStatus(nextStatus);
        setError(validated.parseError);

        saveModeCache(repoId, activeMode, {
          mermaid: validated.code,
          generatedMermaid: validated.code,
          sources: res.sources,
          status: nextStatus,
          error: validated.parseError,
          insufficientContextMessage: null,
          warnings: res.warnings,
          repaired: nextRepaired,
          accuracyPercent: nextAccuracy,
          accuracyBreakdown: nextBreakdown,
          focus: activeMode === "sequence" ? activeFocus : undefined,
        });
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        if (err instanceof ApiError && err.code === "INSUFFICIENT_CONTEXT") {
          setMermaid("");
          setGeneratedMermaid("");
          setSources([]);
          setStatus("insufficient_context");
          setInsufficientContextMessage(err.message);
          saveModeCache(repoId, activeMode, {
            mermaid: "",
            generatedMermaid: "",
            sources: [],
            status: "insufficient_context",
            error: null,
            insufficientContextMessage: err.message,
            warnings: [],
            repaired: false,
            accuracyPercent: null,
            accuracyBreakdown: null,
            focus: activeMode === "sequence" ? activeFocus : undefined,
          });
          return;
        }
        const msg =
          err instanceof ApiError
            ? err.message
            : "Failed to generate diagram. Please try again.";
        setStatus("error");
        setError(msg);
      }
    },
    [repoId, mode, focus, validateAndAutoRepair, saveModeCache],
  );

  const cancel = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStatus(mermaid ? "ready" : "idle");
  }, [mermaid]);

  const autoFixCurrent = useCallback(async () => {
    if (!repoId || !mermaid.trim()) {
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setElapsedSeconds(0);
    setStatus("repairing");
    try {
      const fixed = await fixMermaid(
        mermaid,
        mode,
        error ?? undefined,
        controller.signal,
      );
      setMermaid(fixed.mermaid);
      setGeneratedMermaid(fixed.mermaid);
      setRepaired(true);

      setStatus("validating");
      const check = await validateMermaid(fixed.mermaid);
      const nextStatus: DiagramStatus = check.valid ? "ready" : "error";
      const nextErr = check.valid ? null : check.error;
      setError(nextErr);
      setStatus(nextStatus);

      saveModeCache(repoId, mode, {
        mermaid: fixed.mermaid,
        generatedMermaid: fixed.mermaid,
        sources,
        status: nextStatus,
        error: nextErr,
        insufficientContextMessage: null,
        warnings,
        repaired: true,
        accuracyPercent,
        accuracyBreakdown,
        focus: mode === "sequence" ? focus : undefined,
      });
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setStatus("error");
      setError(
        err instanceof ApiError
          ? err.message
          : "Auto-fix failed. Try regenerating the diagram.",
      );
    }
  }, [repoId, mermaid, mode, error, sources, warnings, accuracyPercent, accuracyBreakdown, focus, saveModeCache]);

  const applyMermaid = useCallback(
    (nextCode: string) => {
      if (!repoId) return;
      setMermaid(nextCode);
      setError(null);
      setStatus("ready");
      saveModeCache(repoId, mode, {
        mermaid: nextCode,
        generatedMermaid,
        sources,
        status: "ready",
        error: null,
        insufficientContextMessage: null,
        warnings,
        repaired,
        accuracyPercent,
        accuracyBreakdown,
        focus: mode === "sequence" ? focus : undefined,
      });
    },
    [repoId, mode, generatedMermaid, sources, warnings, repaired, accuracyPercent, accuracyBreakdown, focus, saveModeCache],
  );

  const resetMermaid = useCallback(() => {
    if (!repoId || !generatedMermaid) {
      return;
    }
    setMermaid(generatedMermaid);
    setError(null);
    setStatus("ready");
    saveModeCache(repoId, mode, {
      mermaid: generatedMermaid,
      generatedMermaid,
      sources,
      status: "ready",
      error: null,
      insufficientContextMessage: null,
      warnings,
      repaired,
      accuracyPercent,
      accuracyBreakdown,
      focus: mode === "sequence" ? focus : undefined,
    });
  }, [repoId, mode, generatedMermaid, sources, warnings, repaired, accuracyPercent, accuracyBreakdown, focus, saveModeCache]);

  const fixMermaidText = useCallback(
    async (brokenCode: string, parseError?: string): Promise<string> => {
      const res = await fixMermaid(brokenCode, mode, parseError);
      return res.mermaid;
    },
    [mode],
  );

  return {
    mode,
    setMode,
    focus,
    setFocus,
    mermaid,
    generatedMermaid,
    setMermaid,
    applyMermaid,
    resetMermaid,
    fixMermaidText,
    switchRepo,
    clearAllForRepo,
    sources,
    status,
    isLoading,
    elapsedSeconds,
    error,
    insufficientContextMessage,
    warnings,
    repaired,
    accuracyPercent,
    accuracyBreakdown,
    generate,
    cancel,
    autoFixCurrent,
  };
}
