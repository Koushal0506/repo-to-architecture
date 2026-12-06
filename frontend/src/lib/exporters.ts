/**
 * Export helpers for PNG (2x white background), SVG, and .excalidraw JSON.
 */

import type { ExcalidrawImperativeAPI } from "@excalidraw/excalidraw/types";
import type { DiagramMode } from "../types/api";

/**
 * Sanitize a file name segment to letters, digits, dashes, and underscores only.
 */
export function sanitizeFileName(raw: string): string {
  const cleaned = raw
    .replace(/[^A-Za-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return cleaned || "diagram";
}

export function buildExportFileName(
  repoName: string,
  mode: DiagramMode,
  ext: "png" | "svg" | "excalidraw",
): string {
  const safeRepo = sanitizeFileName(repoName);
  const safeMode = sanitizeFileName(mode);
  return `${safeRepo}-${safeMode}.${ext}`;
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function getCurrentScene(api: ExcalidrawImperativeAPI) {
  const elements = api.getSceneElements();
  if (!elements || elements.length === 0) {
    throw new Error("No diagram elements on the canvas to export.");
  }
  return {
    elements,
    appState: api.getAppState(),
    files: api.getFiles(),
  };
}

export async function exportPng(
  api: ExcalidrawImperativeAPI,
  repoName: string,
  mode: DiagramMode,
): Promise<string> {
  const { elements, appState, files } = getCurrentScene(api);
  const { exportToBlob } = await import("@excalidraw/excalidraw");

  const blob = await exportToBlob({
    elements,
    appState: {
      ...appState,
      exportBackground: true,
      viewBackgroundColor: "#ffffff",
    },
    files,
    mimeType: "image/png",
    exportPadding: 16,
    getDimensions: (width: number, height: number) => ({
      width: Math.max(1, Math.round(width * 2)),
      height: Math.max(1, Math.round(height * 2)),
      scale: 2,
    }),
  });

  const filename = buildExportFileName(repoName, mode, "png");
  downloadBlob(blob, filename);
  return filename;
}

export async function exportSvg(
  api: ExcalidrawImperativeAPI,
  repoName: string,
  mode: DiagramMode,
): Promise<string> {
  const { elements, appState, files } = getCurrentScene(api);
  const { exportToSvg } = await import("@excalidraw/excalidraw");

  const svgElement = await exportToSvg({
    elements,
    appState: {
      ...appState,
      exportBackground: true,
      viewBackgroundColor: "#ffffff",
    },
    files,
    exportPadding: 16,
  });

  const serialized = new XMLSerializer().serializeToString(svgElement);
  const blob = new Blob([serialized], {
    type: "image/svg+xml;charset=utf-8",
  });
  const filename = buildExportFileName(repoName, mode, "svg");
  downloadBlob(blob, filename);
  return filename;
}

export async function exportExcalidraw(
  api: ExcalidrawImperativeAPI,
  repoName: string,
  mode: DiagramMode,
): Promise<string> {
  const { elements, appState, files } = getCurrentScene(api);
  const { serializeAsJSON } = await import("@excalidraw/excalidraw");

  const json = serializeAsJSON(elements, appState, files, "local");
  const blob = new Blob([json], { type: "application/json;charset=utf-8" });
  const filename = buildExportFileName(repoName, mode, "excalidraw");
  downloadBlob(blob, filename);
  return filename;
}
