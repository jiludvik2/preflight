"""Validation of opt-in typed Markdown decision-table blocks."""

from __future__ import annotations

import itertools
import re
from collections.abc import Sequence
from dataclasses import dataclass

from _artifact_types import Finding
from _preflight_io import consume_html_comment

_DT_HEADER_RE = re.compile(r"<!--\s*decision-table:\s*(.*?)\s*-->", re.DOTALL)
_TABLE_SEP_CELL_RE = re.compile(r"^:?-{3,}:?$")
_BOOL_CANON: dict[str, str] = {
    "TRUE": "TRUE",
    "YES": "TRUE",
    "FALSE": "FALSE",
    "NO": "FALSE",
}
_BOOL_VALUES = frozenset({"TRUE", "FALSE"})
_VALID_HIT_POLICIES = frozenset({"unique", "first", "collect"})
_FIRST_COVER_MAX_PRODUCT = 4096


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
    if col.kind == "enum" and norm in col.values:
        return frozenset({norm})
    has_any_member = col.kind == "enum" and any(v.upper() == "ANY" for v in col.values)
    if allow_wildcard and (
        norm == "*" or (norm.upper() == "ANY" and not has_any_member)
    ):
        return col.values
    if col.kind == "bool":
        canon = _BOOL_CANON.get(norm.upper())
        return frozenset({canon}) if canon is not None else None
    if col.kind == "enum":
        return None
    return frozenset()


def _parse_finite_input_rows(
    spec: _DecisionTableSpec,
    data_rows: Sequence[tuple[int, list[str]]],
) -> list[tuple[int, tuple[frozenset[str], ...]]] | None:
    if not all(c.kind in {"enum", "bool"} for c in spec.inputs):
        return None
    row_sets: list[tuple[int, tuple[frozenset[str], ...]]] = []
    for line_no, cells in data_rows:
        parsed = [_cell_values(cells[i], col) for i, col in enumerate(spec.inputs)]
        if any(p is None for p in parsed):
            return None
        row_sets.append((line_no, tuple(p for p in parsed if p is not None)))
    return row_sets


def _bounded_domain_product(cols: Sequence[_ColumnSpec], limit: int) -> int | None:
    prod = 1
    for col in cols:
        prod *= len(col.values)
        if prod > limit:
            return None
    return prod


def _check_unique_disjointness(
    path: str,
    spec: _DecisionTableSpec,
    data_rows: Sequence[tuple[int, list[str]]],
) -> list[Finding]:
    if spec.hit_policy != "unique":
        return []
    row_sets = _parse_finite_input_rows(spec, data_rows)
    if row_sets is None:
        return []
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


def _check_first_shadowing(
    path: str,
    spec: _DecisionTableSpec,
    data_rows: Sequence[tuple[int, list[str]]],
) -> list[Finding]:
    if spec.hit_policy != "first":
        return []
    row_sets = _parse_finite_input_rows(spec, data_rows)
    if row_sets is None:
        return []
    use_exact = (
        _bounded_domain_product(spec.inputs, _FIRST_COVER_MAX_PRODUCT) is not None
    )
    seen_tuples: set[tuple[str, ...]] = set()
    findings: list[Finding] = []
    for idx_b, (ln_b, sets_b) in enumerate(row_sets):
        shadowed_by = next(
            (
                ln_a
                for ln_a, sets_a in row_sets[:idx_b]
                if all(b <= a for a, b in zip(sets_a, sets_b, strict=True))
            ),
            None,
        )
        if shadowed_by is not None:
            findings.append(
                Finding(
                    path,
                    ln_b,
                    f"decision table with hit_policy=first has unreachable row "
                    f"at line {ln_b} shadowed by earlier row at line {shadowed_by}",
                )
            )
            continue
        if use_exact:
            row_tuples = set(itertools.product(*sets_b))
            if row_tuples <= seen_tuples:
                findings.append(
                    Finding(
                        path,
                        ln_b,
                        f"decision table with hit_policy=first has unreachable row "
                        f"at line {ln_b} covered by earlier rows",
                    )
                )
            else:
                seen_tuples.update(row_tuples)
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
    header_raw: str,
    headers: list[str],
    data_rows: Sequence[tuple[int, list[str]]],
) -> list[Finding]:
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
    if not data_rows:
        findings.append(
            Finding(
                path,
                start_line,
                "decision table must contain at least one data row",
            )
        )
        return findings
    for line_no, cells in data_rows:
        findings.extend(_validate_row_cells(path, line_no, cells, spec))
    if not findings:
        findings.extend(_check_unique_disjointness(path, spec, data_rows))
        findings.extend(_check_first_shadowing(path, spec, data_rows))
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
    """Validate opt-in typed decision-table contracts, domains, uniqueness, and first-match reachability."""
    findings: list[Finding] = []
    pending_header: tuple[int, str] | None = None
    idx = 0
    while idx < len(body_lines):
        line_no, raw = body_lines[idx]
        s = raw.strip()
        if s.startswith("<!--"):
            comment_text, next_idx = consume_html_comment(body_lines, idx)
            if m_dt := _DT_HEADER_RE.search(comment_text):
                if pending_header is not None:
                    findings.append(
                        Finding(
                            path,
                            pending_header[0],
                            "orphaned '<!-- decision-table: ... -->' declaration is not "
                            "immediately followed by a valid Markdown table",
                        )
                    )
                pending_header = (line_no, m_dt.group(1))
            idx = next_idx
            continue
        if (
            s.startswith("|")
            and (tbl := _collect_table_at(body_lines, idx)) is not None
        ):
            headers, rows, next_idx = tbl
            if pending_header is not None:
                findings.extend(
                    _validate_one_decision_table(
                        path,
                        line_no,
                        pending_header[1],
                        headers,
                        rows,
                    )
                )
                pending_header = None
            idx = next_idx
            continue
        if s and pending_header is not None:
            findings.append(
                Finding(
                    path,
                    pending_header[0],
                    "orphaned '<!-- decision-table: ... -->' declaration is not "
                    "immediately followed by a valid Markdown table",
                )
            )
            pending_header = None
        idx += 1
    if pending_header is not None:
        findings.append(
            Finding(
                path,
                pending_header[0],
                "orphaned '<!-- decision-table: ... -->' declaration is not "
                "immediately followed by a valid Markdown table",
            )
        )
    return findings
