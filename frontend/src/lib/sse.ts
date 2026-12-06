/**
 * Chunk-safe Server-Sent Events (SSE) parser for fetch ReadableStream responses.
 */

import type { ChatEvent } from "../types/api";

export interface SseParser {
  /** Feed a decoded text chunk (may contain partial or multiple SSE lines). */
  feed: (chunk: string) => void;
  /** Flush any remaining buffered line when the stream closes. */
  flush: () => void;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isChatEvent(value: unknown): value is ChatEvent {
  if (!isRecord(value) || typeof value.type !== "string") {
    return false;
  }
  switch (value.type) {
    case "sources":
      return Array.isArray(value.sources);
    case "token":
      return typeof value.text === "string";
    case "done":
      return Array.isArray(value.cited);
    case "error":
      return typeof value.code === "string" && typeof value.message === "string";
    default:
      return false;
  }
}

/**
 * Create a stateful line-buffered SSE parser for `data: <json>\n\n` frames.
 * Handles events split across network chunks, multiple events per chunk,
 * CRLF line endings, and malformed JSON lines without throwing.
 */
export function createSseParser(
  onEvent: (event: ChatEvent) => void,
  onMalformed?: (rawLine: string) => void,
): SseParser {
  let buffer = "";

  function processLine(rawLine: string) {
    const line = rawLine.trim();
    if (!line || line.startsWith(":")) {
      return;
    }
    if (!line.startsWith("data:")) {
      return;
    }

    const payload = line.slice(5).trim();
    if (!payload) {
      return;
    }

    try {
      const parsed: unknown = JSON.parse(payload);
      if (isChatEvent(parsed)) {
        onEvent(parsed);
      } else {
        onMalformed?.(line);
      }
    } catch {
      onMalformed?.(line);
    }
  }

  return {
    feed(chunk: string) {
      if (!chunk) {
        return;
      }
      buffer += chunk.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
      const lines = buffer.split("\n");
      // Keep the last incomplete segment in the buffer until the next chunk/flush.
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        processLine(line);
      }
    },
    flush() {
      if (buffer.trim()) {
        processLine(buffer);
      }
      buffer = "";
    },
  };
}

/**
 * Read a fetch ReadableStream<Uint8Array> and emit parsed ChatEvent objects.
 */
export async function readSseStream(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: ChatEvent) => void,
  onMalformed?: (rawLine: string) => void,
): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8");
  const parser = createSseParser(onEvent, onMalformed);

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        break;
      }
      if (value) {
        parser.feed(decoder.decode(value, { stream: true }));
      }
    }
    const tail = decoder.decode();
    if (tail) {
      parser.feed(tail);
    }
    parser.flush();
  } finally {
    reader.releaseLock();
  }
}
