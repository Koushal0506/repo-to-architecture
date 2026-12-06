# Repo-to-Architecture — Specification (Placeholder)

## Overview
A user pastes a public GitHub repository URL. The backend clones, filters, chunks, and embeds the source code, enabling:
1. Citation-backed AI Q&A grounded in retrieved code chunks.
2. Four Mermaid architecture diagram modes rendered on an editable Excalidraw canvas with PNG/SVG/`.excalidraw` export.

## Phases
- **Phase 1 (Current):** Monorepo skeleton, FastAPI `/api/health`, React status badge, Git initialization.
- **Upcoming Phases:** Repo ingestion & chunking, FAISS embeddings, RAG Q&A, Mermaid + Excalidraw integration. *(To be detailed in each phase.)*
