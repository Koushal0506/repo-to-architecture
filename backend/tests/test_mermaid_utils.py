"""Tests for Phase 10: Mermaid sanitizer, structural checker, repair loop, and /api/fix-mermaid."""

from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
import pytest

from app.main import app
from app.services import diagram_chain
from app.services.mermaid_utils import (
    auto_fix_common_mistakes,
    check_structure,
    sanitize_mermaid,
)


# ---------------------------------------------------------------------------
# 1. Sanitizer tests (fences, chatter, smart quotes, HTML, forbidden lines)
# ---------------------------------------------------------------------------

def test_sanitize_strips_mermaid_fence() -> None:
    raw = "```mermaid\nflowchart TD\n    A[\"App\"] --> B[\"DB\"]\n```"
    assert sanitize_mermaid(raw, "architecture") == 'flowchart TD\n    A["App"] --> B["DB"]'


def test_sanitize_strips_plain_fence() -> None:
    raw = "```\nflowchart LR\n    U[\"User\"] --> R[\"Route\"]\n```"
    assert sanitize_mermaid(raw, "usecase") == 'flowchart LR\n    U["User"] --> R["Route"]'


def test_sanitize_removes_leading_chatter_and_trailing_explanation() -> None:
    raw = (
        "Sure! Here is the architecture diagram:\n\n"
        "flowchart TD\n"
        "    A[\"API\"] --> B[\"Service\"]\n\n"
        "Explanation: This shows how API calls Service."
    )
    assert sanitize_mermaid(raw, "architecture") == 'flowchart TD\n    A["API"] --> B["Service"]'


def test_sanitize_normalizes_smart_quotes_nbsp_and_crlf() -> None:
    raw = "flowchart TD\r\n\u00a0\u00a0A[\u201cHello\u201d] --> B[\u2018World\u2019]\r\n"
    cleaned = sanitize_mermaid(raw, "architecture")
    assert "\r" not in cleaned
    assert "\u00a0" not in cleaned
    assert 'A["Hello"]' in cleaned
    assert "B['World']" in cleaned


def test_sanitize_removes_click_directives() -> None:
    raw = (
        "flowchart TD\n"
        "    A[\"App\"] --> B[\"DB\"]\n"
        "    click A \"https://evil.example.com\" \"Go\"\n"
    )
    cleaned = sanitize_mermaid(raw, "architecture")
    assert "click" not in cleaned
    assert 'A["App"] --> B["DB"]' in cleaned


def test_sanitize_removes_init_blocks() -> None:
    raw = (
        "%%{init: {'theme': 'dark'}}%%\n"
        "flowchart TD\n"
        "    A[\"App\"] --> B[\"DB\"]\n"
    )
    cleaned = sanitize_mermaid(raw, "architecture")
    assert "%%{init" not in cleaned
    assert cleaned.startswith("flowchart TD")


def test_sanitize_removes_script_tags_and_html() -> None:
    raw = (
        "flowchart TD\n"
        "    A[\"App<br/>Server\"] --> B[\"DB\"]\n"
        "    <script>alert(1)</script>\n"
    )
    cleaned = sanitize_mermaid(raw, "architecture")
    assert "<script" not in cleaned
    assert "alert(1)" not in cleaned
    assert "<br/>" not in cleaned


def test_sanitize_removes_javascript_in_style_and_classdef() -> None:
    raw = (
        "flowchart TD\n"
        "    A[\"App\"] --> B[\"DB\"]\n"
        "    style A fill:#f9f,url(javascript:alert(1))\n"
        "    classDef bad fill:#000,javascript:evil()\n"
    )
    cleaned = sanitize_mermaid(raw, "architecture")
    assert "javascript:" not in cleaned


def test_sanitize_handles_empty_input() -> None:
    assert sanitize_mermaid("", "architecture") == ""
    assert sanitize_mermaid("   \n\t  ", "er") == ""


# ---------------------------------------------------------------------------
# 2. Auto-fix common mistakes tests
# ---------------------------------------------------------------------------

def test_autofix_quotes_unquoted_labels_with_parens_or_colons() -> None:
    raw = "flowchart TD\n    A[FastAPI App (main.py)] --> B[Auth: JWT]"
    fixed = auto_fix_common_mistakes(raw, "architecture")
    assert 'A["FastAPI App (main.py)"]' in fixed
    assert 'B["Auth: JWT"]' in fixed


def test_autofix_renames_reserved_end_node_id() -> None:
    raw = "flowchart TD\n    Start[\"Start\"] --> end\n    end[\"Done\"]"
    fixed = auto_fix_common_mistakes(raw, "architecture")
    assert "--> EndNode" in fixed
    assert 'EndNode["Done"]' in fixed


# ---------------------------------------------------------------------------
# 3. Structural checker tests
# ---------------------------------------------------------------------------

def test_check_structure_empty_fails() -> None:
    problems = check_structure("", "architecture")
    assert len(problems) == 1
    assert "empty" in problems[0].lower()


def test_check_structure_wrong_header_fails() -> None:
    problems = check_structure("sequenceDiagram\n    A->>B: hi", "architecture")
    assert any("flowchart TD" in p for p in problems)


def test_check_structure_unbalanced_quotes_fails() -> None:
    code = 'flowchart TD\n    A["Unclosed] --> B["OK"]'
    problems = check_structure(code, "architecture")
    assert any("unbalanced double quotes" in p.lower() for p in problems)


def test_check_structure_unbalanced_brackets_fails() -> None:
    code = 'flowchart TD\n    A["OK"] --> B["Also OK"'
    problems = check_structure(code, "architecture")
    assert any("square brackets" in p.lower() for p in problems)


def test_check_structure_ignores_parens_inside_quoted_labels() -> None:
    code = 'flowchart TD\n    A["FastAPI (main.py)"] --> B["DB (Postgres)"]'
    assert check_structure(code, "architecture") == []


def test_check_structure_node_cap_exceeded() -> None:
    lines = ["flowchart TD"] + [f'    N{i}["N{i}"] --> N{i + 1}["N{i + 1}"]' for i in range(32)]
    problems = check_structure("\n".join(lines), "architecture")
    assert any("exceeding" in p.lower() for p in problems)


def test_check_structure_er_requires_entity_block() -> None:
    problems = check_structure("erDiagram\n    %% nothing here", "er")
    assert any("entity" in p.lower() for p in problems)


def test_check_structure_sequence_requires_two_participants_or_messages() -> None:
    problems = check_structure("sequenceDiagram\n    participant Client", "sequence")
    assert any("two participants" in p.lower() for p in problems)


def test_check_structure_valid_er_and_sequence_pass() -> None:
    er_code = "erDiagram\n    USERS {\n        int id PK\n        string email\n    }"
    seq_code = "sequenceDiagram\n    Client->>API: GET /users\n    API-->>Client: 200 OK"
    assert check_structure(er_code, "er") == []
    assert check_structure(seq_code, "sequence") == []


# ---------------------------------------------------------------------------
# 4. Repair loop & /api/fix-mermaid tests
# ---------------------------------------------------------------------------

def test_generate_diagram_repair_loop_capped_at_two_and_never_crashes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When initial output is broken, repair runs at most 2 times and never crashes."""
    class _FakeStore:
        def similarity_search_with_score(self, _q: str, k: int = 6):
            return [(Document(page_content="app = FastAPI()", metadata={"file_path": "main.py", "start_line": 1, "end_line": 1}), 0.4)]

    calls = {"count": 0}

    def _fake_llm(_msgs):
        calls["count"] += 1
        # 1st call: initial generation (broken quotes)
        # 2nd call: repair attempt 1 (still broken)
        # 3rd call: repair attempt 2 (still broken)
        return AIMessage(content='flowchart TD\n    A["Broken --> B["C"]')

    monkeypatch.setattr(diagram_chain, "load_index", lambda _id: _FakeStore())
    monkeypatch.setattr(diagram_chain, "get_llm", lambda: RunnableLambda(_fake_llm))

    result = diagram_chain.generate_diagram("0123456789ab", "architecture")
    assert calls["count"] == 3  # 1 initial + 2 repair attempts max
    assert len(result["warnings"]) > 0
    assert result["mermaid"].startswith("flowchart TD")


def test_generate_diagram_repair_loop_succeeds_on_first_repair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FakeStore:
        def similarity_search_with_score(self, _q: str, k: int = 6):
            return [(Document(page_content="app = FastAPI()", metadata={"file_path": "main.py", "start_line": 1, "end_line": 1}), 0.4)]

    responses = iter([
        'flowchart TD\n    A["Broken --> B["C"]',
        '```mermaid\nflowchart TD\n    A["Fixed"] --> B["C"]\n```',
    ])

    monkeypatch.setattr(diagram_chain, "load_index", lambda _id: _FakeStore())
    monkeypatch.setattr(
        diagram_chain,
        "get_llm",
        lambda: RunnableLambda(lambda _msgs: AIMessage(content=next(responses))),
    )

    result = diagram_chain.generate_diagram("0123456789ab", "architecture")
    assert result["repaired"] is True
    assert result["warnings"] == []
    assert result["mermaid"] == 'flowchart TD\n    A["Fixed"] --> B["C"]'


def test_fix_mermaid_endpoint_repairs_broken_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/fix-mermaid repairs deliberately broken Mermaid and returns {mermaid, repaired}."""
    monkeypatch.setattr(
        diagram_chain,
        "get_llm",
        lambda: RunnableLambda(
            lambda _msgs: AIMessage(content='flowchart TD\n    A["Fixed Node"] --> B["Target"]')
        ),
    )

    client = TestClient(app)
    resp = client.post(
        "/api/fix-mermaid",
        json={
            "mermaid": 'flowchart TD\n    A["Unclosed --> B["Target"]',
            "mode": "architecture",
            "error": "Lexical error on line 2. Unterminated string.",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["repaired"] is True
    assert body["mermaid"] == 'flowchart TD\n    A["Fixed Node"] --> B["Target"]'


def test_fix_mermaid_endpoint_rejects_oversized_mermaid() -> None:
    client = TestClient(app)
    resp = client.post(
        "/api/fix-mermaid",
        json={
            "mermaid": "A" * 20001,
            "mode": "architecture",
        },
    )
    assert resp.status_code == 400
