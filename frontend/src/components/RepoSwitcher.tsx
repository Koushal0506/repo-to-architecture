import { useState } from "react";
import { FolderGit2, Trash2 } from "lucide-react";
import type { RepoListItem } from "../types/api";

interface RepoSwitcherProps {
  repos: RepoListItem[];
  selectedRepoId: string;
  onSelectRepo: (repoId: string) => void;
  onDeleteRepo?: (repoId: string) => void;
  disabled: boolean;
}

export function RepoSwitcher({
  repos,
  selectedRepoId,
  onSelectRepo,
  onDeleteRepo,
  disabled,
}: RepoSwitcherProps) {
  const [confirmDelete, setConfirmDelete] = useState(false);

  if (repos.length === 0) {
    return null;
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <FolderGit2 className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
      <select
        aria-label="Switch indexed repository"
        value={selectedRepoId}
        disabled={disabled}
        onChange={(e) => {
          setConfirmDelete(false);
          const nextId = e.target.value;
          if (nextId) {
            onSelectRepo(nextId);
          }
        }}
        className="max-w-[220px] rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-800 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10 disabled:cursor-not-allowed disabled:bg-slate-100"
      >
        <option value="" disabled>
          Indexed repositories ({repos.length})
        </option>
        {repos.map((repo) => (
          <option key={repo.repo_id} value={repo.repo_id}>
            {repo.repo_name}
          </option>
        ))}
      </select>

      {onDeleteRepo && selectedRepoId && !confirmDelete && (
        <button
          type="button"
          disabled={disabled}
          onClick={() => setConfirmDelete(true)}
          aria-label="Delete indexed repository"
          title="Delete this indexed repository"
          className="rounded-lg border border-slate-300 bg-white p-2 text-slate-500 hover:border-rose-300 hover:bg-rose-50 hover:text-rose-700 focus:outline-none focus:ring-2 focus:ring-rose-300 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Trash2 className="h-4 w-4" aria-hidden="true" />
        </button>
      )}

      {onDeleteRepo && selectedRepoId && confirmDelete && (
        <div className="flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs">
          <span className="font-medium text-rose-900">Delete index?</span>
          <button
            type="button"
            onClick={() => {
              setConfirmDelete(false);
              onDeleteRepo(selectedRepoId);
            }}
            className="rounded bg-rose-700 px-2 py-0.5 font-medium text-white hover:bg-rose-800"
          >
            Confirm
          </button>
          <button
            type="button"
            onClick={() => setConfirmDelete(false)}
            className="rounded border border-rose-300 bg-white px-2 py-0.5 font-medium text-rose-800 hover:bg-rose-100"
          >
            Cancel
          </button>
        </div>
      )}
    </div>
  );
}
