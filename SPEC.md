# Repo-to-Architecture — Product & Technical Specification

## 1. Purpose
**Repo-to-Architecture** helps students and developers understand unfamiliar public GitHub repositories quickly. A user pastes a public GitHub URL; the backend clones, filters, chunks, and embeds the source code into a local FAISS index, enabling:
1. **Citation-backed AI Q&A** (streaming SSE) grounded in retrieved code chunks with clickable `[file_path:start_line-end_line]` citations that open the exact lines in an in-app source viewer.
2. **Four Architecture Diagram Modes** (`architecture`, `sequence`, `er`, `usecase`) generated as Mermaid, sanitized and validated, and rendered on an editable Excalidraw canvas with PNG, SVG, and `.excalidraw` export.

---

## 2. Tech Stack
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Lucide Icons, `react-markdown`, `mermaid`, `@excalidraw/excalidraw`, `@excalidraw/mermaid-to-excalidraw`, Vitest.
- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, GitPython, `sentence-transformers/all-MiniLM-L6-v2` (CPU), FAISS (`faiss-cpu`), LangChain LCEL, Groq (`openai/gpt-oss-120b`) or Google Gemini (`gemini-2.5-flash`), `slowapi`, `pytest`.

---

## 3. Core API Contracts
- `GET /api/health` — Backend readiness, embedding preload status, active LLM provider (never keys).
- `POST /api/ingest` — Validate GitHub URL (`https://github.com/<owner>/<repo>`), queue background shallow clone, filter, chunk, embed, and store source files.
- `GET /api/ingest/{job_id}` — Poll real ingestion stages (`queued`, `cloning`, `filtering`, `chunking`, `embedding`, `done`, `error`).
- `GET /api/repos` / `GET /api/repos/{repo_id}` — List and fetch indexed repository metadata.
- `GET /api/repos/{repo_id}/files` / `GET /api/repos/{repo_id}/file?path=...` — Browse indexed files and fetch stored source content (strict allow-list).
- `GET /api/repos/{repo_id}/check-update` / `POST /api/repos/{repo_id}/reindex` / `DELETE /api/repos/{repo_id}` — Update detection, atomic re-indexing, and index deletion.
- `POST /api/chat` / `POST /api/chat/stream` — Grounded RAG Q&A (sync and SSE `sources` → `token` → `done` / `error`).
- `POST /api/generate-diagram` / `POST /api/fix-mermaid` — Mode-specific Mermaid generation, deterministic sanitization, and up-to-2-attempt LLM repair loop.

---

## 4. Non-Functional & Security Requirements
- **NFR-1 Performance Targets:** Ingestion ≤ 20s (<150 files), first stream token ≤ 2s, diagram generation ≤ 6s.
- **NFR-4 Responsive Layout:** Split-screen workspace optimized for `1280px+` with draggable divider; stacked Chat/Canvas tabs below `1024px`.
- **Security:** Untrusted repos are never executed/imported; strict `github.com` HTTPS URL validation; allow-list source file access; raw HTML disabled in Markdown; Mermaid `securityLevel: "strict"` + server sanitizer; IP rate limiting; security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
