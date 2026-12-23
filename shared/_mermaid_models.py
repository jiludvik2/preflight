"""Structural checks for Mermaid erDiagram, classDiagram, and C4Context blocks."""

from __future__ import annotations

import re
from collections.abc import Sequence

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
_C4_ELEMENT_RE = re.compile(
    r"^\s*(?:Person|Person_Ext|System|System_Ext|SystemDb|SystemDb_Ext"
    r"|SystemQueue|SystemQueue_Ext)\s*\("
)
_C4_UNI_REL_RE = re.compile(
    r"^\s*(?:Rel|Rel_Back|Rel_U|Rel_Up|Rel_D|Rel_Down|Rel_L|Rel_Left"
    r"|Rel_R|Rel_Right|Rel_Neighbor|RelIndex)\s*\("
)
_C4_BI_REL_RE = re.compile(
    r"^\s*(BiRel(?:_(?:U|Up|D|Down|L|Left|R|Right|Back|Neighbor)|Index)?)\s*\("
)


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


def _strip_c4_comment_and_track_quotes(
    line: str, *, in_quote: bool
) -> tuple[str, bool]:
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if in_quote and ch == "\\":
            escaped = True
        elif ch == '"':
            in_quote = not in_quote
        elif not in_quote and line.startswith("%%", idx):
            return line[:idx], in_quote
    return line, in_quote


def lint_c4_context_block(
    b_idx: int,
    body_lines: Sequence[tuple[int, str]],
) -> tuple[int, int, list[dict[str, object]]]:
    """Parse and lint one Mermaid C4Context block."""
    node_count = 0
    edge_count = 0
    in_quote = False
    findings: list[dict[str, object]] = []
    for ln, raw in body_lines:
        started_in_quote = in_quote
        cleaned, in_quote = _strip_c4_comment_and_track_quotes(raw, in_quote=in_quote)
        if started_in_quote or not (s := cleaned.strip()):
            continue
        if _C4_ELEMENT_RE.match(s):
            node_count += 1
        elif _C4_UNI_REL_RE.match(s):
            edge_count += 1
        elif bm := _C4_BI_REL_RE.match(s):
            edge_count += 1
            macro = bm.group(1)
            findings.append(
                _mk_finding(
                    b_idx,
                    ln,
                    "c4_bidirectional_rel",
                    f"bidirectional C4 relationship {macro}(...) is forbidden; "
                    "use explicit unidirectional Rel(...) arrows",
                    {"macro": macro},
                )
            )
    return node_count, edge_count, findings
