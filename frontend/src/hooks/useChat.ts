import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, chatStream } from "../services/api";
import type {
  ChatEvent,
  ChatSource,
  HistoryMessage,
  VerifiedCitation,
} from "../types/api";

const MAX_HISTORY_MESSAGES = 6;

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: ChatSource[];
  cited?: VerifiedCitation[];
  isStreaming?: boolean;
  error?: { code: string; message: string };
  questionForRetry?: string;
}

function makeId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

function buildHistory(messages: ChatMessageItem[]): HistoryMessage[] {
  return messages
    .filter((m) => !m.error && m.content.trim().length > 0)
    .slice(-MAX_HISTORY_MESSAGES)
    .map((m) => ({
      role: m.role,
      content: m.content.slice(0, 4000),
    }));
}

export function useChat(repoId: string | null) {
  const [messagesByRepo, setMessagesByRepo] = useState<
    Record<string, ChatMessageItem[]>
  >({});
  const [isStreaming, setIsStreaming] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const messagesByRepoRef = useRef(messagesByRepo);

  useEffect(() => {
    messagesByRepoRef.current = messagesByRepo;
  }, [messagesByRepo]);

  // Abort any in-flight stream on unmount or repo change.
  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      abortRef.current = null;
      setIsStreaming(false);
    };
  }, [repoId]);

  const messages = repoId ? messagesByRepo[repoId] ?? [] : [];

  const updateRepoMessages = useCallback(
    (
      targetRepoId: string,
      updater: (prev: ChatMessageItem[]) => ChatMessageItem[],
    ) => {
      setMessagesByRepo((prev) => ({
        ...prev,
        [targetRepoId]: updater(prev[targetRepoId] ?? []),
      }));
    },
    [],
  );

  const streamResponse = useCallback(
    async (
      targetRepoId: string,
      question: string,
      history: HistoryMessage[],
      assistantId: string,
    ) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setIsStreaming(true);

      const handleEvent = (event: ChatEvent) => {
        if (controller.signal.aborted) {
          return;
        }
        updateRepoMessages(targetRepoId, (prev) =>
          prev.map((msg) => {
            if (msg.id !== assistantId) {
              return msg;
            }
            if (event.type === "sources") {
              return { ...msg, sources: event.sources };
            }
            if (event.type === "token") {
              return { ...msg, content: msg.content + event.text };
            }
            if (event.type === "done") {
              return { ...msg, cited: event.cited, isStreaming: false };
            }
            if (event.type === "error") {
              return {
                ...msg,
                isStreaming: false,
                error: { code: event.code, message: event.message },
                questionForRetry: question,
              };
            }
            return msg;
          }),
        );
      };

      try {
        await chatStream(
          targetRepoId,
          question,
          history,
          handleEvent,
          controller.signal,
        );
        updateRepoMessages(targetRepoId, (prev) =>
          prev.map((msg) =>
            msg.id === assistantId ? { ...msg, isStreaming: false } : msg,
          ),
        );
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          updateRepoMessages(targetRepoId, (prev) =>
            prev.map((msg) =>
              msg.id === assistantId ? { ...msg, isStreaming: false } : msg,
            ),
          );
          return;
        }
        const errorPayload =
          err instanceof ApiError
            ? { code: err.code, message: err.message }
            : {
                code: "NETWORK_ERROR",
                message: "Connection dropped while streaming response.",
              };
        updateRepoMessages(targetRepoId, (prev) =>
          prev.map((msg) =>
            msg.id === assistantId
              ? {
                  ...msg,
                  isStreaming: false,
                  error: errorPayload,
                  questionForRetry: question,
                }
              : msg,
          ),
        );
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
          setIsStreaming(false);
        }
      }
    },
    [updateRepoMessages],
  );

  const send = useCallback(
    async (rawQuestion: string) => {
      const cleanQuestion = rawQuestion.trim();
      if (!repoId || !cleanQuestion || isStreaming) {
        return;
      }

      const currentMessages = messagesByRepoRef.current[repoId] ?? [];
      const history = buildHistory(currentMessages);

      const userMsg: ChatMessageItem = {
        id: makeId(),
        role: "user",
        content: cleanQuestion,
      };
      const assistantId = makeId();
      const assistantMsg: ChatMessageItem = {
        id: assistantId,
        role: "assistant",
        content: "",
        isStreaming: true,
      };

      updateRepoMessages(repoId, (prev) => [...prev, userMsg, assistantMsg]);
      await streamResponse(repoId, cleanQuestion, history, assistantId);
    },
    [repoId, isStreaming, streamResponse, updateRepoMessages],
  );

  const stop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const retry = useCallback(
    async (assistantMsgId: string) => {
      if (!repoId || isStreaming) {
        return;
      }
      const currentMessages = messagesByRepoRef.current[repoId] ?? [];
      const idx = currentMessages.findIndex((m) => m.id === assistantMsgId);
      if (idx < 0) {
        return;
      }
      const target = currentMessages[idx];
      const question = target.questionForRetry;
      if (!question) {
        return;
      }

      // History is everything strictly before the user turn that triggered this assistant message.
      const priorMessages = currentMessages.slice(0, Math.max(0, idx - 1));
      const history = buildHistory(priorMessages);

      updateRepoMessages(repoId, (prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? {
                ...m,
                content: "",
                sources: undefined,
                cited: undefined,
                error: undefined,
                isStreaming: true,
              }
            : m,
        ),
      );
      await streamResponse(repoId, question, history, assistantMsgId);
    },
    [repoId, isStreaming, streamResponse, updateRepoMessages],
  );

  const regenerate = useCallback(async () => {
    if (!repoId || isStreaming) {
      return;
    }
    const currentMessages = messagesByRepoRef.current[repoId] ?? [];
    if (currentMessages.length < 2) {
      return;
    }

    // Find the last assistant message and its preceding user message.
    const lastIdx = currentMessages.length - 1;
    const lastMsg = currentMessages[lastIdx];
    const userMsg = currentMessages[lastIdx - 1];
    if (lastMsg.role !== "assistant" || userMsg.role !== "user") {
      return;
    }

    const priorMessages = currentMessages.slice(0, lastIdx - 1);
    const history = buildHistory(priorMessages);

    updateRepoMessages(repoId, (prev) =>
      prev.map((m) =>
        m.id === lastMsg.id
          ? {
              ...m,
              content: "",
              sources: undefined,
              cited: undefined,
              error: undefined,
              isStreaming: true,
            }
          : m,
      ),
    );
    await streamResponse(repoId, userMsg.content, history, lastMsg.id);
  }, [repoId, isStreaming, streamResponse, updateRepoMessages]);

  const clear = useCallback(() => {
    if (!repoId) {
      return;
    }
    abortRef.current?.abort();
    setMessagesByRepo((prev) => ({ ...prev, [repoId]: [] }));
  }, [repoId]);

  const addSystemNote = useCallback((targetRepoId: string, note: string) => {
    setMessagesByRepo((prev) => {
      const existing = prev[targetRepoId] ?? [];
      if (existing.length === 0) {
        return prev;
      }
      return {
        ...prev,
        [targetRepoId]: [
          ...existing,
          {
            id: makeId(),
            role: "assistant",
            content: note,
          },
        ],
      };
    });
  }, []);

  return {
    messages,
    isStreaming,
    send,
    stop,
    retry,
    regenerate,
    clear,
    addSystemNote,
  };
}
