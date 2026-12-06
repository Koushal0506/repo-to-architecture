import { FileCode2 } from "lucide-react";

interface CitationBadgeProps {
  filePath: string;
  startLine: number;
  endLine: number;
  onOpenSource: (filePath: string, startLine?: number, endLine?: number) => void;
}

function getBaseName(filePath: string): string {
  const parts = filePath.split("/");
  return parts[parts.length - 1] || filePath;
}

export function CitationBadge({
  filePath,
  startLine,
  endLine,
  onOpenSource,
}: CitationBadgeProps) {
  const label =
    endLine && endLine !== startLine
      ? `${getBaseName(filePath)}:${startLine}-${endLine}`
      : `${getBaseName(filePath)}:${startLine}`;

  return (
    <button
      type="button"
      onClick={() => onOpenSource(filePath, startLine, endLine)}
      title={`${filePath}:${startLine}-${endLine}`}
      className="inline-flex items-center gap-1 rounded-md border border-sky-200 bg-sky-50 px-1.5 py-0.5 font-mono text-[11px] font-medium text-sky-800 hover:border-sky-300 hover:bg-sky-100 focus:outline-none focus:ring-2 focus:ring-sky-300 align-baseline"
    >
      <FileCode2 className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </button>
  );
}
