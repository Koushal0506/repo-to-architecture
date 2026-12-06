import { describe, expect, it } from "vitest";
import { createSseParser, readSseStream } from "./sse";
import type { ChatEvent } from "../types/api";

describe("createSseParser", () => {
  it("handles events split across multiple network chunks", () => {
    const events: ChatEvent[] = [];
    const parser = createSseParser((e) => events.push(e));

    parser.feed('data: {"type":"token","te');
    expect(events).toHaveLength(0);

    parser.feed('xt":"Hello "}\n\n');
    expect(events).toEqual([{ type: "token", text: "Hello " }]);

    parser.feed('data: {"type":"done","cited":[]}\n\n');
    parser.flush();
    expect(events).toHaveLength(2);
    expect(events[1]).toEqual({ type: "done", cited: [] });
  });

  it("handles multiple events delivered in a single chunk", () => {
    const events: ChatEvent[] = [];
    const parser = createSseParser((e) => events.push(e));

    const chunk =
      'data: {"type":"sources","sources":[{"file_path":"app.py","start_line":1,"end_line":10,"language":"Python","snippet":"print(1)"}]}\n\n' +
      'data: {"type":"token","text":"Answer"}\n\n' +
      'data: {"type":"done","cited":[]}\n\n';

    parser.feed(chunk);
    parser.flush();

    expect(events).toHaveLength(3);
    expect(events[0].type).toBe("sources");
    expect(events[1]).toEqual({ type: "token", text: "Answer" });
    expect(events[2]).toEqual({ type: "done", cited: [] });
  });

  it("ignores malformed JSON lines without crashing and continues parsing", () => {
    const events: ChatEvent[] = [];
    const malformed: string[] = [];
    const parser = createSseParser(
      (e) => events.push(e),
      (raw) => malformed.push(raw),
    );

    parser.feed(
      'data: {not-valid-json}\n\n' +
        'data: {"type":"unknown_event"}\n\n' +
        'data: {"type":"token","text":"ok"}\n\n',
    );
    parser.flush();

    expect(malformed).toHaveLength(2);
    expect(events).toEqual([{ type: "token", text: "ok" }]);
  });

  it("parses error events and CRLF line endings", () => {
    const events: ChatEvent[] = [];
    const parser = createSseParser((e) => events.push(e));

    parser.feed(
      ': keep-alive\r\n' +
        'data: {"type":"error","code":"RATE_LIMITED","message":"Too fast"}\r\n\r\n',
    );
    parser.flush();

    expect(events).toEqual([
      { type: "error", code: "RATE_LIMITED", message: "Too fast" },
    ]);
  });

  it("reads a ReadableStream<Uint8Array> with multi-byte UTF-8 split across chunks", async () => {
    const encoder = new TextEncoder();
    const full = encoder.encode(
      'data: {"type":"token","text":"Hi — team"}\n\n',
    );
    const midpoint = Math.floor(full.length / 2);

    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(full.slice(0, midpoint));
        controller.enqueue(full.slice(midpoint));
        controller.close();
      },
    });

    const events: ChatEvent[] = [];
    await readSseStream(stream, (e) => events.push(e));

    expect(events).toEqual([{ type: "token", text: "Hi — team" }]);
  });
});
