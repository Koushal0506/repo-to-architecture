/**
 * Mermaid strict parser + @excalidraw/mermaid-to-excalidraw bridge.
 */

import type { ExcalidrawElement } from "@excalidraw/excalidraw/element/types";
import type { BinaryFiles } from "@excalidraw/excalidraw/types";
import { parseMermaidToExcalidraw } from "@excalidraw/mermaid-to-excalidraw";
import mermaid from "mermaid";

let mermaidInitialized = false;

function ensureMermaidInitialized(): void {
  if (!mermaidInitialized) {
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
    });
    mermaidInitialized = true;
  }
}

export type MermaidValidationResult =
  | { valid: true }
  | { valid: false; error: string };

/**
 * Validate Mermaid syntax in the browser using mermaid.parse with securityLevel='strict'.
 */
export async function validateMermaid(
  text: string,
): Promise<MermaidValidationResult> {
  const trimmed = text.trim();
  if (!trimmed) {
    return { valid: false, error: "Mermaid diagram is empty." };
  }

  ensureMermaidInitialized();
  try {
    await mermaid.parse(trimmed);
    return { valid: true };
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Invalid Mermaid syntax.";
    return { valid: false, error: message };
  }
}

export interface MermaidSceneResult {
  elements: ExcalidrawElement[];
  files?: BinaryFiles;
  isImageFallback: boolean;
}

/**
 * Convert validated Mermaid text into Excalidraw elements (and optional BinaryFiles).
 */
export async function mermaidToScene(
  text: string,
): Promise<MermaidSceneResult> {
  const [{ elements: skeletonElements, files }, { convertToExcalidrawElements }] =
    await Promise.all([
      parseMermaidToExcalidraw(text.trim()),
      import("@excalidraw/excalidraw"),
    ]);
  const elements = convertToExcalidrawElements(skeletonElements);
  const isImageFallback =
    elements.some((el) => el.type === "image") ||
    Boolean(files && Object.keys(files).length > 0);

  return {
    elements,
    files,
    isImageFallback,
  };
}
