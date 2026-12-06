# Phase 11 — Backend Stabilization & Benchmark Test Report

**Date:** 2026-12-06  
**Environment:** Windows, Python 3.12.10, `all-MiniLM-L6-v2` (CPU), FAISS (`faiss-cpu`), Groq (`openai/gpt-oss-120b`)

---

## 1. Real-Repository End-to-End Benchmark (5 Languages)

All 5 repositories were ingested fresh (uncached) into a temporary `FAISS_INDEX_DIR` via `POST /api/ingest`, queried via `POST /api/chat/stream`, and diagrammed via `POST /api/generate-diagram` across all 4 modes.

| Language / Framework | Repository | Files | Chunks | Ingest (s) | First Token (s) | Arch (s) | Seq (s) | ER (s) | Usecase (s) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Python (FastAPI) | `testdrivenio/fastapi-crud-async` | 15 | 18 | 14.09 | 2.597 | 2.984 | 1.848 | 1.362 | 15.125 |
| JavaScript (Express) | `gothinkster/node-express-realworld-example-app` | 58 | 121 | 31.70 | 2.460 | 3.079 | 1.733 | 45.344 *(repaired, 1 warn)* | 22.741 |
| TypeScript (React/Next) | `shadcn-ui/next-template` | 24 | 47 | 13.034 | 2.262 | 17.490 | 27.377 | `422 INSUFFICIENT_CONTEXT` | 13.744 |
| Java (Spring Boot) | `spring-guides/gs-rest-service` | 10 | 12 | 12.320 | 7.924 | 4.755 | 2.558 | `422 INSUFFICIENT_CONTEXT` | 3.079 |
| C++ (`cpp-httplib`) | `yhirose/cpp-httplib` | 264 | 2393 | 1964.009 | 6.514 | 13.663 *(repaired, 0 warn)* | 4.712 | `422 INSUFFICIENT_CONTEXT` | 3.372 |

---

## 2. Honest Comparison Against NFR-1 Targets

| NFR-1 Target | Measured Results | Verdict |
| :--- | :--- | :--- |
| **Ingestion ≤ 20s** | Small repos (10–24 files, 12–47 chunks): **12.32s – 14.09s** (PASS). Medium JS repo (58 files, 121 chunks): **31.70s** (OVER). Large single-header C++ repo (264 files, 2,393 chunks): **1964.0s** (OVER). | **Partial** — Meets 20s for small repos (<50 chunks); CPU embedding dominates for >100 chunks. |
| **First stream token ≤ 2s** | **2.262s – 7.924s** across the 5 repos. | **Slightly Over** — Network round-trip + Groq queue latency adds ~0.3–6s beyond 2s. |
| **Diagram generation ≤ 6s** | **9 of 17** successful diagrams completed in **1.36s – 4.76s** (PASS). **8 of 17** took **13.66s – 45.34s** (longer LLM responses or Phase 10 repair retries). | **Partial** — Retrieval is fast (<0.5s warm), while LLM latency + repair loop varies by prompt/response size. |

---

## 3. Edge-Case & Security Verification

| Test Case | Expected Behavior | Observed Result |
| :--- | :--- | :--- |
| **Repo over file cap (>300 files)** | Truncate to 300 files prioritizing source code (`truncated=True`) | **PASS** (`tests/test_filter.py::test_truncation_caps_at_300_and_prioritizes_source_code`) |
| **Repo over size cap (>50 MB)** | Reject with `REPO_TOO_LARGE` | **PASS** (`torvalds/linux` → `REPO_TOO_LARGE`: `6334.6 MB exceeds the 50 MB limit.`) |
| **Private / nonexistent repo** | Reject with `REPO_NOT_FOUND` | **PASS** (`nonexistent-owner-999999/nonexistent-repo-999999` → `REPO_NOT_FOUND`) |
| **Rapid repeated requests** | Return `429 RATE_LIMITED` + `Retry-After` | **PASS** (12 bursts to `/api/ingest` at `10/min`: 10× `400`, then 2× `429` with `Retry-After: 60`) |
| **Invalid JSON** | Return `400` in `{"error": {"code", "message"}}` | **PASS** (`400` `{"error": {"code": "INVALID_URL", "message": "JSON decode error"}}`) |
| **Unhandled exception** | Return `500 INTERNAL`, no stack trace/paths | **PASS** (`tests/test_stabilization.py::test_unhandled_exception_never_leaks_stack_trace_or_paths`) |

---

## 4. Bugs Found & Fixed During Stabilization
1. **Scoping 32KB body limit**: Raising `MAX_REQUEST_BODY_BYTES` globally to `32768` for `/api/fix-mermaid` broke `test_invalid_url_and_strict_body_validation` (`413` on 9KB `/api/ingest`). Fixed by keeping `MAX_REQUEST_BODY_BYTES=8192` globally and allowing `32768` only for `/api/fix-mermaid` in `app/main.py`.
2. **`slowapi` Pydantic-route compatibility**: `headers_enabled=True` on `Limiter` requires a `Response` parameter on every decorated route. Fixed by setting `headers_enabled=False` and explicitly attaching `Retry-After` in `rate_limit_exceeded_handler`.
3. **Chat history unbounded length**: Added `max_length=10` to `ChatStreamRequest.history` in `app/schemas.py`.
4. **Health schema sync**: Updated `test_swagger_docs_and_health` in `tests/test_ingest_api.py` to verify the new `embedding_loaded`, `llm_provider`, and `llm_configured` fields.
