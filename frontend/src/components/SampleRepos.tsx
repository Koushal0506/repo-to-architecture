import { Sparkles } from "lucide-react";
import { SAMPLE_REPOS } from "../constants/sampleRepos";

interface SampleReposProps {
  onSelect: (url: string) => void;
  disabled: boolean;
}

export function SampleRepos({ onSelect, disabled }: SampleReposProps) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-500">
        <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
        Samples:
      </span>
      {SAMPLE_REPOS.map((sample) => (
        <button
          key={sample.url}
          type="button"
          disabled={disabled}
          onClick={() => onSelect(sample.url)}
          title={`${sample.language}: ${sample.description}`}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-slate-300 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-slate-300 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <span>{sample.label}</span>
          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">
            {sample.language}
          </span>
        </button>
      ))}
    </div>
  );
}
