# Repo-to-Architecture

A full-stack application that turns a public GitHub repository into a citation-backed AI chat and editable Mermaid/Excalidraw architecture diagrams.

> **Current Status:** Phase 1 — Project Initialization (FastAPI + React 19 skeleton and verified health check).

## Tech Stack
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, Lucide Icons
- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic Settings

## Project Structure
```text
repo-to-architecture/
├── backend/    # FastAPI API server
├── frontend/   # React + TypeScript + Vite UI
├── README.md
└── SPEC.md
```

## Setup & Run Commands

### 1. Backend (FastAPI)

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

- Health endpoint: `http://localhost:8000/api/health`
- Interactive API docs: `http://localhost:8000/docs`
- Run backend tests:
  ```bash
  pytest
  ```

### 2. Frontend (React + Vite)

**Windows (PowerShell) / macOS / Linux:**
```bash
cd frontend
npm install
npm run dev
```
*(Note: On Windows PowerShell if `npm` scripts are restricted, run `npm.cmd install` and `npm.cmd run dev`.)*

- App URL: `http://localhost:5173`
- Production build check:
  ```bash
  npm run build
  ```
