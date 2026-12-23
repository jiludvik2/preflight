#!/usr/bin/env python3
"""Validate structural invariants of Mermaid flowcharts, statecharts, ERDs, class diagrams, and C4Context."""

from __future__ import annotations

import argparse
import graphlib
import json
import re
import sys
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

_SHARED_DIR = Path(__file__).resolve().parent
if str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

import _mermaid_models as _mm  # noqa: E402
from _preflight_io import (  # noqa: E402
    MAX_BYTES as MAX_BYTES,
    IoError,
    iter_fenced_blocks,
    read_source_text as _io_read_source_text,
    unwrap_mermaid_label,
)

_FLOWCHART_RE = re.compile(r"^(?:flowchart|graph)\b", re.IGNORECASE)
_STATECHART_RE = re.compile(r"^stateDiagram(?:-v2)?\b", re.IGNORECASE)
_ERD_RE = re.compile(r"^erDiagram\b", re.IGNORECASE)
_CLASS_RE = re.compile(r"^classDiagram\b", re.IGNORECASE)
_C4_CONTEXT_RE = re.compile(r"^C4Context\b", re.IGNORECASE)
_SKIPPED_HEADERS = frozenset(
    {
        "sequencediagram",
        "gantt",
        "pie",
        "gitgraph",
        "journey",
        "mindmap",
        "timeline",
        "quadrantchart",
        "requirementdiagram",
        "c4container",
        "c4component",
        "c4dynamic",
        "c4deployment",
        "sankey-beta",
        "xychart-beta",
        "block-beta",
        "packet-beta",
        "kanban",
        "architecture-beta",
    }
)
_SUBGRAPH_RE = re.compile(r"^subgraph\b(.*)$", re.IGNORECASE)
_SKIP_STMT_RE = re.compile(
    r"^(?:direction\s+(?:TB|TD|BT|RL|LR)\b|(?:classDef|class|style|linkStyle|click)\b"
    r"|(?:accTitle|accDescr)\s*:|hide\s+empty\s+description\s*$|scale\s+\d+\s*$)",
    re.IGNORECASE,
)
_STATE_NOTE_RE = re.compile(
    r"^note\s+(?:(?:left|right)\s+of\b|(?:left|right)(?:\s|$))", re.IGNORECASE
)
_CLASS_SUFFIX_RE = re.compile(r":::[A-Za-z0-9_-]+$")
_NODE_ID_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
_EDGE_SIMPLE_RE = re.compile(
    r"^(?:<--+>|o--+o|x--+x|<==+>|<=+>|~~~|-\.+->|-\.+-|==+>|===+|--+[>ox]|--+|[ox]--+)"
)
_EDGE_TEXT_OPEN_RE = re.compile(r"^(--|-\.|==)(?=\s*\S)")
_SHAPE_DELIMS = (
    ("{{", "}}"),
    ("([", "])"),
    ("[[", "]]"),
    ("[(", ")]"),
    ("((", "))"),
    ("[/", "/]"),
    ("[\\", "\\]"),
    ("[", "]"),
    ("(", ")"),
    ("{", "}"),
    (">", "]"),
)
_STATE_ALIAS_RE = re.compile(
    r'^state\s+"([^"]*)"\s+as\s+([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*(\{)?\s*$'
)
_STATE_STEREO_RE = re.compile(
    r"^state\s+([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*<<\s*(choice|fork|join)\s*>>\s*$",
    re.IGNORECASE,
)
_STATE_COMP_OPEN_RE = re.compile(
    r"^(?:state\s+)?([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*\{\s*$"
)
_STATE_TRANS_RE = re.compile(
    r"^(\[\*\]|[A-Za-z0-9_][A-Za-z0-9_.-]*)\s*-->\s*(\[\*\]|[A-Za-z0-9_][A-Za-z0-9_.-]*)\s*(?::\s*(.*))?$"
)
_STATE_DESC_RE = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*:\s*(.*)$")


class InputError(Exception):
    """Raised when input files, CLI flags, or diagram headers are invalid."""


@dataclass(frozen=True)
class _RawBlock:
    block_index: int
    start_line: int
    diagram_header: str
    kind: str
    body_lines: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class _StateRegion:
    region_id: str
    owner_state: str | None
    states: dict[str, int]
    transitions: tuple[tuple[str, str, str, str, int], ...]
    child_region_ids: tuple[str, ...]


def _finding(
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


def _classify_header(hdr_text: str, hdr_line: int) -> tuple[str, str]:
    tok = hdr_text.split()[0].rstrip(";")
    for pat, kind in (
        (_FLOWCHART_RE, "flowchart"),
        (_STATECHART_RE, "statechart"),
        (_ERD_RE, "erd"),
        (_CLASS_RE, "classdiagram"),
        (_C4_CONTEXT_RE, "c4context"),
    ):
        if pat.match(hdr_text):
            return kind, tok
    if tok.lower() in _SKIPPED_HEADERS:
        return "skipped", tok
    raise InputError(
        f"line {hdr_line}: unrecognized Mermaid diagram header {hdr_text!r}"
    )


def _skip_fm(raw_lines: Sequence[tuple[int, str]]) -> int:
    idx, n = 0, len(raw_lines)
    while idx < n and not raw_lines[idx][1].strip():
        idx += 1
    if idx < n and raw_lines[idx][1].strip() == "---":
        fm_line = raw_lines[idx][0]
        idx += 1
        while idx < n and raw_lines[idx][1].strip() != "---":
            idx += 1
        if idx >= n:
            raise InputError(
                f"line {fm_line}: unclosed YAML frontmatter in Mermaid block"
            )
        idx += 1
    return idx


def _parse_block(
    block_index: int, start_line: int, raw_lines: Sequence[tuple[int, str]]
) -> _RawBlock:
    idx = _skip_fm(raw_lines)
    body: list[tuple[int, str]] = []
    hdr_info: tuple[int, str] | None = None
    in_init = False
    for line_no, raw in raw_lines[idx:]:
        text = raw
        s = text.strip()
        if in_init or s.startswith("%%{"):
            end = s.find("}%%", 0 if in_init else 3)
            in_init = end == -1
            if in_init:
                continue
            text = s[end + 3 :].strip()
        cleaned = _strip_comment(text).strip()
        if hdr_info is None and cleaned:
            hdr_info = (line_no, cleaned)
        elif text.strip():
            body.append((line_no, text))
    if hdr_info is None:
        raise InputError(
            f"line {raw_lines[0][0] if raw_lines else 1}: empty Mermaid diagram block"
        )
    kind, tok = _classify_header(hdr_info[1], hdr_info[0])
    return _RawBlock(block_index, start_line, tok, kind, tuple(body))


def _extract_blocks(text: str, source: str) -> list[_RawBlock]:
    blocks = [
        _parse_block(idx, fb.start_line, fb.lines)
        for idx, fb in enumerate(
            b
            for b in iter_fenced_blocks(text)
            if b.info.strip().split()[:1] == ["mermaid"]
        )
    ]
    if blocks:
        return blocks
    is_raw = source.lower().endswith((".mmd", ".mermaid"))
    if not is_raw:
        for line in text.splitlines():
            s = line.strip()
            if s and not s.startswith(("<!--", "%%", "---", "}%%")):
                is_raw = bool(
                    _FLOWCHART_RE.match(s)
                    or _STATECHART_RE.match(s)
                    or _ERD_RE.match(s)
                    or _CLASS_RE.match(s)
                    or _C4_CONTEXT_RE.match(s)
                    or s.split()[0].rstrip(";").lower() in _SKIPPED_HEADERS
                )
                break
    return (
        [_parse_block(0, 1, [(i + 1, ln) for i, ln in enumerate(text.splitlines())])]
        if is_raw
        else []
    )


def _scan_step(ch: str, st: list[int]) -> None:
    """Track [quoted, escaped, square, paren, curly] counts for depth-0 splitting."""
    if st[1]:
        st[1] = 0
    elif ch == "\\" and st[0]:
        st[1] = 1
    elif ch == '"':
        st[0] ^= 1
    elif not st[0]:
        for idx, (op, cl) in enumerate((("[", "]"), ("(", ")"), ("{", "}")), start=2):
            if ch == op:
                st[idx] += 1
            elif ch == cl and st[idx] > 0:
                st[idx] -= 1


def _consume_simple_edge(stmt: str, idx: int) -> tuple[str, str, int] | None:
    if (m := _EDGE_SIMPLE_RE.match(stmt[idx:])) is None:
        return None
    op, end = m.group(0), idx + len(m.group(0))
    if (
        (
            op[0] in "ox"
            and idx > 0
            and (stmt[idx - 1].isalnum() or stmt[idx - 1] == "_")
        )
        or (
            op[-1] in "ox"
            and end < len(stmt)
            and (stmt[end].isalnum() or stmt[end] == "_")
        )
        or (op[0] in "ox" and op[-1] == "-" and end < len(stmt) and stmt[end] == ">")
    ):
        return None
    ws = end + len(stmt[end:]) - len(stmt[end:].lstrip(" \t"))
    if ws < len(stmt) and stmt[ws] == "|" and (cp := stmt.find("|", ws + 1)) != -1:
        return op, unwrap_mermaid_label(stmt[ws + 1 : cp]), cp + 1
    return op, "", end


def _consume_text_edge(stmt: str, idx: int) -> tuple[str, str, int] | None:
    if (tm := _EDGE_TEXT_OPEN_RE.match(stmt[idx:])) is None:
        return None
    pref = tm.group(1)
    closes = {"--": ("-->", "---"), "-.": (".->", ".-")}.get(pref, ("==>", "==="))
    scan, in_q, esc, result = idx + len(pref), False, False, None
    while scan < len(stmt) and result is None:
        ch = stmt[scan]
        if esc:
            esc = False
        elif ch == "\\" and in_q:
            esc = True
        elif ch == '"':
            in_q = not in_q
        elif not in_q and (
            cl := next((c for c in closes if stmt.startswith(c, scan)), None)
        ):
            lbl = unwrap_mermaid_label(stmt[idx + len(pref) : scan])
            result = (pref + cl, lbl, scan + len(cl))
        scan += 1
    return result


def _split_top(text: str, sep: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    st = [0, 0, 0, 0, 0]
    for ch in text:
        if ch == sep and not (st[0] or st[2] or st[3] or st[4]):
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
            _scan_step(ch, st)
    parts.append("".join(buf))
    return parts


def _split_edge_chain(stmt: str) -> tuple[list[str], list[tuple[str, str, bool]]]:
    groups: list[str] = []
    edges: list[tuple[str, str, bool]] = []
    buf: list[str] = []
    st, idx = [0, 0, 0, 0, 0], 0
    while idx < len(stmt):
        at_top = not (st[0] or st[2] or st[3] or st[4])
        hit = (
            (_consume_simple_edge(stmt, idx) or _consume_text_edge(stmt, idx))
            if at_top
            else None
        )
        if hit is not None:
            op, lbl, nxt = hit
            if not (left := "".join(buf).strip()):
                raise InputError(
                    f"missing source node before edge operator {op!r} in {stmt!r}"
                )
            groups.append(left)
            edges.append(
                (
                    op,
                    lbl,
                    op in ("o--o", "x--x") or (op.startswith("<") and op.endswith(">")),
                )
            )
            buf, idx = [], nxt
            continue
        buf.append(stmt[idx])
        _scan_step(stmt[idx], st)
        idx += 1
    right = "".join(buf).strip()
    if edges and not right:
        raise InputError(f"missing target node after edge operator in {stmt!r}")
    if right:
        groups.append(right)
    return groups, edges


def _parse_node_expr(raw: str, ln: int) -> tuple[str, bool, str]:
    expr = raw.strip()
    while _CLASS_SUFFIX_RE.search(expr):
        expr = _CLASS_SUFFIX_RE.sub("", expr).strip()
    if not expr:
        raise InputError(f"line {ln}: empty node expression")
    if expr.startswith('"') and expr.endswith('"') and len(expr) >= 2:
        inner = unwrap_mermaid_label(expr)
        return inner, False, inner
    pos = next((i for i, c in enumerate(expr) if c in "[({>"), len(expr))
    if pos == len(expr):
        if _NODE_ID_RE.fullmatch(expr) is None:
            raise InputError(f"line {ln}: invalid node identifier {raw!r}")
        return expr, False, ""
    nid = expr[:pos].strip()
    if _NODE_ID_RE.fullmatch(nid) is None:
        raise InputError(f"line {ln}: invalid node identifier in {raw!r}")
    sp = expr[pos:].strip()
    for op, cl in _SHAPE_DELIMS:
        if sp.startswith(op) and sp.endswith(cl) and len(sp) >= len(op) + len(cl):
            lbl = unwrap_mermaid_label(sp[len(op) : len(sp) - len(cl)])
            return nid, (op, cl) == ("{", "}"), lbl
    raise InputError(f"line {ln}: malformed node shape syntax in {raw!r}")


def _add_flow_stmt(
    part: str,
    ln: int,
    sub_ids: set[str],
    nodes: dict[str, tuple[int, int | None, tuple[str, ...]]],
    edges: list[tuple[str, str, str, str, int]],
) -> None:
    if (sm := _SUBGRAPH_RE.match(part)) is not None:
        if (rest := (sm.group(1) or "").strip()) and (
            m := _NODE_ID_RE.match(rest.split("[", 1)[0].strip())
        ):
            sub_ids.add(m.group(0))
        return
    groups, ops = _split_edge_chain(part)
    parsed: list[list[str]] = []
    for grp in groups:
        g_ids: list[str] = []
        for ep in _split_top(grp, "&"):
            nid, is_diamond, lbl = _parse_node_expr(ep, ln)
            if not ops and nid in sub_ids and not is_diamond:
                continue
            prev = nodes.get(nid)
            prev_lbls = prev[2] if prev else ()
            new_lbls = (*prev_lbls, lbl) if lbl and lbl not in prev_lbls else prev_lbls
            nodes[nid] = (
                prev[0] if prev else ln,
                ln if is_diamond else (prev[1] if prev else None),
                new_lbls,
            )
            g_ids.append(nid)
        parsed.append(g_ids)
    for idx, (op, lbl, bidir) in enumerate(ops):
        for s in parsed[idx]:
            for t in parsed[idx + 1]:
                edges.append((s, t, lbl, op, ln))
                if bidir:
                    edges.append((t, s, lbl, op, ln))


def _parse_flowchart(
    block: _RawBlock,
) -> tuple[
    dict[str, tuple[int, int | None, tuple[str, ...]]],
    list[tuple[str, str, str, str, int]],
]:
    nodes: dict[str, tuple[int, int | None, tuple[str, ...]]] = {}
    edges: list[tuple[str, str, str, str, int]] = []
    sub_ids: set[str] = set()
    for ln, raw_line in block.body_lines:
        if cleaned := _strip_comment(raw_line).strip():
            for part in (p.strip() for p in _split_top(cleaned, ";") if p.strip()):
                if part.lower() != "end" and not _SKIP_STMT_RE.match(part):
                    _add_flow_stmt(part, ln, sub_ids, nodes, edges)
    return nodes, edges


def _bfs(starts: Iterable[str], adj: dict[str, list[str]]) -> set[str]:
    seen: set[str] = set()
    q: deque[str] = deque()
    for s in starts:
        if s not in seen:
            seen.add(s)
            q.append(s)
    while q:
        cur = q.popleft()
        for nxt in adj[cur]:
            if nxt not in seen:
                seen.add(nxt)
                q.append(nxt)
    return seen


def _cycle_path(comp: Sequence[str], adj: dict[str, list[str]]) -> list[str]:
    comp_set, start = set(comp), comp[0]
    if start in adj[start]:
        return [start, start]
    q: deque[str] = deque()
    parent: dict[str, str] = {}
    for nxt in adj[start]:
        if nxt in comp_set and nxt not in parent:
            parent[nxt] = start
            q.append(nxt)
    while q and (cur := q.popleft()) != start:
        for nxt in adj[cur]:
            if nxt in comp_set and nxt not in parent:
                parent[nxt] = cur
                q.append(nxt)
    path, walk = [start], parent.get(start, start)
    while walk != start:
        path.append(walk)
        walk = parent[walk]
    return [*reversed([*path, start])]


def _flowchart_cycle_findings(
    b_idx: int,
    nodes: dict[str, tuple[int, int | None, tuple[str, ...]]],
    adj: dict[str, list[str]],
    rev: dict[str, list[str]],
    entries: list[str],
) -> list[dict[str, object]]:
    findings, reachable, seen_scc = [], _bfs(entries, adj), set()
    for u in nodes:
        if u in seen_scc or u not in (fwd := _bfs(adj[u], adj)):
            continue
        bwd = _bfs(rev[u], rev)
        comp = [n for n in nodes if n in fwd and n in bwd]
        seen_scc.update(comp)
        path, ln = _cycle_path(comp, adj), min(nodes[v][0] for v in comp)
        if entries and comp[0] not in reachable:
            msg = f"cyclic component ({' -> '.join(path)}) is unreachable from any entry node"
            findings.append(
                _finding(
                    b_idx, ln, "unreachable_cycle", msg, {"nodes": comp, "path": path}
                )
            )
        elif not any(nxt not in set(comp) for m in comp for nxt in adj[m]):
            msg = f"trap cycle ({' -> '.join(path)}) has no outgoing exit edge"
            findings.append(
                _finding(b_idx, ln, "trap_cycle", msg, {"nodes": comp, "path": path})
            )
    return findings


def _flowchart_dependency_cycle_findings(
    b_idx: int,
    nodes: dict[str, tuple[int, int | None, tuple[str, ...]]],
    rev: dict[str, list[str]],
) -> list[dict[str, object]]:
    ts: graphlib.TopologicalSorter[str] = graphlib.TopologicalSorter()
    for n in nodes:
        ts.add(n, *rev[n])
    try:
        ts.prepare()
    except graphlib.CycleError as err:
        raw_cyc: list[str] = list(err.args[1])[:-1]
        idx_of = {n: i for i, n in enumerate(nodes)}
        pos = min(range(len(raw_cyc)), key=lambda i: idx_of[raw_cyc[i]])
        cyc = [*raw_cyc[pos:], *raw_cyc[:pos], raw_cyc[pos]]
        ln = min(nodes[v][0] for v in cyc[:-1])
        return [
            _finding(
                b_idx,
                ln,
                "dependency_cycle",
                f"dependency cycle detected: {' -> '.join(cyc)}",
                {"nodes": cyc[:-1], "path": cyc},
            )
        ]
    return []


def _lint_flowchart(
    b_idx: int,
    nodes: dict[str, tuple[int, int | None, tuple[str, ...]]],
    edges: list[tuple[str, str, str, str, int]],
    *,
    acyclic: bool,
    control_flow: bool = False,
) -> list[dict[str, object]]:
    adj: dict[str, list[str]] = {n: [] for n in nodes}
    rev: dict[str, list[str]] = {n: [] for n in nodes}
    outs: dict[str, list[tuple[str, str, str, str, int]]] = {n: [] for n in nodes}
    for e in edges:
        adj[e[0]].append(e[1])
        rev[e[1]].append(e[0])
        outs[e[0]].append(e)
    findings = [
        _finding(
            b_idx,
            nodes[n][0],
            "isolated_node",
            f"node '{n}' has no incoming or outgoing edges",
            {"node": n},
        )
        for n in nodes
        if not rev[n] and not adj[n]
    ]
    for nid, (_, d_ln, _) in nodes.items():
        if d_ln is None:
            continue
        if len(outs[nid]) < 2:
            msg = f"decision diamond '{nid}' has {len(outs[nid])} outgoing edge(s), expected at least 2"
            findings.append(
                _finding(
                    b_idx,
                    d_ln,
                    "diamond_underbranched",
                    msg,
                    {"node": nid, "outgoing_count": len(outs[nid])},
                )
            )
        for e in outs[nid]:
            if not e[2].strip():
                msg = f"outgoing edge '{e[0]} {e[3]} {e[1]}' from diamond '{nid}' has an empty label"
                findings.append(
                    _finding(
                        b_idx,
                        e[4],
                        "diamond_unlabeled_edge",
                        msg,
                        {"source": e[0], "target": e[1]},
                    )
                )
    if control_flow:
        entries = [n for n in nodes if not rev[n] and adj[n]]
        findings.extend(_flowchart_cycle_findings(b_idx, nodes, adj, rev, entries))
    if acyclic:
        findings.extend(_flowchart_dependency_cycle_findings(b_idx, nodes, rev))
    return findings


def _expand_braces(cleaned: str) -> list[str]:
    tokens, start, in_q = [], 0, False
    for idx, ch in enumerate(cleaned):
        if ch == '"' and (idx == 0 or cleaned[idx - 1] != "\\"):
            in_q = not in_q
        elif not in_q and ch == "{":
            tokens.append(cleaned[start : idx + 1].strip())
            start = idx + 1
        elif not in_q and ch == "}":
            if before := cleaned[start:idx].strip():
                tokens.append(before)
            tokens.append("}")
            start = idx + 1
    if tail := cleaned[start:].strip():
        tokens.append(tail)
    return [t for t in tokens if t]


def _parse_state_leaf(
    tok: str,
    ln: int,
    states: dict[str, int],
    trans: list[tuple[str, str, str, str, int]],
) -> None:
    cand = _CLASS_SUFFIX_RE.sub("", tok).strip()
    if (m := _STATE_TRANS_RE.match(cand)) is not None:
        src, dst, lbl = m.groups()
        for s in (src, dst):
            if s != "[*]":
                states.setdefault(s, ln)
        lbl_s = (lbl or "").strip()
        trans.append((src, dst, lbl_s, " ".join(lbl_s.lower().split()), ln))
    elif (m := _STATE_DESC_RE.match(cand)) is not None:
        states.setdefault(m.group(1), ln)
    elif _NODE_ID_RE.fullmatch(cand) is not None:
        states.setdefault(cand, ln)
    else:
        raise InputError(f"line {ln}: unrecognized stateDiagram statement {tok!r}")


def _parse_state_tok(
    tok: str,
    ln: int,
    regs: dict[
        str,
        tuple[
            str | None, dict[str, int], list[tuple[str, str, str, str, int]], list[str]
        ],
    ],
    stack: tuple[list[str], list[tuple[str, int]]],
) -> None:
    r_stack, f_stack = stack
    if tok == "--":
        if len(r_stack) <= 1:
            raise InputError(
                f"line {ln}: '--' concurrent divider outside composite state"
            )
        owner, idx = f_stack[-1]
        f_stack[-1] = (owner, idx + 1)
        p_id, rid = r_stack[-2], f"{r_stack[-2]}/{owner}#{idx + 1}"
        regs[rid] = (owner, {}, [], [])
        regs[p_id][3].append(rid)
        r_stack[-1] = rid
        return
    if tok == "}":
        if len(r_stack) <= 1:
            raise InputError(f"line {ln}: unexpected '}}' outside composite state")
        r_stack.pop()
        f_stack.pop()
        return
    states, trans = regs[r_stack[-1]][1], regs[r_stack[-1]][2]
    open_owner: str | None = None
    if (m := _STATE_ALIAS_RE.match(tok)) is not None:
        states.setdefault(m.group(2), ln)
        open_owner = m.group(2) if m.group(3) else None
    elif (m := _STATE_STEREO_RE.match(tok)) is not None:
        states.setdefault(m.group(1), ln)
    elif (m := _STATE_COMP_OPEN_RE.match(tok)) is not None:
        states.setdefault(m.group(1), ln)
        open_owner = m.group(1)
    else:
        _parse_state_leaf(tok, ln, states, trans)
    if open_owner is not None:
        p_id = r_stack[-1]
        rid = f"{p_id}/{open_owner}#{len(regs[p_id][3])}"
        regs[rid] = (open_owner, {}, [], [])
        regs[p_id][3].append(rid)
        r_stack.append(rid)
        f_stack.append((open_owner, 0))


def _parse_statechart(block: _RawBlock) -> dict[str, _StateRegion]:
    regs: dict[
        str,
        tuple[
            str | None, dict[str, int], list[tuple[str, str, str, str, int]], list[str]
        ],
    ] = {"top": (None, {}, [], [])}
    r_stack: list[str] = ["top"]
    f_stack: list[tuple[str, int]] = []
    in_note, note_ln = False, 0
    for ln, raw in block.body_lines:
        if not (line := _strip_comment(raw).strip()):
            continue
        if in_note:
            in_note = line.lower() != "end note"
        elif _STATE_NOTE_RE.match(line):
            in_note, note_ln = ":" not in line, ln
        elif not _SKIP_STMT_RE.match(line):
            for tok in _expand_braces(line):
                _parse_state_tok(tok, ln, regs, (r_stack, f_stack))
    if in_note:
        raise InputError(f"line {note_ln}: unclosed note block")
    if len(r_stack) > 1:
        raise InputError("unclosed composite state block '{'")
    return {
        rid: _StateRegion(rid, ow, st, tuple(tr), tuple(ch))
        for rid, (ow, st, tr, ch) in regs.items()
    }


def _region_termination(
    b_idx: int,
    reg: _StateRegion,
    regions: dict[str, _StateRegion],
    ctx: tuple[dict[str, list[str]], list[str], set[str], dict[str, bool]],
) -> list[dict[str, object]]:
    rev, terms, reach, clean_term = ctx
    rid = reg.region_id
    if not terms:
        clean_term[rid] = False
        return []
    child_map: dict[str, list[str]] = {}
    for cid in reg.child_region_ids:
        if (c := regions[cid]).owner_state and (c.states or c.transitions):
            child_map.setdefault(c.owner_state, []).append(cid)
    seeds = [
        *terms,
        *(
            s
            for s, cids in child_map.items()
            if all(clean_term.get(c, False) for c in cids)
        ),
    ]
    can_term = _bfs(seeds, rev)
    no_term = [
        _finding(
            b_idx,
            reg.states[s],
            "no_path_to_terminal",
            f"state '{s}' in region '{rid}' has no directed path to terminal '[*]'",
            {"region": rid, "state": s},
        )
        for s in reg.states
        if s in reach and s not in can_term
    ]
    clean_term[rid] = not no_term
    return no_term


def _lint_region(
    b_idx: int,
    reg: _StateRegion,
    regions: dict[str, _StateRegion],
    clean_term: dict[str, bool],
) -> list[dict[str, object]]:
    rid = reg.region_id
    if not reg.states and not reg.transitions:
        clean_term[rid] = False
        return []
    adj: dict[str, list[str]] = {s: [] for s in reg.states}
    rev: dict[str, list[str]] = {s: [] for s in reg.states}
    starts: list[str] = []
    terms: list[str] = []
    by_src_lbl: dict[tuple[str, str], list[tuple[str, str, int]]] = {}
    for src, dst, lbl, norm, ln in reg.transitions:
        if src == "[*]" and dst != "[*]":
            starts.append(dst)
        elif dst == "[*]" and src != "[*]":
            terms.append(src)
        elif src != "[*]" and dst != "[*]":
            adj[src].append(dst)
            rev[dst].append(src)
        if norm:
            by_src_lbl.setdefault((src, norm), []).append((dst, lbl, ln))
    reach = _bfs(starts, adj) if starts else set(reg.states)
    findings = [
        _finding(
            b_idx,
            reg.states[s],
            "unreachable_state",
            f"state '{s}' in region '{rid}' is not reachable from '[*]'",
            {"region": rid, "state": s},
        )
        for s in reg.states
        if s not in reach
    ]
    findings.extend(
        _region_termination(b_idx, reg, regions, (rev, terms, reach, clean_term))
    )
    for (src, norm), grp in by_src_lbl.items():
        if len(targets := list(dict.fromkeys(g[0] for g in grp))) > 1:
            msg = f"ambiguous transitions from '{src}' on label '{grp[0][1]}' to distinct targets {', '.join(targets)}"
            findings.append(
                _finding(
                    b_idx,
                    grp[1][2],
                    "ambiguous_transition",
                    msg,
                    {"region": rid, "source": src, "label": norm, "targets": targets},
                )
            )
    return findings


def _lint_statechart(
    b_idx: int, regions: dict[str, _StateRegion]
) -> list[dict[str, object]]:
    order: list[str] = []

    def post(rid: str) -> None:
        for c in regions[rid].child_region_ids:
            post(c)
        order.append(rid)

    post("top")
    clean_term: dict[str, bool] = {}
    return [
        f
        for rid in order
        for f in _lint_region(b_idx, regions[rid], regions, clean_term)
    ]


def _summary(blk: _RawBlock, status: str, n_cnt: int, e_cnt: int) -> dict[str, object]:
    return {
        "block_index": blk.block_index,
        "start_line": blk.start_line,
        "diagram_type": blk.diagram_header,
        "status": status,
        "node_count": n_cnt,
        "edge_count": e_cnt,
    }


@dataclass(frozen=True)
class _LintOpts:
    acyclic: bool = False
    control_flow: bool = False
    normalized_erd: bool = False


def _analyze_block(
    blk: _RawBlock, opts: _LintOpts
) -> tuple[dict[str, object], list[dict[str, object]]]:
    if blk.kind == "skipped":
        return _summary(blk, "skipped_diagram_type", 0, 0), []
    if blk.kind == "flowchart":
        nodes, edges = _parse_flowchart(blk)
        n_cnt, e_cnt = len(nodes), len(edges)
        findings = _lint_flowchart(
            blk.block_index,
            nodes,
            edges,
            acyclic=opts.acyclic,
            control_flow=opts.control_flow,
        )
    elif blk.kind == "erd":
        n_cnt, e_cnt, findings = _mm.lint_erd_block(
            blk.block_index, blk.body_lines, normalized_erd=opts.normalized_erd
        )
    elif blk.kind == "classdiagram":
        n_cnt, e_cnt, findings = _mm.lint_class_diagram_block(
            blk.block_index, blk.body_lines
        )
    elif blk.kind == "c4context":
        n_cnt, e_cnt, findings = _mm.lint_c4_context_block(
            blk.block_index, blk.body_lines
        )
    else:
        regs = _parse_statechart(blk)
        n_cnt = len({s for r in regs.values() for s in r.states})
        e_cnt = sum(len(r.transitions) for r in regs.values())
        findings = _lint_statechart(blk.block_index, regs)
    return _summary(blk, "checked", n_cnt, e_cnt), findings


def _analyze(
    source: str, block_index: int | None, *, opts: _LintOpts
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    if block_index is not None and block_index < 0:
        raise InputError(f"--block-index {block_index} must be >= 0")
    try:
        text = _io_read_source_text(source, max_bytes=MAX_BYTES)
    except IoError as error:
        raise InputError(str(error)) from error
    raw_blocks = _extract_blocks(text, source)
    if block_index is not None:
        if block_index >= len(raw_blocks):
            raise InputError(
                f"--block-index {block_index} is out of range (found {len(raw_blocks)} mermaid block(s))"
            )
        if raw_blocks[block_index].kind == "skipped":
            raise InputError(
                f"block {block_index} ({raw_blocks[block_index].diagram_header}) has unsupported diagram type"
            )
        raw_blocks = [raw_blocks[block_index]]
    summaries: list[dict[str, object]] = []
    findings: list[dict[str, object]] = []
    for blk in raw_blocks:
        summary, blk_findings = _analyze_block(blk, opts)
        summaries.append(summary)
        findings.extend(blk_findings)
    return summaries, findings


def _print_text_result(
    source: str,
    summaries: Sequence[dict[str, object]],
    findings: Sequence[dict[str, object]],
) -> None:
    if not summaries:
        print(f"PASS {source} (no mermaid blocks)")
    elif not findings:
        checked = sum(s["status"] == "checked" for s in summaries)
        print(f"PASS {source} ({checked} checked block(s))")
    else:
        for f in findings:
            ln = f["line"]
            print(
                f"{source}:{ln}: [{f['code']}] {f['message']}"
                if ln is not None
                else f"{source}: [{f['code']}] {f['message']}"
            )


def _emit_results(
    results: Sequence[tuple[str, list[dict[str, object]], list[dict[str, object]]]],
    *,
    as_json: bool,
) -> int:
    ok = all(not findings for _, _, findings in results)
    if as_json:
        if len(results) == 1:
            source, summaries, findings = results[0]
            payload: dict[str, object] = {
                "ok": ok,
                "path": source,
                "blocks": summaries,
                "findings": findings,
            }
        else:
            payload = {
                "ok": ok,
                "files": [
                    {
                        "path": source,
                        "ok": not findings,
                        "blocks": summaries,
                        "findings": findings,
                    }
                    for source, summaries, findings in results
                ],
            }
        print(json.dumps(payload, indent=2))
    else:
        for source, summaries, findings in results:
            _print_text_result(source, summaries, findings)
    return 0 if ok else 1


def _run_sources(
    sources: Sequence[str], block_index: int | None, *, opts: _LintOpts
) -> list[tuple[str, list[dict[str, object]], list[dict[str, object]]]]:
    if sources.count("-") > 1:
        raise InputError("stdin ('-') may only be passed once")
    if len(sources) > 1 and block_index is not None:
        raise InputError("--block-index requires a single PATH")
    return [
        (src, *_analyze(src, block_index if len(sources) == 1 else None, opts=opts))
        for src in sources
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sources",
        metavar="PATH",
        nargs="+",
        help="Markdown file(s), .mmd file(s), or '-' for stdin",
    )
    parser.add_argument(
        "--block-index", type=int, default=None, help="0-based Mermaid block index"
    )
    parser.add_argument(
        "--acyclic", action="store_true", help="fail if a flowchart contains any cycle"
    )
    parser.add_argument(
        "--control-flow",
        action="store_true",
        help="check flowchart blocks for control-flow trap_cycle and unreachable_cycle",
    )
    parser.add_argument(
        "--normalized-erd",
        action="store_true",
        help="enforce normalized 1:N ERD checks even on attribute-free ERDs",
    )
    parser.add_argument(
        "--json", dest="as_json", action="store_true", help="emit JSON report"
    )
    args = parser.parse_args(argv)
    opts = _LintOpts(
        acyclic=args.acyclic,
        control_flow=args.control_flow,
        normalized_erd=args.normalized_erd,
    )
    try:
        results = _run_sources(args.sources, args.block_index, opts=opts)
    except InputError as error:
        if args.as_json:
            err_payload: dict[str, object] = (
                {
                    "ok": False,
                    "path": args.sources[0],
                    "error": str(error),
                    "blocks": [],
                    "findings": [],
                }
                if len(args.sources) == 1
                else {"ok": False, "error": str(error), "files": []}
            )
            print(json.dumps(err_payload, indent=2))
        else:
            print(f"error: {error}", file=sys.stderr)
        return 2
    return _emit_results(results, as_json=args.as_json)


if __name__ == "__main__":
    raise SystemExit(main())
