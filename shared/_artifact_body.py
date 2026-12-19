"""Body-level structural lints for ADRs, decision tables, and prose shorthand."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

import _artifact_types as _at
from _artifact_types import Finding
from _preflight_io import (
    HTML_APPROVED_TERMS_RE,
    INLINE_CODE_RE,
    PLACEHOLDER_LABEL_RE,
    TRANSIENT_DELIVERY_ID_RE,
    collect_declared_terms,
    consume_html_comment,
    extract_terms_from_comments,
    is_approved_at,
    norm_term,
    strip_html_comments,
)

_ADR_RULE_TAG_RE = re.compile(r"`?(ADR-\d{3,}-D\d+)`?")
_AMENDMENT_ID_REF_RE = re.compile(
    r"\b(?:DESIGN|REQUIREMENTS|ARCHITECTURE|API-CONTRACT)-\d{3,}-AMENDMENT-\d{3,}\b"
)
_NUMBERED_ITEM_RE = re.compile(r"^ {0,3}\d+\.\s+\S")
_LIST_ITEM_RE = re.compile(r"^ {0,3}[-*]\s+\S")
_H3_RE = re.compile(r"^ {0,3}###\s+\S")
_COUPLED_APPROVED_RE = re.compile(
    r"<!--\s*preflight:coupled-rules\b[^>]*\bapproved_by\s*=\s*\S[^>]*-->"
)
_HISTORICAL_RECOVERY_RE = re.compile(
    r"\b(?:historical recovery|undocumented rationale|alternatives (?:are|were) unknown)\b",
    re.IGNORECASE,
)
_DECISION_TABLE_HEADING_RE = re.compile(r"\bdecision\s+table\b", re.IGNORECASE)
_DT_HEADER_RE = re.compile(r"<!--\s*decision-table:\s*(.*?)\s*-->", re.DOTALL)
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\([^)]*\)")
_MD_LINK_KEEP_LABEL_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_LEADING_SEC_NUM_RE = re.compile(r"^\d+(?:\.\d+)*\.?\s+")
_H2_H3_RE = re.compile(r"^ {0,3}(#{2,3})\s+(.*?)\s*(?:#+\s*)?$")
_SKIP_PLACEHOLDER_SECTIONS = frozenset(
    {"references", "alternatives", "as-built", "observed"}
)
_SKIP_TRANSIENT_ID_SECTIONS = frozenset(
    {
        "references",
        "related authorities",
        "related documents",
        "alternatives",
        "as-built",
        "observed",
        "revision history",
        "changelog",
    }
)
_TRANSIENT_EXEC_HEADING_RE = re.compile(
    r"\b(?:"
    r"(?:current|legacy|old)(?:-|\s+)to(?:-|\s+)(?:target|new)"
    r"|(?:implementation|execution)\s+plan"
    r"|delivery\s+(?:plan|units)"
    r"|work\s+breakdown"
    r"|rollout\s+schedule"
    r"|(?:one[- ]off|live)\s+migration"
    r"|migration\s+(?:plan|steps|checklist|map|procedure)"
    r"|cutover\s+(?:plan|procedure|checklist|steps|gate)"
    r"|pr\s+(?:landing\s+order|checklists?|units|breakdown|sequence)"
    r"|ordered\s+(?:units|prs?)"
    r"|clean[- ]room\s+(?:gate|rebuild\s+proof)"
    r")\b",
    re.IGNORECASE,
)
_GLOSSARY_SECTION_WORDS = frozenset(
    {
        "glossary",
        "terminology",
        "definitions",
        "dictionary",
        "domain terms",
        "vocabulary",
    }
)
_PROSE_SHORTHAND_RE = re.compile(
    r"\b(?:(?P<inf>to)\s+)?(?:apply|enforce|follow|satisfy|comply\s+with)\s+"
    r"(?:`(?P<bt>(?:ADR|DESIGN|REQUIREMENTS|ARCH|API)-\d{3,}(?:-D\d+)?)`|"
    r"(?P<bare>(?:ADR|DESIGN|REQUIREMENTS|ARCH|API)-\d{3,}(?:-D\d+)?)\b)",
    re.IGNORECASE,
)
_TABLE_SEP_CELL_RE = re.compile(r"^:?-{3,}:?$")
_WILDCARDS = frozenset({"*", "ANY"})
_BOOL_CANON: dict[str, str] = {
    "TRUE": "TRUE",
    "YES": "TRUE",
    "FALSE": "FALSE",
    "NO": "FALSE",
}
_BOOL_VALUES = frozenset({"TRUE", "FALSE"})
_VALID_HIT_POLICIES = frozenset({"unique", "first", "collect"})


@dataclass(frozen=True)
class _ColumnSpec:
    name: str
    kind: str
    values: frozenset[str]


@dataclass(frozen=True)
class _DecisionTableSpec:
    hit_policy: str
    inputs: tuple[_ColumnSpec, ...]
    outputs: tuple[_ColumnSpec, ...]


def _split_h2_sections(
    body_lines: Sequence[tuple[int, str]],
) -> dict[str, list[tuple[int, str]]]:
    sections: dict[str, list[tuple[int, str]]] = {}
    current: str | None = None
    for line_no, line in body_lines:
        if not line.lstrip().startswith("###") and (m := _at.ADR_H2_RE.match(line)):
            title = re.sub(r"(?:^|\s+)#+$", "", (m.group(1) or "").strip()).strip()
            current = title
            sections.setdefault(current, [])
            continue
        if current is not None:
            sections[current].append((line_no, line))
    return sections


def _external_id_findings(
    lines: Sequence[tuple[int, str]], path: str, doc_id: str | None
) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[tuple[int, str]] = set()
    for line_no, line in lines:
        for rx in (_at.DOC_ID_REF_RE, _AMENDMENT_ID_REF_RE, _at.REQ_ID_RE):
            for match in rx.finditer(line):
                ref = match.group(0)
                if (doc_id is not None and ref == doc_id) or (line_no, ref) in seen:
                    continue
                seen.add((line_no, ref))
                findings.append(
                    Finding(
                        path,
                        line_no,
                        f"## Decision references external artifact ID {ref!r}; "
                        "state what is decided directly and move amendments, "
                        "narrowings, refinements, or supersessions into ## Consequences",
                    )
                )
    return findings


def _check_adr_decision_section(
    lines: Sequence[tuple[int, str]], path: str, doc_id: str | None
) -> list[Finding]:
    findings = _external_id_findings(lines, path, doc_id)
    if any(_COUPLED_APPROVED_RE.search(ln) for _, ln in lines):
        return findings
    own_tags: list[tuple[int, str]] = []
    seen_tags: set[str] = set()
    numbered_lines: list[int] = []
    h3_lines: list[int] = []
    for line_no, line in lines:
        for tag_m in _ADR_RULE_TAG_RE.finditer(line):
            tag = tag_m.group(1)
            if doc_id is not None and not tag.startswith(f"{doc_id}-"):
                continue
            if tag not in seen_tags:
                seen_tags.add(tag)
                own_tags.append((line_no, tag))
        if _NUMBERED_ITEM_RE.match(line):
            numbered_lines.append(line_no)
        elif _H3_RE.match(line):
            h3_lines.append(line_no)
    count = max(len(own_tags), len(numbered_lines), len(h3_lines))
    if count > 1:
        first_ln = (
            own_tags[1][0]
            if len(own_tags) > 1
            else (numbered_lines[1] if len(numbered_lines) > 1 else h3_lines[1])
        )
        findings.append(
            Finding(
                path,
                first_ln,
                f"## Decision defines {count} separate rules; split independently "
                "decidable choices into separate ADRs per decisions.md so each "
                "has its own ## Alternatives and lifecycle",
            )
        )
    return findings


def _count_table_data_rows(lines: Sequence[tuple[int, str]]) -> int:
    rows = 0
    in_table = False
    seen_sep = False
    for _, raw in lines:
        s = raw.strip()
        if not s.startswith("|"):
            in_table, seen_sep = False, False
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not in_table:
            in_table, seen_sep = True, False
        elif not seen_sep and cells and all(_TABLE_SEP_CELL_RE.match(c) for c in cells):
            seen_sep = True
        elif seen_sep:
            rows += 1
    return rows


def _check_adr_alternatives_section(
    lines: Sequence[tuple[int, str]], path: str
) -> list[Finding]:
    if any(_HISTORICAL_RECOVERY_RE.search(ln) for _, ln in lines):
        return []
    table_rows = _count_table_data_rows(lines)
    h3_count = sum(1 for _, ln in lines if _H3_RE.match(ln))
    list_count = (
        0
        if h3_count > 0
        else sum(
            1
            for _, ln in lines
            if _LIST_ITEM_RE.match(ln) or _NUMBERED_ITEM_RE.match(ln)
        )
    )
    if max(table_rows, h3_count, list_count) < 2:
        first_ln = lines[0][0] if lines else None
        return [
            Finding(
                path,
                first_ln,
                "## Alternatives must compare at least 2 credible options "
                "(including a do-nothing or keep-status-quo baseline)",
            )
        ]
    return []


def check_adr_body(
    body_lines: Sequence[tuple[int, str]],
    path: str,
    *,
    doc_id: str | None,
    status: str | None,
    strict_historical: bool = False,
) -> list[Finding]:
    """Check ADR ## Decision purity, atomicity, and ## Alternatives minimum."""
    if not strict_historical and status != "proposed":
        return []
    sections = _split_h2_sections(body_lines)
    findings: list[Finding] = []
    if "Decision" in sections:
        findings.extend(_check_adr_decision_section(sections["Decision"], path, doc_id))
    if "Alternatives" in sections:
        findings.extend(_check_adr_alternatives_section(sections["Alternatives"], path))
    return findings


def _split_top_commas(raw: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in raw:
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if tail := "".join(buf).strip():
        parts.append(tail)
    return parts


def _parse_col_spec(token: str) -> _ColumnSpec | None:
    if ":" not in token:
        return _ColumnSpec(token.strip(), "any", frozenset()) if token.strip() else None
    name, kind_raw = (p.strip() for p in token.split(":", 1))
    if not name:
        return None
    if kind_raw == "bool":
        return _ColumnSpec(name, "bool", _BOOL_VALUES)
    if kind_raw in {"expr", "any"}:
        return _ColumnSpec(name, kind_raw, frozenset())
    if kind_raw.startswith("enum(") and kind_raw.endswith(")"):
        vals = frozenset(v.strip() for v in kind_raw[5:-1].split(",") if v.strip())
        return _ColumnSpec(name, "enum", vals) if vals else None
    return None


def _parse_dt_header(raw_body: str) -> _DecisionTableSpec | None:
    kv: dict[str, str] = {}
    for seg in raw_body.split(";"):
        if "=" not in seg:
            continue
        k, v = (p.strip() for p in seg.split("=", 1))
        kv[k] = v
    hp = kv.get("hit_policy", "").lower()
    if hp not in _VALID_HIT_POLICIES or "inputs" not in kv or "outputs" not in kv:
        return None
    inputs = [_parse_col_spec(t) for t in _split_top_commas(kv["inputs"])]
    outputs = [_parse_col_spec(t) for t in _split_top_commas(kv["outputs"])]
    if not inputs or not outputs or any(c is None for c in (*inputs, *outputs)):
        return None
    return _DecisionTableSpec(
        hp,
        tuple(c for c in inputs if c is not None),
        tuple(c for c in outputs if c is not None),
    )


def _parse_md_row(line: str) -> list[str]:
    return [c.strip().strip("`") for c in line.strip().strip("|").split("|")]


def _cell_values(
    cell: str, col: _ColumnSpec, *, allow_wildcard: bool = True
) -> frozenset[str] | None:
    norm = cell.strip().strip("`")
    if allow_wildcard and norm.upper() in _WILDCARDS:
        return col.values
    if col.kind == "bool":
        canon = _BOOL_CANON.get(norm.upper())
        return frozenset({canon}) if canon is not None else None
    if col.kind == "enum":
        return frozenset({norm}) if norm in col.values else None
    return frozenset()


def _check_unique_disjointness(
    path: str,
    spec: _DecisionTableSpec,
    data_rows: Sequence[tuple[int, list[str]]],
) -> list[Finding]:
    if spec.hit_policy != "unique" or not all(
        c.kind in {"enum", "bool"} for c in spec.inputs
    ):
        return []
    row_sets: list[tuple[int, tuple[frozenset[str], ...]]] = []
    for line_no, cells in data_rows:
        parsed = [_cell_values(cells[i], col) for i, col in enumerate(spec.inputs)]
        if any(p is None for p in parsed):
            return []
        row_sets.append((line_no, tuple(p for p in parsed if p is not None)))
    findings: list[Finding] = []
    for idx_a in range(len(row_sets)):
        ln_a, sets_a = row_sets[idx_a]
        for idx_b in range(idx_a + 1, len(row_sets)):
            ln_b, sets_b = row_sets[idx_b]
            if all(a & b for a, b in zip(sets_a, sets_b, strict=True)):
                findings.append(
                    Finding(
                        path,
                        ln_b,
                        f"decision table with hit_policy=unique has overlapping rows "
                        f"(lines {ln_a} and {ln_b})",
                    )
                )
    return findings


def _validate_row_cells(
    path: str,
    line_no: int,
    cells: list[str],
    spec: _DecisionTableSpec,
) -> list[Finding]:
    all_cols = (*spec.inputs, *spec.outputs)
    if len(cells) != len(all_cols):
        return [
            Finding(
                path,
                line_no,
                f"decision table row has {len(cells)} cell(s), expected {len(all_cols)}",
            )
        ]
    findings: list[Finding] = []
    n_inputs = len(spec.inputs)
    for col_idx, (cell, col) in enumerate(zip(cells, all_cols, strict=True)):
        if col.kind not in {"enum", "bool"}:
            continue
        is_input = col_idx < n_inputs
        if _cell_values(cell, col, allow_wildcard=is_input) is None:
            suffix = " or wildcard '*'" if is_input else ""
            role = "cell" if is_input else "output cell"
            findings.append(
                Finding(
                    path,
                    line_no,
                    f"decision table {role} {cell!r} in column {col.name!r} is not "
                    f"in declared domain {sorted(col.values)!r}{suffix}",
                )
            )
    return findings


def _validate_one_decision_table(
    path: str,
    start_line: int,
    header_raw: str | None,
    headers: list[str],
    data_rows: Sequence[tuple[int, list[str]]],
) -> list[Finding]:
    if header_raw is None:
        return [
            Finding(
                path,
                start_line,
                "decision table requires a typed '<!-- decision-table: "
                "hit_policy=...; inputs=...; outputs=... -->' declaration",
            )
        ]
    spec = _parse_dt_header(header_raw)
    if spec is None:
        return [
            Finding(
                path,
                start_line,
                "malformed '<!-- decision-table: ... -->' header; require "
                "hit_policy=unique|first|collect, inputs=..., and outputs=...",
            )
        ]
    findings: list[Finding] = []
    if len(spec.inputs) < 2 or len(data_rows) < 4:
        findings.append(
            Finding(
                path,
                start_line,
                f"decision table has {len(spec.inputs)} input(s) and {len(data_rows)} "
                "data row(s) (minimum 2 inputs and 4 rows); replace trivial tables "
                "with concise prose rules",
            )
        )
    expected_cols = [c.name for c in (*spec.inputs, *spec.outputs)]
    if headers != expected_cols:
        findings.append(
            Finding(
                path,
                start_line,
                f"decision table headers {headers!r} do not match declared "
                f"inputs+outputs {expected_cols!r}",
            )
        )
        return findings
    for line_no, cells in data_rows:
        findings.extend(_validate_row_cells(path, line_no, cells, spec))
    if not findings:
        findings.extend(_check_unique_disjointness(path, spec, data_rows))
    return findings


def _collect_table_at(
    body_lines: Sequence[tuple[int, str]], start_idx: int
) -> tuple[list[str], list[tuple[int, list[str]]], int] | None:
    if start_idx + 1 >= len(body_lines):
        return None
    hdr_ln = body_lines[start_idx][1].strip()
    sep_ln = body_lines[start_idx + 1][1].strip()
    if not (hdr_ln.startswith("|") and sep_ln.startswith("|")):
        return None
    sep_cells = [c.strip() for c in sep_ln.strip("|").split("|")]
    if not sep_cells or not all(_TABLE_SEP_CELL_RE.match(c) for c in sep_cells):
        return None
    headers = _parse_md_row(hdr_ln)
    rows: list[tuple[int, list[str]]] = []
    idx = start_idx + 2
    while idx < len(body_lines) and body_lines[idx][1].strip().startswith("|"):
        rows.append((body_lines[idx][0], _parse_md_row(body_lines[idx][1])))
        idx += 1
    return headers, rows, idx


def check_decision_tables(
    body_lines: Sequence[tuple[int, str]], path: str
) -> list[Finding]:
    """Validate typed decision-table contracts, row counts, domains, and uniqueness."""
    findings: list[Finding] = []
    under_dt_heading = False
    pending_header: tuple[int, str] | None = None
    idx = 0
    while idx < len(body_lines):
        line_no, raw = body_lines[idx]
        s = raw.strip()
        if m_head := _at.HEADING_RE.match(raw):
            under_dt_heading = bool(_DECISION_TABLE_HEADING_RE.search(m_head.group(1)))
            pending_header = None
            idx += 1
            continue
        if s.startswith("<!--"):
            comment_text, next_idx = consume_html_comment(body_lines, idx)
            if m_dt := _DT_HEADER_RE.search(comment_text):
                pending_header = (line_no, m_dt.group(1))
            idx = next_idx
            continue
        if (
            s.startswith("|")
            and (tbl := _collect_table_at(body_lines, idx)) is not None
        ):
            headers, rows, next_idx = tbl
            if under_dt_heading or pending_header is not None:
                findings.extend(
                    _validate_one_decision_table(
                        path,
                        line_no,
                        pending_header[1] if pending_header else None,
                        headers,
                        rows,
                    )
                )
                under_dt_heading = False
                pending_header = None
            idx = next_idx
            continue
        if s:
            pending_header = None
        idx += 1
    return findings


def _is_skipped_section(title: str, names: frozenset[str]) -> bool:
    low = _LEADING_SEC_NUM_RE.sub("", title.strip()).lower()
    return any(
        low == sec or low.startswith((f"{sec} ", f"{sec}(", f"{sec}:")) for sec in names
    )


def _is_skipped_placeholder_heading(title: str) -> bool:
    return _is_skipped_section(title, _SKIP_PLACEHOLDER_SECTIONS)


def _is_glossary_heading(title: str) -> bool:
    low = title.lower()
    return any(word in low for word in _GLOSSARY_SECTION_WORDS)


def extract_accepted_doc_terms(
    body_lines: Sequence[tuple[int, str]],
) -> frozenset[str]:
    """Harvest approved multi-word terms from an accepted artifact's comments and glossary sections."""
    visible_lines, comments = strip_html_comments(body_lines)
    terms = extract_terms_from_comments(comments, HTML_APPROVED_TERMS_RE)
    glossary_lines: list[tuple[int, str]] = []
    in_glossary = False
    for line_no, visible in visible_lines:
        if not visible.lstrip().startswith("###") and (
            m := _at.ADR_H2_RE.match(visible)
        ):
            title = re.sub(r"(?:^|\s+)#+$", "", (m.group(1) or "").strip()).strip()
            in_glossary = not _is_skipped_placeholder_heading(
                title
            ) and _is_glossary_heading(title)
            continue
        if in_glossary:
            glossary_lines.append((line_no, visible))
    terms.update(collect_declared_terms(glossary_lines, allow_plain_csv=False))
    return frozenset(terms)


def check_unapproved_placeholder_labels(
    body_lines: Sequence[tuple[int, str]],
    path: str,
    *,
    status: str | None,
    strict_historical: bool = False,
    approved_terms: frozenset[str] = frozenset(),
) -> list[Finding]:
    """Flag casual numbered or lettered placeholder labels lacking governing approval."""
    if not strict_historical and status != "proposed":
        return []
    visible_lines, comments = strip_html_comments(body_lines)
    merged_approved = approved_terms | extract_terms_from_comments(
        comments, HTML_APPROVED_TERMS_RE
    )
    findings: list[Finding] = []
    skip_section = False
    seen: set[tuple[int, str]] = set()
    for line_no, visible in visible_lines:
        if not visible.lstrip().startswith("###") and (
            m := _at.ADR_H2_RE.match(visible)
        ):
            title = re.sub(r"(?:^|\s+)#+$", "", (m.group(1) or "").strip()).strip()
            skip_section = _is_skipped_placeholder_heading(title)
        if skip_section:
            continue
        cleaned = re.sub(r"[ \t]+", " ", INLINE_CODE_RE.sub(" CODE ", visible))
        cleaned_lower = cleaned.lower()
        for match in PLACEHOLDER_LABEL_RE.finditer(cleaned):
            label_norm = norm_term(match.group(0))
            if (line_no, label_norm) in seen or is_approved_at(
                cleaned_lower, match.start(), label_norm, merged_approved
            ):
                continue
            seen.add((line_no, label_norm))
            findings.append(
                Finding(
                    path,
                    line_no,
                    f"unapproved placeholder label {match.group(0)!r}; use the "
                    "concrete domain name or cite a governing source via --glossary "
                    "or '<!-- preflight:approved-terms ...; source=... -->'",
                )
            )
    return findings


def check_prose_shorthand(
    body_lines: Sequence[tuple[int, str]], path: str
) -> list[Finding]:
    """Flag unlinked shorthand obligations delegating to bare governance IDs."""
    findings: list[Finding] = []
    in_references = False
    for line_no, raw in body_lines:
        if not raw.lstrip().startswith("###") and (m := _at.ADR_H2_RE.match(raw)):
            title = re.sub(r"(?:^|\s+)#+$", "", (m.group(1) or "").strip()).strip()
            in_references = title.lower() == "references"
            continue
        if in_references or raw.rstrip().endswith(":"):
            continue
        stripped = _MD_LINK_RE.sub(" LINK ", raw)
        findings.extend(
            Finding(
                path,
                line_no,
                f"unlinked shorthand obligation {match.group(0)!r}; state the "
                "concrete rule in plain language and cite the governing artifact "
                "as a linked reference",
            )
            for match in _PROSE_SHORTHAND_RE.finditer(stripped)
            if match.group("inf") is None
        )
    return findings


def check_transient_execution_headings(
    body_lines: Sequence[tuple[int, str]],
    path: str,
    *,
    status: str | None,
    strict_historical: bool = False,
) -> list[Finding]:
    """Flag one-off migration, cutover, or execution-plan headings in durable specs."""
    if not strict_historical and status != "proposed":
        return []
    visible_lines, _ = strip_html_comments(body_lines)
    findings: list[Finding] = []
    skip_h2 = False
    skip_h3 = False
    for line_no, visible in visible_lines:
        if (m_sec := _H2_H3_RE.match(visible)) is not None:
            level, sec_title = len(m_sec.group(1)), m_sec.group(2).strip()
            skipped = _is_skipped_section(sec_title, _SKIP_TRANSIENT_ID_SECTIONS)
            if level == 2:
                skip_h2, skip_h3 = skipped, False
            else:
                skip_h3 = skipped
        if skip_h2 or skip_h3:
            continue
        if (m_head := _at.HEADING_RE.match(visible)) is None:
            continue
        title = m_head.group(1).strip()
        cleaned = _LEADING_SEC_NUM_RE.sub("", title.replace("`", "")).strip()
        if _TRANSIENT_EXEC_HEADING_RE.search(cleaned):
            findings.append(
                Finding(
                    path,
                    line_no,
                    f"heading {title!r} describes a one-off migration, cutover, or "
                    "execution-plan concern; move current-to-target mappings, cutover "
                    "steps, and delivery sequencing to an execution plan or pre-code "
                    "sketch and keep only durable steady-state contracts here",
                )
            )
    return findings


def check_transient_delivery_ids(
    body_lines: Sequence[tuple[int, str]],
    path: str,
    *,
    status: str | None,
    strict_historical: bool = False,
    approved_terms: frozenset[str] = frozenset(),
) -> list[Finding]:
    """Flag transient plan, PR, sprint, or delivery-unit IDs in durable spec prose."""
    if not strict_historical and status != "proposed":
        return []
    visible_lines, comments = strip_html_comments(body_lines)
    merged_approved = approved_terms | extract_terms_from_comments(
        comments, HTML_APPROVED_TERMS_RE
    )
    findings: list[Finding] = []
    skip_h2 = False
    skip_h3 = False
    seen: set[tuple[int, str]] = set()
    for line_no, visible in visible_lines:
        if (m_sec := _H2_H3_RE.match(visible)) is not None:
            level, title = len(m_sec.group(1)), m_sec.group(2).strip()
            skipped = _is_skipped_section(title, _SKIP_TRANSIENT_ID_SECTIONS)
            if level == 2:
                skip_h2, skip_h3 = skipped, False
            else:
                skip_h3 = skipped
        if skip_h2 or skip_h3:
            continue
        cleaned = re.sub(
            r"[ \t]+",
            " ",
            _MD_LINK_KEEP_LABEL_RE.sub(r"\1", visible.replace("`", "")),
        )
        cleaned_lower = cleaned.lower()
        for match in TRANSIENT_DELIVERY_ID_RE.finditer(cleaned):
            tok_norm = norm_term(match.group(0))
            if (line_no, tok_norm) in seen or is_approved_at(
                cleaned_lower, match.start(), tok_norm, merged_approved
            ):
                continue
            seen.add((line_no, tok_norm))
            findings.append(
                Finding(
                    path,
                    line_no,
                    f"transient delivery identifier {match.group(0)!r} in durable "
                    "document prose; replace plan, PR, sprint, or delivery-unit IDs "
                    "with durable domain or technical scope (or move historical "
                    "pointers to ## References)",
                )
            )
    return findings
