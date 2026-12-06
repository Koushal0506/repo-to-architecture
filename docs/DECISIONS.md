# Architecture & Product Decisions

Record important technical, security, and product decisions here so future sessions understand *why* things are built a certain way.

## Template
### YYYY-MM-DD — Decision Title
- **Decision:** What was decided.
- **Reason:** Why this choice was made (security, cost, simplicity, compliance).
- **Alternatives Considered:** Other options evaluated and why they were not chosen.

---

### 2026-12-06 — Installed Safety & Quality System
- **Decision:** Added Always-On AI rules (`.agents/rules/`, `GEMINI.md`), slash-command workflows (`.agents/workflows/`), and operational docs (`docs/`).
- **Reason:** Enforce secret protection, data safety, server-side security, and small-step workflows automatically in every AI-assisted session.
- **Alternatives Considered:** Relying on ad-hoc prompts per session (rejected as error-prone).
