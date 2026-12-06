import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import type { ExcalidrawElement } from "@excalidraw/excalidraw/element/types";
import type { ExcalidrawImperativeAPI } from "@excalidraw/excalidraw/types";
import "@excalidraw/excalidraw/index.css";
import { mermaidToScene } from "../lib/mermaidBridge";

const LazyExcalidraw = lazy(async () => {
  const mod = await import("@excalidraw/excalidraw");
  return { default: mod.Excalidraw };
});

interface ExcalidrawCanvasProps {
  mermaid: string;
  onApiReady?: (api: ExcalidrawImperativeAPI | null) => void;
  onRenderError?: (message: string) => void;
  onConversionInfo?: (info: { isImageFallback: boolean }) => void;
  onCanvasEdited?: () => void;
}

function getElementsSignature(elements: readonly ExcalidrawElement[]): string {
  let versionSum = 0;
  for (const el of elements) {
    versionSum += el.version;
  }
  return `${elements.length}:${versionSum}`;
}

export function ExcalidrawCanvas({
  mermaid,
  onApiReady,
  onRenderError,
  onConversionInfo,
  onCanvasEdited,
}: ExcalidrawCanvasProps) {
  const [excalidrawAPI, setExcalidrawAPI] =
    useState<ExcalidrawImperativeAPI | null>(null);
  const baselineSigRef = useRef<string | null>(null);
  const editedReportedRef = useRef(false);

  useEffect(() => {
    onApiReady?.(excalidrawAPI);
    return () => {
      onApiReady?.(null);
    };
  }, [excalidrawAPI, onApiReady]);

  useEffect(() => {
    if (!excalidrawAPI || !mermaid.trim()) {
      return;
    }

    let cancelled = false;

    async function renderScene() {
      if (!excalidrawAPI) return;
      try {
        const { elements, files, isImageFallback } = await mermaidToScene(
          mermaid,
        );
        if (cancelled) return;

        onConversionInfo?.({ isImageFallback });

        if (files && Object.keys(files).length > 0) {
          excalidrawAPI.addFiles(Object.values(files));
        }

        baselineSigRef.current = getElementsSignature(elements);
        editedReportedRef.current = false;

        excalidrawAPI.updateScene({ elements });
        excalidrawAPI.scrollToContent(elements, { fitToContent: true });
      } catch (err) {
        if (cancelled) return;
        const msg =
          err instanceof Error
            ? err.message
            : "Failed to convert Mermaid diagram to Excalidraw.";
        onRenderError?.(msg);
      }
    }

    void renderScene();
    return () => {
      cancelled = true;
    };
  }, [excalidrawAPI, mermaid, onRenderError, onConversionInfo]);

  function handleChange(elements: readonly ExcalidrawElement[]) {
    if (!baselineSigRef.current || editedReportedRef.current) {
      return;
    }
    const sig = getElementsSignature(elements);
    if (sig !== baselineSigRef.current) {
      editedReportedRef.current = true;
      onCanvasEdited?.();
    }
  }

  return (
    <div className="relative h-full w-full min-h-[420px]">
      <Suspense
        fallback={
          <div className="flex h-full w-full items-center justify-center gap-2 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Loading Excalidraw canvas...
          </div>
        }
      >
        <LazyExcalidraw
          excalidrawAPI={(api) => setExcalidrawAPI(api)}
          onChange={handleChange}
        />
      </Suspense>
    </div>
  );
}
