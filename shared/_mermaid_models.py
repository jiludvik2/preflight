"""Mermaid workflow label linting and ERD / classDiagram structural checks."""

from __future__ import annotations

import re
from collections.abc import Sequence

from _preflight_io import (
    INLINE_CODE_RE,
    MERMAID_APPROVED_TERMS_RE,
    PLACEHOLDER_LABEL_RE,
    extract_terms_from_comments,
    is_approved_at,
    norm_term,
    unwrap_mermaid_label,
)

_GOV_ID_RE = re.compile(
    r"\b(?:(?:ADR|ARCH|DESIGN|REQUIREMENTS|API|ROADMAP)-\d{3,}(?:-D\d+)?|"
    r"REQ-\d+-\d+|SPEC-\d+)\b"
)
_GENERIC_WORKFLOW_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "apply",
        "check",
        "comply",
        "enforce",
        "follow",
        "for",
        "in",
        "is",
        "meets",
        "of",
        "on",
        "or",
        "per",
        "rule",
        "rules",
        "run",
        "satisfy",
        "see",
        "the",
        "to",
        "use",
        "uses",
        "with",
    }
)
_CAMEL_SPLIT_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z]|[^A-Za-z]|$)|[A-Z]?[a-z]+|[0-9]+")
_STATE_GUARD_RE = re.compile(r"\[([^\]]+)\]")
_WRAPPER_SNAKE_SUFFIXES = (
    "_LINK",
    "_JOIN",
    "_XREF",
    "_JUNCTION",
    "_ASSOC",
    "_WRAPPER",
    "_HELPER",
    "_BRIDGE_TABLE",
    "_LINK_TABLE",
    "_MAPPING",
)
_WRAPPER_CAMEL_RE = re.compile(
    r"[a-z](Link|Join|Xref|Junction|Assoc|Wrapper|Helper|BridgeTable|LinkTable|Mapping)$"
)
_ERD_ENTITY_START_RE = re.compile(
    r'^\s*([A-Za-z][A-Za-z0-9_-]*)(?:\s*\["[^"]*"\])?\s*\{\s*$'
)
_ERD_FIELD_RE = re.compile(
    r"^\s*([A-Za-z][A-Za-z0-9_<>~(),.\[\]-]*)\s+([A-Za-z][A-Za-z0-9_-]*)\b"
)
_ERD_REL_RE = re.compile(
    r"^\s*([A-Za-z][A-Za-z0-9_-]*)\s+"
    r"([|o}{]{2}|[|o}{])(--|\.\.)([|o}{]{2}|[|o}{])\s+"
    r"([A-Za-z][A-Za-z0-9_-]*)\s*(?::\s*(.*))?$"
)
_CLASS_DEF_RE = re.compile(r'^\s*class\s+([A-Za-z][A-Za-z0-9_-]*)(?:\s*\["[^"]*"\])?\b')
_CLASS_FIELD_RE = re.compile(
    r"^\s*[+\-#~]?\s*([A-Za-z][A-Za-z0-9_<>~,\[\].-]*)\s+([A-Za-z][A-Za-z0-9_-]*)\s*$"
)
_CLASS_REL_RE = re.compile(
    r'^\s*([A-Za-z][A-Za-z0-9_-]*)\s*(?:"[^"]*"\s*)?'
    r"(<\|--|--\|>|<\|\.\.|\.\.\|>|\*--|--\*|o--|--o|<-->|<--|--|-->|<\.\.|\.\.>|\.\.)\s*"
    r'(?:"[^"]*"\s*)?([A-Za-z][A-Za-z0-9_-]*)\s*(?::\s*(.*))?$'
)
_CLASS_INHERIT_OPS = frozenset(
    {"<|--", "--|>", "<|..", "..|>", "*--", "--*", "o--", "--o"}
)
_ALLOW_TRACEABILITY_RE = re.compile(r"%%\s*preflight:traceability-diagram\b")
_ALLOW_ENTITY_NAME_RE = re.compile(r"%%\s*preflight:allow-entity-name\b")
_SUBGRAPH_TITLE_RE = re.compile(
    r"^subgraph\s+(?:[A-Za-z0-9_][A-Za-z0-9_.-]*\s*\[\s*(?P<bracket>.*)\s*\]|(?P<bare>.+))$",
    re.IGNORECASE,
)
_STATE_NOTE_OPEN_RE = re.compile(
    r"^note\s+(?:(?:left|right)\s+of\b|(?:left|right)(?:\s|$))", re.IGNORECASE
)
_STATE_ALIAS_LINE_RE = re.compile(
    r'^state\s+(?P<lbl>"(?:\\.|[^"])*")\s+as\s+(?P<sid>[A-Za-z0-9_][A-Za-z0-9_.-]*)\s*\{?\s*$'
)
_STATE_DESC_LINE_RE = re.compile(
    r"^(?P<sid>[A-Za-z0-9_][A-Za-z0-9_.-]*)\s*:\s*(?P<desc>.+)$"
)
_STATE_DESC_SKIP_IDS = frozenset({"acctitle", "accdescr", "note"})


def _mk_finding(
    b_idx: int, ln: int | None, code: str, msg: str, wit: dict[str, object]
) -> dict[str, object]:
    return {
        "block_index": b_idx,
        "line": ln,
        "code": code,
        "message": msg,
        "witness": wit,
    }


def _strip_comment(line: str) -> str:
    in_q = False
    for idx, ch in enumerate(line):
        if ch == '"' and (idx == 0 or line[idx - 1] != "\\"):
            in_q = not in_q
        elif not in_q and line.startswith("%%", idx):
            return line[:idx]
    return line


def _has_marker(
    body_lines: Sequence[tuple[int, str]], pattern: re.Pattern[str]
) -> bool:
    return any(pattern.search(raw) for _, raw in body_lines)


def _is_shorthand_box_label(label: str) -> bool:
    without_ids = _GOV_ID_RE.sub(" ", label)
    words = [
        w.lower()
        for w in _CAMEL_SPLIT_RE.findall(without_ids)
        if w.lower() not in _GENERIC_WORKFLOW_WORDS
    ]
    return len(words) < 3


def lint_flowchart_opaque_ids(
    b_idx: int,
    body_lines: Sequence[tuple[int, str]],
    nodes: dict[str, tuple[int, int | None, tuple[str, ...]]],
    edges: Sequence[tuple[str, str, str, str, int]],
    *,
    allow_traceability_ids: bool = False,
) -> list[dict[str, object]]:
    """Flag opaque governance IDs in flowchart diamonds, guards, and shorthand boxes."""
    if allow_traceability_ids or _has_marker(body_lines, _ALLOW_TRACEABILITY_RE):
        return []
    findings: list[dict[str, object]] = []
    diamond_ids = {nid for nid, (_, d_ln, _) in nodes.items() if d_ln is not None}
    for nid, (first_ln, d_ln, labels) in nodes.items():
        for lbl in labels:
            if not (m := _GOV_ID_RE.search(lbl)):
                continue
            if d_ln is not None or _is_shorthand_box_label(lbl):
                kind = "decision diamond" if d_ln is not None else "workflow node"
                findings.append(
                    _mk_finding(
                        b_idx,
                        d_ln if d_ln is not None else first_ln,
                        "opaque_id_in_workflow",
                        f"{kind} '{nid}' uses opaque governance ID '{m.group(0)}'; "
                        "state the concrete condition or action in plain language and "
                        "move traceability IDs to prose or a traceability matrix",
                        {"node": nid, "id": m.group(0), "label": lbl},
                    )
                )
                break
    for src, dst, lbl, _, ln in edges:
        if src in diamond_ids and (m := _GOV_ID_RE.search(lbl)):
            findings.append(
                _mk_finding(
                    b_idx,
                    ln,
                    "opaque_id_in_workflow",
                    f"decision edge '{src} -> {dst}' uses opaque governance ID "
                    f"'{m.group(0)}'; state the concrete outcome in plain language",
                    {"source": src, "target": dst, "id": m.group(0), "label": lbl},
                )
            )
    return findings


def _collect_mermaid_approved_terms(
    body_lines: Sequence[tuple[int, str]],
) -> set[str]:
    return extract_terms_from_comments(
        [raw for _, raw in body_lines], MERMAID_APPROVED_TERMS_RE
    )


def _placeholder_findings_for_label(
    b_idx: int,
    ln: int | None,
    label: str,
    context: dict[str, object],
    approved: frozenset[str],
) -> list[dict[str, object]]:
    cleaned = re.sub(r"[ \t]+", " ", INLINE_CODE_RE.sub(" CODE ", label))
    cleaned_lower = cleaned.lower()
    findings: list[dict[str, object]] = []
    seen: set[str] = set()
    for match in PLACEHOLDER_LABEL_RE.finditer(cleaned):
        label_norm = norm_term(match.group(0))
        if label_norm in seen or is_approved_at(
            cleaned_lower, match.start(), label_norm, approved
        ):
            continue
        seen.add(label_norm)
        findings.append(
            _mk_finding(
                b_idx,
                ln,
                "unapproved_placeholder_label",
                f"workflow label uses unapproved placeholder {match.group(0)!r}; "
                "use the concrete domain name or cite a governing source via "
                "--glossary or '%% preflight:approved-terms ...; source=...'",
                {**context, "placeholder": match.group(0), "label": label},
            )
        )
    return findings


def _extract_subgraph_titles(
    body_lines: Sequence[tuple[int, str]],
) -> list[tuple[int, str]]:
    titles: list[tuple[int, str]] = []
    for ln, raw in body_lines:
        cleaned = _strip_comment(raw).strip()
        if not cleaned:
            continue
        if sm := _SUBGRAPH_TITLE_RE.match(cleaned):
            raw_title = (
                sm.group("bracket")
                if sm.group("bracket") is not None
                else sm.group("bare")
            )
            if title := unwrap_mermaid_label(raw_title or ""):
                titles.append((ln, title))
    return titles


def lint_flowchart_placeholders(
    b_idx: int,
    body_lines: Sequence[tuple[int, str]],
    nodes: dict[str, tuple[int, int | None, tuple[str, ...]]],
    edges: Sequence[tuple[str, str, str, str, int]],
    *,
    approved_terms: frozenset[str] = frozenset(),
) -> list[dict[str, object]]:
    """Flag unapproved placeholder labels inside flowchart nodes, edges, and subgraphs."""
    merged = approved_terms | _collect_mermaid_approved_terms(body_lines)
    findings: list[dict[str, object]] = []
    for ln, title in _extract_subgraph_titles(body_lines):
        findings.extend(
            _placeholder_findings_for_label(
                b_idx, ln, title, {"subgraph": title}, merged
            )
        )
    for nid, (first_ln, d_ln, labels) in nodes.items():
        ln = d_ln if d_ln is not None else first_ln
        for lbl in labels:
            findings.extend(
                _placeholder_findings_for_label(b_idx, ln, lbl, {"node": nid}, merged)
            )
    for src, dst, lbl, _, ln in edges:
        if lbl:
            findings.extend(
                _placeholder_findings_for_label(
                    b_idx, ln, lbl, {"source": src, "target": dst}, merged
                )
            )
    return findings


def _extract_state_labels(
    body_lines: Sequence[tuple[int, str]],
) -> list[tuple[int, str, str]]:
    labels: list[tuple[int, str, str]] = []
    in_note = False
    for ln, raw in body_lines:
        line = _strip_comment(raw).strip()
        if not line:
            continue
        if in_note:
            in_note = line.lower() != "end note"
            continue
        if _STATE_NOTE_OPEN_RE.match(line):
            in_note = ":" not in line
            continue
        if am := _STATE_ALIAS_LINE_RE.match(line):
            labels.append((ln, am.group("sid"), unwrap_mermaid_label(am.group("lbl"))))
        elif "-->" not in line and (dm := _STATE_DESC_LINE_RE.match(line)):
            sid = dm.group("sid")
            if sid.lower() not in _STATE_DESC_SKIP_IDS:
                labels.append((ln, sid, unwrap_mermaid_label(dm.group("desc"))))
    return labels


def lint_statechart_placeholders(
    b_idx: int,
    body_lines: Sequence[tuple[int, str]],
    transitions: Sequence[tuple[str, str, str, int]],
    *,
    approved_terms: frozenset[str] = frozenset(),
) -> list[dict[str, object]]:
    """Flag unapproved placeholder labels inside stateDiagram transitions, aliases, and descriptions."""
    merged = approved_terms | _collect_mermaid_approved_terms(body_lines)
    findings: list[dict[str, object]] = []
    for ln, sid, lbl in _extract_state_labels(body_lines):
        if lbl:
            findings.extend(
                _placeholder_findings_for_label(b_idx, ln, lbl, {"state": sid}, merged)
            )
    for src, dst, lbl, ln in transitions:
        if lbl:
            findings.extend(
                _placeholder_findings_for_label(
                    b_idx, ln, lbl, {"source": src, "target": dst}, merged
                )
            )
    return findings


def lint_statechart_opaque_ids(
    b_idx: int,
    body_lines: Sequence[tuple[int, str]],
    transitions: Sequence[tuple[str, str, str, int]],
    *,
    allow_traceability_ids: bool = False,
) -> list[dict[str, object]]:
    """Flag opaque governance IDs inside stateDiagram-v2 transition guards."""
    if allow_traceability_ids or _has_marker(body_lines, _ALLOW_TRACEABILITY_RE):
        return []
    findings: list[dict[str, object]] = []
    for src, dst, lbl, ln in transitions:
        for g_m in _STATE_GUARD_RE.finditer(lbl):
            if m := _GOV_ID_RE.search(g_m.group(1)):
                findings.append(
                    _mk_finding(
                        b_idx,
                        ln,
                        "opaque_id_in_workflow",
                        f"statechart guard on '{src} -> {dst}' uses opaque governance "
                        f"ID '{m.group(0)}'; state the concrete guard condition",
                        {"source": src, "target": dst, "id": m.group(0), "label": lbl},
                    )
                )
                break
    return findings


def _wrapper_suffix(name: str) -> str | None:
    upper = name.upper()
    for suf in _WRAPPER_SNAKE_SUFFIXES:
        if upper.endswith(suf) and len(upper) > len(suf):
            return suf
    if m := _WRAPPER_CAMEL_RE.search(name):
        return m.group(1)
    return None


def _check_entity_names(
    b_idx: int,
    entities: dict[str, int],
    *,
    allow_names: bool,
) -> list[dict[str, object]]:
    if allow_names:
        return []
    findings: list[dict[str, object]] = []
    for name, ln in entities.items():
        if (suf := _wrapper_suffix(name)) is not None:
            findings.append(
                _mk_finding(
                    b_idx,
                    ln,
                    "entity_wrapper_name",
                    f"entity '{name}' uses implementation-wrapper suffix '{suf}'; "
                    "rename to a real-world concept at its native grain, or for an "
                    "associative entity name the two domain nouns it connects",
                    {"entity": name, "suffix": suf},
                )
            )
    return findings


def _is_many_token(tok: str) -> bool:
    return "{" in tok or "}" in tok


def _has_pk_fk_key(tail: str) -> bool:
    before_comment = tail.split('"', 1)[0]
    tokens = {tok.upper() for tok in re.split(r"[\s,]+", before_comment) if tok}
    return bool({"PK", "FK"} & tokens)


def _record_erd_field(
    b_idx: int,
    ln: int,
    cur_ent: str,
    s: str,
    fields: dict[str, dict[str, tuple[str, int]]],
) -> tuple[bool, dict[str, object] | None]:
    fm = _ERD_FIELD_RE.match(s)
    if fm is None:
        return False, None
    ftype, fname = fm.group(1), fm.group(2)
    has_key = _has_pk_fk_key(s[fm.end() :])
    prev = fields[cur_ent].get(fname)
    if prev is not None and prev[0] != ftype:
        return has_key, _mk_finding(
            b_idx,
            ln,
            "erd_type_conflict",
            f"conflicting field type for {cur_ent}.{fname}: "
            f"{prev[0]} (line {prev[1]}) vs {ftype}",
            {"entity": cur_ent, "field": fname, "types": [prev[0], ftype]},
        )
    fields[cur_ent][fname] = (ftype, ln)
    return has_key, None


def _parse_erd_lines(
    b_idx: int,
    body_lines: Sequence[tuple[int, str]],
) -> tuple[
    dict[str, int],
    list[tuple[str, str, str, str, str, int]],
    bool,
    list[dict[str, object]],
]:
    entities: dict[str, int] = {}
    block_defs: dict[str, int] = {}
    fields: dict[str, dict[str, tuple[str, int]]] = {}
    rels: list[tuple[str, str, str, str, str, int]] = []
    findings: list[dict[str, object]] = []
    has_typed_attrs = False
    cur_ent: str | None = None
    for ln, raw in body_lines:
        if not (s := _strip_comment(raw).strip()):
            continue
        if cur_ent is not None:
            if s == "}":
                cur_ent = None
            else:
                typed, err = _record_erd_field(b_idx, ln, cur_ent, s, fields)
                has_typed_attrs = has_typed_attrs or typed
                if err is not None:
                    findings.append(err)
            continue
        if em := _ERD_ENTITY_START_RE.match(s):
            ent = em.group(1)
            entities.setdefault(ent, ln)
            if ent in block_defs:
                findings.append(
                    _mk_finding(
                        b_idx,
                        ln,
                        "erd_duplicate_entity",
                        f"duplicate entity block '{ent}' (first defined at line {block_defs[ent]})",
                        {"entity": ent, "first_line": block_defs[ent]},
                    )
                )
            else:
                block_defs[ent] = ln
            fields.setdefault(ent, {})
            cur_ent = ent
        elif rm := _ERD_REL_RE.match(s):
            left, lcard, _, rcard, right, lbl = rm.groups()
            entities.setdefault(left, ln)
            entities.setdefault(right, ln)
            rels.append((left, lcard, rcard, right, (lbl or "").strip().strip('"'), ln))
    return entities, rels, has_typed_attrs, findings


def lint_erd_block(
    b_idx: int,
    body_lines: Sequence[tuple[int, str]],
    *,
    normalized_erd: bool = False,
) -> tuple[int, int, list[dict[str, object]]]:
    """Parse and lint one Mermaid erDiagram block."""
    entities, rels, has_typed_attrs, findings = _parse_erd_lines(b_idx, body_lines)
    allow_names = _has_marker(body_lines, _ALLOW_ENTITY_NAME_RE)
    findings.extend(_check_entity_names(b_idx, entities, allow_names=allow_names))
    check_m2m = normalized_erd or has_typed_attrs
    for left, lcard, rcard, right, lbl, ln in rels:
        if not lbl:
            findings.append(
                _mk_finding(
                    b_idx,
                    ln,
                    "erd_unlabeled_relationship",
                    f"ERD relationship between '{left}' and '{right}' requires a verb label",
                    {"left": left, "right": right},
                )
            )
        if check_m2m and _is_many_token(lcard) and _is_many_token(rcard):
            findings.append(
                _mk_finding(
                    b_idx,
                    ln,
                    "erd_many_to_many",
                    f"raw many-to-many link between '{left}' and '{right}' in a PK/FK-keyed or --normalized-erd ERD; "
                    "resolve with a named associative entity",
                    {"left": left, "right": right},
                )
            )
    return len(entities), len(rels), findings


def _record_class_field(
    b_idx: int,
    ln: int,
    cur_cls: str,
    s: str,
    fields: dict[str, dict[str, tuple[str, int]]],
) -> dict[str, object] | None:
    fm = _CLASS_FIELD_RE.match(s)
    if fm is None:
        return None
    ftype, fname = fm.group(1), fm.group(2)
    prev = fields[cur_cls].get(fname)
    if prev is not None and prev[0] != ftype:
        return _mk_finding(
            b_idx,
            ln,
            "erd_type_conflict",
            f"conflicting field type for {cur_cls}.{fname}: "
            f"{prev[0]} (line {prev[1]}) vs {ftype}",
            {"entity": cur_cls, "field": fname, "types": [prev[0], ftype]},
        )
    fields[cur_cls][fname] = (ftype, ln)
    return None


def _register_class_block(
    b_idx: int,
    ln: int,
    cls_name: str,
    block_defs: dict[str, int],
    fields: dict[str, dict[str, tuple[str, int]]],
) -> dict[str, object] | None:
    fields.setdefault(cls_name, {})
    if cls_name in block_defs:
        return _mk_finding(
            b_idx,
            ln,
            "erd_duplicate_entity",
            f"duplicate class block '{cls_name}' "
            f"(first defined at line {block_defs[cls_name]})",
            {"entity": cls_name, "first_line": block_defs[cls_name]},
        )
    block_defs[cls_name] = ln
    return None


def _parse_class_lines(
    b_idx: int,
    body_lines: Sequence[tuple[int, str]],
) -> tuple[
    dict[str, int],
    list[tuple[str, str, str, str, int]],
    list[dict[str, object]],
]:
    classes: dict[str, int] = {}
    block_defs: dict[str, int] = {}
    fields: dict[str, dict[str, tuple[str, int]]] = {}
    rels: list[tuple[str, str, str, str, int]] = []
    findings: list[dict[str, object]] = []
    cur_cls: str | None = None
    for ln, raw in body_lines:
        if not (s := _strip_comment(raw).strip()):
            continue
        if cur_cls is not None:
            if "}" in s:
                cur_cls = None
            elif (
                err := _record_class_field(b_idx, ln, cur_cls, s, fields)
            ) is not None:
                findings.append(err)
            continue
        if cm := _CLASS_DEF_RE.match(s):
            cls_name = cm.group(1)
            classes.setdefault(cls_name, ln)
            if "{" in s:
                if dup := _register_class_block(
                    b_idx, ln, cls_name, block_defs, fields
                ):
                    findings.append(dup)
                cur_cls = None if "}" in s else cls_name
        elif rm := _CLASS_REL_RE.match(s):
            left, op, right, lbl = rm.groups()
            classes.setdefault(left, ln)
            classes.setdefault(right, ln)
            rels.append((left, op, right, (lbl or "").strip().strip('"'), ln))
    return classes, rels, findings


def lint_class_diagram_block(
    b_idx: int,
    body_lines: Sequence[tuple[int, str]],
) -> tuple[int, int, list[dict[str, object]]]:
    """Parse and lint one Mermaid classDiagram block."""
    classes, rels, findings = _parse_class_lines(b_idx, body_lines)
    allow_names = _has_marker(body_lines, _ALLOW_ENTITY_NAME_RE)
    findings.extend(_check_entity_names(b_idx, classes, allow_names=allow_names))
    for left, op, right, lbl, ln in rels:
        if op not in _CLASS_INHERIT_OPS and not lbl:
            findings.append(
                _mk_finding(
                    b_idx,
                    ln,
                    "class_unlabeled_association",
                    f"class association between '{left}' and '{right}' requires a verb label",
                    {"left": left, "right": right, "operator": op},
                )
            )
    return len(classes), len(rels), findings
