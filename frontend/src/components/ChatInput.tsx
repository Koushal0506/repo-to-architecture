import { useState, type KeyboardEvent } from "react";
import { Send, Square } from "lucide-react";

const MAX_QUESTION_CHARS = 1000;

interface ChatInputProps {
  disabled: boolean;
  isStreaming: boolean;
  onSend: (question: string) => void;
  onStop: () => void;
}

export function ChatInput({
  disabled,
  isStreaming,
  onSend,
  onStop,
}: ChatInputProps) {
  const [value, setValue] = useState("");

  function submit() {
    const trimmed = value.trim();
    if (!trimmed || disabled || isStreaming) {
      return;
    }
    onSend(trimmed);
    setValue("");
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div className="border-t border-slate-200 bg-white p-3">
      <div className="flex items-end gap-2">
        <textarea
          rows={2}
          maxLength={MAX_QUESTION_CHARS}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          placeholder={
            disabled
              ? "Index or select a GitHub repository above to start chatting..."
              : "Ask a question about this repository... (Enter to send, Shift+Enter for newline)"
          }
          aria-label="Ask a question about the repository"
          className="flex-1 resize-none rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
        />

        {isStreaming ? (
          <button
            type="button"
            onClick={onStop}
            aria-label="Stop streaming"
            className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 text-sm font-medium text-white hover:bg-rose-700 focus:outline-none focus:ring-2 focus:ring-rose-300"
          >
            <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
            Stop
          </button>
        ) : (
          <button
            type="button"
            disabled={disabled || !value.trim()}
            onClick={submit}
            aria-label="Send question"
            className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 text-sm font-medium text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-400 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            Send
          </button>
        )}
      </div>

      <div className="mt-1 flex items-center justify-between text-[11px] text-slate-400">
        <span>
          {disabled
            ? "No repository loaded"
            : "Answers are grounded in indexed repository code."}
        </span>
        <span className="font-mono">
          {value.length}/{MAX_QUESTION_CHARS}
        </span>
      </div>
    </div>
  );
}
