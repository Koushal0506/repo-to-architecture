"""Pure deterministic sanitizer, auto-fixer, and structural checker for Mermaid code."""

import re

from app.schemas import DiagramMode

MODE_HEADERS: dict[DiagramMode, str] = {
    "architecture": "flowchart TD",
    "sequence": "sequenceDiagram",
    "er": "erDiagram",
    "usecase": "flowchart LR",
}

MAX_NODES = 30

_ALL_HEADERS_RE = re.compile(
    r"^\s*(flowchart\s+(?:TD|LR|TB|RL|BT)|graph\s+(?:TD|LR|TB|RL|BT)|sequenceDiagram|erDiagram|classDiagram|stateDiagram(?:-v2)?)\b",
    re.IGNORECASE,
)
_INIT_BLOCK_RE = re.compile(r"%%\{[\s\S]*?\}%%", re.IGNORECASE)
_SCRIPT_BLOCK_RE = re.compile(r"<script\b[^>]*>[\s\S]*?</script>", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"</?[a-zA-Z][^>]*>")
_CLICK_LINE_RE = re.compile(r"^\s*click\b", re.IGNORECASE)
_JS_STYLE_LINE_RE = re.compile(
    r"^\s*(?:style|classDef)\b.*javascript:", re.IGNORECASE
)
_TRAILING_PROSE_RE = re.compile(
    r"^(?:note:|explanation:|here is|this diagram|above diagram|key components:|summary:|##+\s)",
    re.IGNORECASE,
)

# Matches unquoted flowchart square-bracket labels like NodeId[Some Label (Info)]
_UNQUOTED_BRACKET_LABEL_RE = re.compile(r'(\b[A-Za-z0-9_]+)\[([^"\[\]\n]+)\]')
# Matches reserved node ID "end" outside of quoted strings in flowcharts
_RESERVED_END_ID_RE = re.compile(r"(?<![A-Za-z0-9_\"'])\bend\b(?=\s*(?:\[|\(|\{|-->|---|-\.->|==>|$))")
_RESERVED_END_TARGET_RE = re.compile(r"((?:-->|---|-\.->|==>)\s*(?:\|[^|\n]*\|\s*)?)\bend\b(?![A-Za-z0-9_])")


def _strip_markdown_fences(text: str) -> str:
    """Extract content from ```mermaid or ``` blocks if present, else strip fence lines."""
    fenced_match = re.search(
        r"```(?:mermaid)?\s*\n([\s\S]*?)\n?```",
        text,
        re.IGNORECASE,
    )
    if fenced_match:
        return fenced_match.group(1)

    lines = [
        line for line in text.splitlines()
        if not line.strip().startswith("```")
    ]
    return "\n".join(lines)


def sanitize_mermaid(text: str, mode: DiagramMode) -> str:
    """Clean untrusted LLM Mermaid output: normalize chars, strip fences/prose/HTML/unsafe lines."""
    if not text:
        return ""

    # 1. Normalize line endings, smart quotes, and non-breaking spaces.
    cleaned = (
        text.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u00a0", " ")
    )

    # 2. Strip markdown fences.
    cleaned = _strip_markdown_fences(cleaned)

    # 3. Remove %%{init:...}%% directives and <script> blocks, then strip HTML tags.
    cleaned = _INIT_BLOCK_RE.sub("", cleaned)
    cleaned = _SCRIPT_BLOCK_RE.sub("", cleaned)
    cleaned = _HTML_TAG_RE.sub("", cleaned)

    # 4. Remove leading prose before the diagram header.
    expected_header = MODE_HEADERS[mode]
    lines = cleaned.splitlines()
    start_idx = 0
    found_expected = False
    for idx, line in enumerate(lines):
        if line.strip().lower().startswith(expected_header.lower()):
            start_idx = idx
            found_expected = True
            break
    if not found_expected:
        for idx, line in enumerate(lines):
            if _ALL_HEADERS_RE.match(line):
                start_idx = idx
                break
    lines = lines[start_idx:]

    # 5. Filter forbidden lines (click, javascript: in style/classDef) and trailing prose.
    safe_lines: list[str] = []
    saw_blank_after_body = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if _CLICK_LINE_RE.match(stripped):
            continue
        if _JS_STYLE_LINE_RE.match(stripped):
            continue
        if idx > 0 and not stripped:
            saw_blank_after_body = True
            safe_lines.append("")
            continue
        if saw_blank_after_body and _TRAILING_PROSE_RE.match(stripped):
            break
        saw_blank_after_body = False
        safe_lines.append(line.rstrip())

    # Trim leading/trailing blank lines.
    while safe_lines and not safe_lines[0].strip():
        safe_lines.pop(0)
    while safe_lines and not safe_lines[-1].strip():
        safe_lines.pop()

    return "\n".join(safe_lines)


def auto_fix_common_mistakes(text: str, mode: DiagramMode) -> str:
    """Safely fix common Mermaid syntax mistakes (unquoted labels, reserved 'end' ID)."""
    if not text or mode not in ("architecture", "usecase"):
        return text

    fixed_lines: list[str] = []
    for idx, line in enumerate(text.splitlines()):
        if idx == 0:
            fixed_lines.append(line)
            continue

        # Wrap unquoted [label] containing parentheses or colons in double quotes.
        def _quote_label(match: re.Match[str]) -> str:
            node_id = match.group(1)
            label = match.group(2).strip()
            if "(" in label or ")" in label or ":" in label:
                safe_label = label.replace('"', "'")
                return f'{node_id}["{safe_label}"]'
            return match.group(0)

        new_line = _UNQUOTED_BRACKET_LABEL_RE.sub(_quote_label, line)

        # Rename reserved keyword 'end' when used as a flowchart node ID (outside quotes).
        parts = new_line.split('"')
        for p_idx in range(0, len(parts), 2):
            part = _RESERVED_END_ID_RE.sub("EndNode", parts[p_idx])
            part = _RESERVED_END_TARGET_RE.sub(r"\1EndNode", part)
            parts[p_idx] = part
        new_line = '"'.join(parts)

        fixed_lines.append(new_line)

    return "\n".join(fixed_lines)


def _strip_quoted_segments(line: str) -> str:
    """Replace double-quoted strings with empty quotes so brackets inside labels are ignored."""
    return re.sub(r'"[^"]*"', '""', line)


def check_structure(text: str, mode: DiagramMode) -> list[str]:
    """Return a list of structural problems in Mermaid code (never raises)."""
    problems: list[str] = []
    stripped_text = text.strip()
    if not stripped_text:
        return ["Diagram output is empty."]

    lines = stripped_text.splitlines()
    expected_header = MODE_HEADERS[mode]
    first_line = lines[0].strip()
    if first_line != expected_header:
        problems.append(
            f"First line must be '{expected_header}', got '{first_line}'."
        )

    # Check per-line quote balance, [], () balance, and overall {} balance (for multi-line erDiagram blocks).
    total_open_curly = 0
    total_close_curly = 0
    for line_no, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line or line.startswith("%%"):
            continue
        if line.count('"') % 2 != 0:
            problems.append(f"Line {line_no}: unbalanced double quotes.")
            continue

        unquoted = _strip_quoted_segments(line)
        for open_ch, close_ch, label in (
            ("[", "]", "square brackets"),
            ("(", ")", "parentheses"),
        ):
            if unquoted.count(open_ch) != unquoted.count(close_ch):
                problems.append(f"Line {line_no}: unbalanced {label}.")

        total_open_curly += unquoted.count("{")
        total_close_curly += unquoted.count("}")

    if total_open_curly != total_close_curly:
        problems.append("Unbalanced curly braces across diagram.")

    # Mode-specific structural checks.
    if mode in ("architecture", "usecase"):
        node_ids: set[str] = set()
        for line in lines[1:]:
            for match in re.finditer(r"\b([A-Za-z0-9_]+)\s*(?:\[|\(|\{|-->|---|-\.->|==>)", line):
                node_ids.add(match.group(1))
        if len(node_ids) > MAX_NODES:
            problems.append(
                f"Diagram has {len(node_ids)} nodes, exceeding the {MAX_NODES}-node cap."
            )
    elif mode == "er":
        has_entity = any(re.match(r"^\s*[A-Za-z0-9_]+\s*\{", line) for line in lines[1:])
        if not has_entity:
            problems.append("erDiagram must contain at least one entity block.")
    elif mode == "sequence":
        participants = sum(
            1 for line in lines[1:]
            if re.match(r"^\s*(?:participant|actor)\b", line)
        )
        messages = sum(
            1 for line in lines[1:]
            if re.search(r"->>|-->>|->|-->", line)
        )
        if participants + messages < 2:
            problems.append(
                "sequenceDiagram must contain at least two participants or messages."
            )

    return problems
