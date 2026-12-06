import { useMemo, useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  Database,
  FileCode2,
  FileJson,
  FileText,
  Folder,
  FolderOpen,
  Search,
} from "lucide-react";
import type { RepoFileEntry } from "../types/api";

interface FileExplorerProps {
  files: RepoFileEntry[];
  activePath: string | null;
  onSelectFile: (path: string) => void;
}

interface TreeNode {
  name: string;
  path: string;
  isDir: boolean;
  file?: RepoFileEntry;
  children: TreeNode[];
}

function getFileIcon(language: string) {
  const lower = language.toLowerCase();
  if (lower === "json" || lower === "yaml" || lower === "toml") {
    return FileJson;
  }
  if (lower === "sql") {
    return Database;
  }
  if (lower === "markdown" || lower === "text") {
    return FileText;
  }
  return FileCode2;
}

function buildTree(files: RepoFileEntry[]): TreeNode[] {
  const root: TreeNode = {
    name: "",
    path: "",
    isDir: true,
    children: [],
  };

  for (const file of files) {
    const parts = file.path.split("/").filter(Boolean);
    let current = root;
    let runningPath = "";

    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      runningPath = runningPath ? `${runningPath}/${part}` : part;
      const isLast = i === parts.length - 1;

      let child = current.children.find((c) => c.name === part && c.isDir === !isLast);
      if (!child) {
        child = {
          name: part,
          path: runningPath,
          isDir: !isLast,
          file: isLast ? file : undefined,
          children: [],
        };
        current.children.push(child);
      }
      current = child;
    }
  }

  function sortNodes(nodes: TreeNode[]): TreeNode[] {
    nodes.sort((a, b) => {
      if (a.isDir !== b.isDir) {
        return a.isDir ? -1 : 1;
      }
      return a.name.localeCompare(b.name);
    });
    for (const node of nodes) {
      if (node.isDir) {
        sortNodes(node.children);
      }
    }
    return nodes;
  }

  return sortNodes(root.children);
}

export function FileExplorer({
  files,
  activePath,
  onSelectFile,
}: FileExplorerProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [languageFilter, setLanguageFilter] = useState("all");
  const [expandedDirs, setExpandedDirs] = useState<Set<string>>(() => new Set());

  const languages = useMemo(() => {
    const set = new Set<string>();
    for (const f of files) {
      if (f.language) {
        set.add(f.language);
      }
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [files]);

  const filteredFiles = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return files.filter((f) => {
      if (languageFilter !== "all" && f.language !== languageFilter) {
        return false;
      }
      if (q && !f.path.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [files, searchQuery, languageFilter]);

  const tree = useMemo(() => buildTree(filteredFiles), [filteredFiles]);
  const isFiltering = searchQuery.trim().length > 0 || languageFilter !== "all";

  function toggleDir(dirPath: string) {
    setExpandedDirs((prev) => {
      const next = new Set(prev);
      if (next.has(dirPath)) {
        next.delete(dirPath);
      } else {
        next.add(dirPath);
      }
      return next;
    });
  }

  function renderNode(node: TreeNode, depth: number) {
    if (node.isDir) {
      const isOpen = isFiltering || expandedDirs.has(node.path);
      return (
        <div key={`dir:${node.path}`}>
          <button
            type="button"
            onClick={() => toggleDir(node.path)}
            style={{ paddingLeft: `${8 + depth * 14}px` }}
            className="flex w-full items-center gap-1.5 py-1 pr-2 text-left text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            {isOpen ? (
              <ChevronDown className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
            )}
            {isOpen ? (
              <FolderOpen className="h-3.5 w-3.5 shrink-0 text-amber-600" aria-hidden="true" />
            ) : (
              <Folder className="h-3.5 w-3.5 shrink-0 text-amber-600" aria-hidden="true" />
            )}
            <span className="truncate">{node.name}</span>
          </button>
          {isOpen && node.children.map((child) => renderNode(child, depth + 1))}
        </div>
      );
    }

    const Icon = getFileIcon(node.file?.language || "");
    const isActive = activePath === node.path;

    return (
      <button
        key={`file:${node.path}`}
        type="button"
        onClick={() => onSelectFile(node.path)}
        style={{ paddingLeft: `${22 + depth * 14}px` }}
        title={node.path}
        className={`flex w-full items-center gap-1.5 py-1 pr-2 text-left text-xs transition-colors ${
          isActive
            ? "bg-slate-900 font-medium text-white"
            : "text-slate-700 hover:bg-slate-100"
        }`}
      >
        <Icon
          className={`h-3.5 w-3.5 shrink-0 ${
            isActive ? "text-slate-200" : "text-slate-400"
          }`}
          aria-hidden="true"
        />
        <span className="truncate">{node.name}</span>
      </button>
    );
  }

  return (
    <div className="flex h-full flex-col bg-white">
      <div className="border-b border-slate-200 p-2.5">
        <div className="flex items-center justify-between text-xs font-semibold text-slate-800">
          <span>Files</span>
          <span className="font-mono text-[11px] font-normal text-slate-500">
            {filteredFiles.length}/{files.length}
          </span>
        </div>

        <div className="relative mt-2">
          <Search
            className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter files..."
            aria-label="Filter repository files"
            className="w-full rounded-md border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-2 text-xs text-slate-800 placeholder:text-slate-400 focus:border-slate-900 focus:bg-white focus:outline-none"
          />
        </div>

        {languages.length > 1 && (
          <select
            aria-label="Filter files by language"
            value={languageFilter}
            onChange={(e) => setLanguageFilter(e.target.value)}
            className="mt-1.5 w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs text-slate-700 focus:border-slate-900 focus:bg-white focus:outline-none"
          >
            <option value="all">All languages ({files.length})</option>
            {languages.map((lang) => (
              <option key={lang} value={lang}>
                {lang}
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="flex-1 overflow-y-auto py-1">
        {tree.length === 0 ? (
          <p className="p-4 text-center text-xs text-slate-500">
            No matching files.
          </p>
        ) : (
          tree.map((node) => renderNode(node, 0))
        )}
      </div>
    </div>
  );
}
