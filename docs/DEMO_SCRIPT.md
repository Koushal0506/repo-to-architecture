# 3-Minute Demo Script — Repo-to-Architecture

**Goal:** Demonstrate ingestion, file navigation, streaming citation-backed Q&A, diagram generation, live Mermaid editing, canvas editing, and export in under 3 minutes.

---

## Setup Before Recording (15 seconds)
1. Start the backend (`uvicorn app.main:app --port 8000`) and confirm `GET /api/health` shows **Backend ready** in the top-right badge.
2. Open the frontend (`http://localhost:5173`) at `1280×800` or `1440×900`.

---

## Minute 1: Ingest a Sample Repository & Browse Files (0:00 – 1:00)
1. **Action:** Click the **`fastapi-crud-async`** sample preset button (or paste `https://github.com/testdrivenio/fastapi-crud-async` and click **Analyze**).
2. **Talk Track:** *"Repo-to-Architecture performs a shallow clone, filters out build noise, chunks code while preserving exact line numbers, and embeds chunks locally with all-MiniLM-L6-v2 and FAISS."*
3. **Show:** Watch the real stage tracker (`Cloning` → `Filtering` → `Chunking` → `Embedding` → `Ready`) and point out the `RepoStatsCard` (15 files, 18 chunks, commit SHA, language counts).
4. **Action:** Expand `src/app/` in the left **Files** sidebar and click `db.py` to open the `SourceViewer`.

---

## Minute 2: Streaming AI Chat with Clickable Citations (1:00 – 2:00)
1. **Action:** Click the starter question or type: **`Where are the database models defined?`** and press `Enter`.
2. **Talk Track:** *"Answers stream token-by-token over SSE and are strictly grounded in retrieved chunks."*
3. **Show:** Click the verified citation badge (e.g. `db.py:1-35`) below the answer — the `SourceViewer` jumps to and highlights the exact lines.
4. **Action:** Ask an out-of-scope question: **`What is the capital of France?`**
5. **Show:** It immediately returns **`Not found in the indexed repository`** with no fabricated citations.

---

## Minute 3: Diagrams, Live Mermaid Editing & Export (2:00 – 3:00)
1. **Action:** In the right Canvas toolbar, select **System Architecture** and click **Generate**.
2. **Show:** Excalidraw renders native editable elements fit-to-content. Drag a box or double-click a label to edit it directly on the canvas.
3. **Action:** Switch mode to **API Request Sequence**, type focus **`create note`**, and click **Generate**.
4. **Action:** Click **Mermaid Code** to open the slide-over drawer, edit a label, and show the live canvas update (and the overwrite warning if manual canvas edits exist).
5. **Action:** Click **PNG**, **SVG**, and **.excalidraw** to download all three formats.
6. **Optional Wrap-Up:** Click **Check for updates** in `RepoStatsCard` to show remote SHA comparison without re-cloning.
