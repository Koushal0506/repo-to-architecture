import { useState, type FormEvent } from "react";
import { GitBranch, Loader2, Search } from "lucide-react";

interface RepoInputBarProps {
  onSubmit: (url: string) => void;
  disabled: boolean;
  initialUrl?: string;
}

export function RepoInputBar({
  onSubmit,
  disabled,
  initialUrl = "",
}: RepoInputBarProps) {
  const [url, setUrl] = useState(initialUrl);
  const [clientError, setClientError] = useState<string | null>(null);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = url.trim();

    if (!trimmed) {
      setClientError("Enter a public GitHub repository URL.");
      return;
    }
    if (!trimmed.startsWith("https://github.com/")) {
      setClientError("URL must start with https://github.com/");
      return;
    }

    setClientError(null);
    onSubmit(trimmed);
  }

  return (
    <form onSubmit={handleSubmit} className="w-full">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <GitBranch
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="url"
            value={url}
            onChange={(e) => {
              setUrl(e.target.value);
              if (clientError) {
                setClientError(null);
              }
            }}
            disabled={disabled}
            placeholder="https://github.com/owner/repository"
            aria-label="GitHub repository URL"
            className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
          />
        </div>

        <button
          type="submit"
          disabled={disabled}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-400 disabled:cursor-not-allowed disabled:bg-slate-400"
        >
          {disabled ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Analyzing...
            </>
          ) : (
            <>
              <Search className="h-4 w-4" aria-hidden="true" />
              Analyze
            </>
          )}
        </button>
      </div>

      {clientError && (
        <p role="alert" className="mt-1.5 text-xs font-medium text-rose-600">
          {clientError}
        </p>
      )}
    </form>
  );
}
