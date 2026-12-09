#!/usr/bin/env python3
"""Deterministically lint Mermaid flowcharts, statecharts, and architectural constraints."""

from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
import errno
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any, Literal, TypeAlias


MAX_BYTES = 2 * 1024 * 1024

DiagramKind: TypeAlias = Literal["flowchart", "statechart", "skipped"]
BlockStatus: TypeAlias = Literal["checked", "skipped_diagram_type"]

_FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
_FENCE_CLOSE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
_PARENT_MAP_COMMENT_RE = re.compile(r"^<!--\s*parent-map\s*:(.*)$", re.DOTALL)
_CHECK_COMMENT_RE = re.compile(r"^<!--\s*check\s*:(.*)$", re.DOTALL)
_MEDIATE_BODY_RE = re.compile(r"^mediate\s+(\S+)\s*->\s*(\S+)\s+via\s+(\S+)$")

_FLOWCHART_HEADER_RE = re.compile(
    r"^(flowchart|flowchart-v2|flowchart-elk|graph)(?:\s+(TD|TB|LR|RL|BT))?\s*(?:;.*)?$",
    re.IGNORECASE,
)
_STATECHART_HEADER_RE = re.compile(
    r"^(stateDiagram-v2|stateDiagram)(?:\s+(TD|TB|LR|RL|BT))?\s*(?:;.*)?$",
    re.IGNORECASE,
)
_SKIPPED_DIAGRAM_HEADERS = frozenset(
    {
        "sequencediagram",
        "c4context",
        "c4container",
        "c4component",
        "c4dynamic",
        "c4deployment",
        "classdiagram",
        "classdiagram-v2",
        "timeline",
        "erdiagram",
        "gantt",
        "pie",
        "journey",
        "gitgraph",
        "mindmap",
        "quadrantchart",
        "requirementdiagram",
        "sankey-beta",
        "xychart-beta",
        "block-beta",
        "packet-beta",
        "kanban",
        "architecture-beta",
        "zenuml",
    }
)

_FLOW_DIRECTION_RE = re.compile(r"^direction\s+(?:TD|TB|LR|RL|BT)\s*$", re.IGNORECASE)
_FLOW_DIRECTIVE_RE = re.compile(
    r"^(?:style|classDef|class|click|linkStyle)\s+", re.IGNORECASE
)
_FLOW_SUBGRAPH_RE = re.compile(r"^subgraph(?:\s+(.*))?$", re.IGNORECASE)
_ACCESSIBILITY_RE = re.compile(r"^(?:accTitle\s*:|accDescr\s*(?::|\{))", re.IGNORECASE)

_FORK_LABEL_RE = re.compile(
    r"(?:<<\s*fork\s*>>|\b(?:fork|parallel\s+split)\b)", re.IGNORECASE
)
_JOIN_ALL_LABEL_RE = re.compile(r"\b(?:join\s*\(all\)|and\s+join\b)", re.IGNORECASE)

_SHAPE_DELIMITERS: tuple[tuple[str, str, str], ...] = (
    ("(((", ")))", "circle"),
    ("((", "))", "circle"),
    ("([", "])", "stadium"),
    ("[[", "]]", "subroutine"),
    ("[(", ")]", "db"),
    ("{{", "}}", "hexagon"),
    ("[/", "/]", "parallelogram"),
    ("[\\", "\\]", "parallelogram"),
    ("[/", "\\]", "trapezoid"),
    ("[\\", "/]", "trapezoid"),
    ("[", "]", "rect"),
    ("{", "}", "diamond"),
    ("(", ")", "round"),
    (">", "]", "asymmetric"),
)

_NODE_ID_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
_CLASS_SUFFIX_RE = re.compile(r":::[A-Za-z_][A-Za-z0-9_-]*$")

_EDGE_SIMPLE_RE = re.compile(
    r"^(?:"
    r"<-{2,}>|<-+\.-+>|<=+>|"
    r"-{2,}>|-{3,}|"
    r"-\.+\-+>|-\.+-|"
    r"={2,}>|={3,}|"
    r"~{3,}|"
    r"o-{2,}o|x-{2,}x|-{2,}o|-{2,}x|o-{2,}|x-{2,}"
    r")"
)
_EDGE_TEXT_OPEN_RE = re.compile(r"^(--|-\.|==)(?=\s)")

_STATE_ALIAS_RE = re.compile(
    r'^state\s+"((?:[^"\\]|\\.)*)"\s+as\s+([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*(\{)?\s*$'
)
_STATE_STEREOTYPE_RE = re.compile(
    r"^state\s+([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*<<(fork|join|choice)>>\s*$",
    re.IGNORECASE,
)
_STATE_COMPOSITE_OPEN_RE = re.compile(
    r"^state\s+([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*\{\s*$"
)
_STATE_TRANSITION_RE = re.compile(
    r"^(\[\*\]|[A-Za-z0-9_][A-Za-z0-9_.-]*)\s*-->\s*"
    r"(\[\*\]|[A-Za-z0-9_][A-Za-z0-9_.-]*)\s*(?::\s*(.*))?$"
)
_STATE_DESC_RE = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*:\s*(.*)$")
_STATE_NOTE_START_RE = re.compile(r"^note\s+(?:left|right)\s+of\s+", re.IGNORECASE)
_STATE_NOTE_FLOATING_RE = re.compile(r"^note\s+(?:left|right)(?:\s|$)", re.IGNORECASE)
_STATE_MISC_DIRECTIVE_RE = re.compile(
    r"^(?:hide\s+empty\s+description|scale\s+\d+)\s*$", re.IGNORECASE
)


class InputError(Exception):
    """Raised when input files, CLI flags, directives, or diagram headers are invalid."""


@dataclass(frozen=True)
class MediateRule:
    """Mandatory mediation constraint requiring paths from source to target pass via mediator."""

    source: str
    target: str
    mediator: str
    line: int | None = None


@dataclass(frozen=True)
class BlockDirectives:
    """Inline HTML directive comments attached to a Mermaid block."""

    parent_map: dict[str, str] | None = None
    parent_map_line: int | None = None
    acyclic: bool = False
    acyclic_line: int | None = None
    mediates: tuple[MediateRule, ...] = ()


@dataclass(frozen=True)
class RawMermaidBlock:
    """Extracted Mermaid block with header classification and line-mapped body lines."""

    block_index: int
    start_line: int
    header_line: int
    diagram_header: str
    kind: DiagramKind
    body_lines: tuple[tuple[int, str], ...]
    directives: BlockDirectives


@dataclass(frozen=True)
class FlowNode:
    """Parsed node in a Mermaid flowchart."""

    node_id: str
    label: str
    shape: str
    line: int
    shape_line: int


@dataclass(frozen=True)
class FlowEdge:
    """Parsed edge in a Mermaid flowchart."""

    source: str
    target: str
    label: str
    operator: str
    bidirectional: bool
    line: int


@dataclass(frozen=True)
class FlowchartGraph:
    """Parsed Mermaid flowchart graph."""

    block_index: int
    start_line: int
    diagram_header: str
    nodes: dict[str, FlowNode]
    edges: tuple[FlowEdge, ...]
    directives: BlockDirectives


@dataclass(frozen=True)
class StateNode:
    """Parsed state within a Mermaid statechart region."""

    state_id: str
    label: str
    kind: str
    line: int


@dataclass(frozen=True)
class StateTransition:
    """Parsed transition within a Mermaid statechart region."""

    source: str
    target: str
    label: str
    normalized_label: str
    line: int


@dataclass(frozen=True)
class StateRegion:
    """Single region of a Mermaid statechart (top-level or composite/concurrent sub-region)."""

    region_id: str
    owner_state: str | None
    states: dict[str, StateNode]
    transitions: tuple[StateTransition, ...]
    child_region_ids: tuple[str, ...]


@dataclass(frozen=True)
class StatechartDiagram:
    """Parsed Mermaid statechart containing one or more scoped regions."""

    block_index: int
    start_line: int
    diagram_header: str
    root_region_id: str
    regions: dict[str, StateRegion]
    directives: BlockDirectives


@dataclass(frozen=True)
class MermaidFinding:
    """Structural or architectural finding reported by check_mermaid."""

    block_index: int
    line: int | None
    code: str
    message: str
    witness: dict[str, Any] | None = None


@dataclass(frozen=True)
class BlockSummary:
    """Per-block summary included in JSON and text reports."""

    block_index: int
    start_line: int
    diagram_type: str
    status: BlockStatus
    node_count: int
    edge_count: int


@dataclass
class _PendingDirectives:
    parent_map: dict[str, str] | None = None
    parent_map_line: int | None = None
    acyclic: bool = False
    acyclic_line: int | None = None
    mediates: list[MediateRule] = field(default_factory=list)

    def has_any(self) -> bool:
        return self.parent_map is not None or self.acyclic or bool(self.mediates)

    def freeze(self) -> BlockDirectives:
        return BlockDirectives(
            parent_map=dict(self.parent_map) if self.parent_map is not None else None,
            parent_map_line=self.parent_map_line,
            acyclic=self.acyclic,
            acyclic_line=self.acyclic_line,
            mediates=tuple(self.mediates),
        )


def read_regular_text(path: Path) -> str:
    """Read UTF-8 text from a regular, non-symlink file within MAX_BYTES."""
    try:
        lstat_info = os.lstat(path)
    except OSError as error:
        raise InputError(f"cannot read {path}: {error}") from error
    if stat.S_ISLNK(lstat_info.st_mode):
        raise InputError(f"cannot read {path}: symlinks are not supported")
    if not stat.S_ISREG(lstat_info.st_mode):
        raise InputError(f"cannot read {path}: not a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise InputError(
                f"cannot read {path}: symlinks are not supported"
            ) from error
        raise InputError(f"cannot read {path}: {error}") from error
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise InputError(f"cannot read {path}: not a regular file")
        if st.st_size > MAX_BYTES:
            raise InputError(f"cannot read {path}: file exceeds {MAX_BYTES} bytes")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            data = stream.read(MAX_BYTES + 1)
    except OSError as error:
        raise InputError(f"cannot read {path}: {error}") from error
    finally:
        if fd >= 0:
            os.close(fd)
    if len(data) > MAX_BYTES:
        raise InputError(f"cannot read {path}: file exceeds {MAX_BYTES} bytes")
    try:
        return data.decode("utf-8")
    except UnicodeError as error:
        raise InputError(f"cannot decode UTF-8 in {path}: {error}") from error


def read_stdin_text() -> str:
    """Read UTF-8 text from standard input within MAX_BYTES."""
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is not None:
        data = buffer.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise InputError(f"cannot read stdin: input exceeds {MAX_BYTES} bytes")
        try:
            return bytes(data).decode("utf-8")
        except UnicodeError as error:
            raise InputError(f"cannot decode UTF-8 from stdin: {error}") from error
    text = sys.stdin.read(MAX_BYTES + 1)
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise InputError(f"cannot read stdin: input exceeds {MAX_BYTES} bytes")
    return text


def _read_source_text(source: str) -> str:
    if source == "-":
        return read_stdin_text()
    return read_regular_text(Path(source))


def parse_parent_map_spec(spec: str, *, allow_file: bool = True) -> dict[str, str]:
    """Parse a parent-map specification from JSON, file path, or Child=Parent pairs."""
    stripped = spec.strip()
    if not stripped:
        raise InputError("parent-map specification cannot be empty")

    if stripped.startswith("{"):
        return _parse_parent_map_json(stripped, source="parent-map")

    if allow_file and (
        stripped.endswith(".json")
        or (
            "=" not in stripped
            and (os.path.lexists(stripped) or "/" in stripped or "\\" in stripped)
        )
    ):
        raw_json = read_regular_text(Path(stripped))
        return _parse_parent_map_json(raw_json, source=stripped)

    entries = [part.strip() for part in re.split(r"[,\n;]+", stripped) if part.strip()]
    if not entries:
        raise InputError("parent-map specification cannot be empty")
    mapping: dict[str, str] = {}
    for entry in entries:
        if entry.count("=") != 1:
            raise InputError(
                f"invalid parent-map entry {entry!r}; expected Child=Parent"
            )
        child_raw, parent_raw = entry.split("=", 1)
        child = child_raw.strip()
        parent = parent_raw.strip()
        if not child or not parent:
            raise InputError(
                f"invalid parent-map entry {entry!r}; child and parent must be non-empty"
            )
        if child in mapping:
            raise InputError(f"duplicate child node {child!r} in parent-map")
        mapping[child] = parent
    return mapping


def _parse_parent_map_json(raw_json: str, *, source: str) -> dict[str, str]:
    try:
        loaded = json.loads(raw_json)
    except json.JSONDecodeError as error:
        raise InputError(f"invalid JSON in {source}: {error}") from error
    if not isinstance(loaded, dict):
        raise InputError(f"expected JSON object in {source}")
    if not loaded:
        raise InputError(f"parent-map in {source} cannot be empty")
    mapping: dict[str, str] = {}
    for key, val in loaded.items():
        if not isinstance(key, str) or not isinstance(val, str):
            raise InputError(
                f"parent-map entries in {source} must map string keys to string values"
            )
        child = key.strip()
        parent = val.strip()
        if not child or not parent:
            raise InputError(
                f"parent-map entries in {source} must have non-empty keys and values"
            )
        mapping[child] = parent
    return mapping


def parse_mediate_spec(spec: str, *, line: int | None = None) -> MediateRule:
    """Parse CLI `--must-mediate SRC:DST:MEDIATOR` specification."""
    parts = [part.strip() for part in spec.split(":")]
    if len(parts) != 3 or any(not part for part in parts):
        loc = f"line {line}: " if line is not None else ""
        raise InputError(
            f"{loc}invalid mediation spec {spec!r}; expected SRC:DST:MEDIATOR"
        )
    return MediateRule(source=parts[0], target=parts[1], mediator=parts[2], line=line)


def _apply_directive_comment(
    pending: _PendingDirectives,
    comment_text: str,
    line_no: int,
) -> bool:
    """Parse a directive HTML comment; return True if recognized as a Mermaid directive."""
    if "-->" not in comment_text:
        return False
    before_close, after_close = comment_text.split("-->", 1)
    before_stripped = before_close.strip()
    parent_match = _PARENT_MAP_COMMENT_RE.match(before_stripped)
    check_match = _CHECK_COMMENT_RE.match(before_stripped)
    if parent_match is None and check_match is None:
        return False

    if after_close.strip():
        raise InputError(
            f"line {line_no}: unexpected trailing text after Mermaid directive comment"
        )

    if parent_match is not None:
        body = parent_match.group(1).strip()
        if pending.parent_map is not None:
            raise InputError(
                f"line {line_no}: duplicate parent-map directive on the same block"
            )
        try:
            pending.parent_map = parse_parent_map_spec(body, allow_file=False)
        except InputError as error:
            raise InputError(f"line {line_no}: {error}") from error
        pending.parent_map_line = line_no
        return True

    assert check_match is not None
    body = check_match.group(1).strip()
    if not body:
        raise InputError(f"line {line_no}: empty check directive")
    clauses = [clause.strip() for clause in re.split(r"[;\n]+", body) if clause.strip()]
    if not clauses:
        raise InputError(f"line {line_no}: empty check directive")
    for clause in clauses:
        if clause.lower() == "acyclic":
            pending.acyclic = True
            pending.acyclic_line = line_no
            continue
        med_match = _MEDIATE_BODY_RE.match(clause)
        if med_match is not None:
            src, dst, med = med_match.groups()
            pending.mediates.append(
                MediateRule(source=src, target=dst, mediator=med, line=line_no)
            )
            continue
        raise InputError(
            f"line {line_no}: unsupported check directive {clause!r}; "
            "expected 'acyclic' or 'mediate SRC -> DST via MEDIATOR'"
        )
    return True


def _strip_mermaid_line_comment(line: str) -> str:
    """Remove `%%...` line comments outside double-quoted strings."""
    in_quote = False
    escaped = False
    idx = 0
    while idx < len(line):
        ch = line[idx]
        if escaped:
            escaped = False
            idx += 1
            continue
        if ch == "\\" and in_quote:
            escaped = True
            idx += 1
            continue
        if ch == '"':
            in_quote = not in_quote
            idx += 1
            continue
        if not in_quote and ch == "%" and idx + 1 < len(line) and line[idx + 1] == "%":
            return line[:idx]
        idx += 1
    return line


def _skip_leading_frontmatter(raw_lines: Sequence[tuple[int, str]]) -> int:
    idx = 0
    n = len(raw_lines)
    while idx < n and not raw_lines[idx][1].strip():
        idx += 1
    if idx < n and raw_lines[idx][1].strip() == "---":
        fm_start_line = raw_lines[idx][0]
        idx += 1
        while idx < n and raw_lines[idx][1].strip() != "---":
            idx += 1
        if idx >= n:
            raise InputError(
                f"line {fm_start_line}: unclosed YAML frontmatter in Mermaid block"
            )
        idx += 1
    return idx


def _find_diagram_header(
    raw_lines: Sequence[tuple[int, str]],
    start_idx: int,
    block_start_line: int,
) -> tuple[int, str, int]:
    idx = start_idx
    n = len(raw_lines)
    in_init = False
    while idx < n:
        line_no, raw_line = raw_lines[idx]
        stripped = raw_line.strip()
        if in_init or stripped.startswith("%%{"):
            search_from = 0 if in_init else 3
            end_init = stripped.find("}%%", search_from)
            if end_init == -1:
                in_init = True
                idx += 1
                continue
            in_init = False
            candidate = stripped[end_init + 3 :].strip()
        else:
            candidate = raw_line
        cleaned = _strip_mermaid_line_comment(candidate).strip()
        if cleaned:
            return line_no, cleaned, idx + 1
        idx += 1
    raise InputError(f"line {block_start_line}: empty Mermaid diagram block")


def _classify_header_kind(
    header_text: str, header_line_no: int
) -> tuple[DiagramKind, str]:
    if _FLOWCHART_HEADER_RE.match(header_text) is not None:
        return "flowchart", header_text.split()[0].rstrip(";")
    if _STATECHART_HEADER_RE.match(header_text) is not None:
        return "statechart", header_text.split()[0].rstrip(";")
    first_token = header_text.split()[0].rstrip(";")
    if first_token.lower() in _SKIPPED_DIAGRAM_HEADERS:
        return "skipped", first_token
    raise InputError(
        f"line {header_line_no}: unrecognized Mermaid diagram header {header_text!r}"
    )


def _strip_body_init_directives(
    body_slice: Sequence[tuple[int, str]],
) -> tuple[tuple[int, str], ...]:
    body_lines: list[tuple[int, str]] = []
    in_body_init = False
    for line_no, raw_line in body_slice:
        stripped = raw_line.strip()
        if in_body_init or stripped.startswith("%%{"):
            search_from = 0 if in_body_init else 3
            end_init = stripped.find("}%%", search_from)
            if end_init == -1:
                in_body_init = True
                continue
            in_body_init = False
            remainder = stripped[end_init + 3 :].strip()
            if remainder:
                body_lines.append((line_no, remainder))
            continue
        body_lines.append((line_no, raw_line))
    return tuple(body_lines)


def _classify_mermaid_block(
    block_index: int,
    start_line: int,
    raw_lines: Sequence[tuple[int, str]],
    directives: BlockDirectives,
) -> RawMermaidBlock:
    """Strip leading Mermaid init/frontmatter/comments and classify diagram header."""
    after_fm_idx = _skip_leading_frontmatter(raw_lines)
    header_line_no, header_text, body_start_idx = _find_diagram_header(
        raw_lines, after_fm_idx, start_line
    )
    kind, diagram_header = _classify_header_kind(header_text, header_line_no)
    body_lines = _strip_body_init_directives(raw_lines[body_start_idx:])
    return RawMermaidBlock(
        block_index=block_index,
        start_line=start_line,
        header_line=header_line_no,
        diagram_header=diagram_header,
        kind=kind,
        body_lines=body_lines,
        directives=directives,
    )


def _looks_like_raw_mermaid_stdin(text: str) -> bool:
    """Detect whether fence-less stdin text starts with a Mermaid diagram header."""
    lines = text.splitlines()
    idx = 0
    n = len(lines)
    in_init = False

    while idx < n:
        stripped = lines[idx].strip()
        if not stripped:
            idx += 1
            continue
        if stripped.startswith("<!--"):
            while idx < n and "-->" not in lines[idx]:
                idx += 1
            idx += 1
            continue
        if stripped == "---":
            idx += 1
            while idx < n and lines[idx].strip() != "---":
                idx += 1
            if idx >= n:
                return False
            idx += 1
            continue
        if in_init:
            end_init = stripped.find("}%%")
            if end_init != -1:
                in_init = False
                rem = _strip_mermaid_line_comment(stripped[end_init + 3 :]).strip()
                if rem:
                    return _is_known_mermaid_header(rem)
            idx += 1
            continue
        if stripped.startswith("%%{"):
            end_init = stripped.find("}%%", 3)
            if end_init == -1:
                in_init = True
                idx += 1
                continue
            rem = _strip_mermaid_line_comment(stripped[end_init + 3 :]).strip()
            if rem:
                return _is_known_mermaid_header(rem)
            idx += 1
            continue
        cleaned = _strip_mermaid_line_comment(lines[idx]).strip()
        if not cleaned:
            idx += 1
            continue
        return _is_known_mermaid_header(cleaned)
    return False


def _is_known_mermaid_header(header_text: str) -> bool:
    if _FLOWCHART_HEADER_RE.match(header_text) is not None:
        return True
    if _STATECHART_HEADER_RE.match(header_text) is not None:
        return True
    first_token = header_text.split()[0].rstrip(";").lower()
    return first_token in _SKIPPED_DIAGRAM_HEADERS


def _consume_directive_comment(
    lines: Sequence[str], start_idx: int, pending: _PendingDirectives
) -> tuple[int, _PendingDirectives]:
    comment_start_line = start_idx + 1
    first_stripped = lines[start_idx].strip()
    chunks = [first_stripped]
    end_pos = first_stripped.find("-->", 4)
    idx = start_idx
    while end_pos == -1:
        idx += 1
        if idx >= len(lines):
            joined = "\n".join(chunks).strip()
            if (
                _PARENT_MAP_COMMENT_RE.match(joined) is not None
                or _CHECK_COMMENT_RE.match(joined) is not None
            ):
                raise InputError(
                    f"line {comment_start_line}: unclosed Mermaid directive comment"
                )
            return idx + 1, _PendingDirectives()
        next_line = lines[idx]
        chunks.append(next_line)
        end_pos = next_line.find("-->")
    full_comment = "\n".join(chunks)
    recognized = _apply_directive_comment(pending, full_comment, comment_start_line)
    return idx + 1, (pending if recognized else _PendingDirectives())


def _extract_raw_mmd_block(text: str) -> list[RawMermaidBlock]:
    """Parse a raw `.mmd` input as block 0, preserving leading directives and comments."""
    lines = text.splitlines()
    n = len(lines)
    pending = _PendingDirectives()
    remaining: list[tuple[int, str]] = []
    idx = 0
    seen_non_header = False

    while idx < n:
        line = lines[idx]
        line_no = idx + 1
        stripped = line.strip()
        if not seen_non_header and stripped.startswith("<!--"):
            idx, pending = _consume_directive_comment(lines, idx, pending)
            continue

        if stripped and not stripped.startswith("%%"):
            seen_non_header = True
        remaining.append((line_no, line))
        idx += 1

    if not any(raw.strip() for _, raw in remaining):
        raise InputError("line 1: empty Mermaid file")

    return [_classify_mermaid_block(0, 1, remaining, pending.freeze())]


def _is_fence_close(line: str, fence_char: str, fence_len: int) -> bool:
    close_match = _FENCE_CLOSE_RE.match(line)
    return (
        close_match is not None
        and close_match.group(1)[0] == fence_char
        and len(close_match.group(1)) >= fence_len
    )


def _parse_fence_open(line: str) -> tuple[str, int, bool] | None:
    open_match = _FENCE_OPEN_RE.match(line)
    if open_match is None:
        return None
    run, rest = open_match.groups()
    if run[0] == "`" and "`" in rest:
        return None
    info_tokens = rest.strip().lower().split()
    return run[0], len(run), bool(info_tokens and info_tokens[0] == "mermaid")


def _extract_markdown_blocks(text: str) -> list[RawMermaidBlock]:
    lines = text.splitlines()
    n = len(lines)
    blocks: list[RawMermaidBlock] = []
    pending = _PendingDirectives()

    fence_char: str | None = None
    fence_len = 0
    in_mermaid_fence = False
    mermaid_start_line = 0
    mermaid_lines: list[tuple[int, str]] = []
    idx = 0

    while idx < n:
        line = lines[idx]
        line_no = idx + 1

        if fence_char is not None:
            if _is_fence_close(line, fence_char, fence_len):
                if in_mermaid_fence:
                    blocks.append(
                        _classify_mermaid_block(
                            len(blocks),
                            mermaid_start_line,
                            mermaid_lines,
                            pending.freeze(),
                        )
                    )
                    pending = _PendingDirectives()
                    mermaid_lines = []
                    in_mermaid_fence = False
                fence_char = None
                fence_len = 0
            elif in_mermaid_fence:
                mermaid_lines.append((line_no, line))
            idx += 1
            continue

        opened = _parse_fence_open(line)
        if opened is not None:
            fence_char, fence_len, in_mermaid_fence = opened
            if in_mermaid_fence:
                mermaid_start_line = line_no
                mermaid_lines = []
            else:
                pending = _PendingDirectives()
            idx += 1
            continue

        stripped = line.strip()
        if not stripped:
            idx += 1
            continue

        if stripped.startswith("<!--"):
            idx, pending = _consume_directive_comment(lines, idx, pending)
            continue

        pending = _PendingDirectives()
        idx += 1

    if fence_char is not None:
        kind_desc = "mermaid" if in_mermaid_fence else "code"
        raise InputError(f"unclosed {kind_desc} code fence")

    return blocks


def extract_blocks(text: str, *, source: str) -> list[RawMermaidBlock]:
    """Extract Mermaid blocks and inline directives from Markdown or raw `.mmd` text."""
    is_mmd_ext = source != "-" and Path(source).suffix.lower() in {".mmd", ".mermaid"}
    if is_mmd_ext:
        return _extract_raw_mmd_block(text)

    blocks = _extract_markdown_blocks(text)
    if not blocks and source == "-" and _looks_like_raw_mermaid_stdin(text):
        return _extract_raw_mmd_block(text)

    return blocks


@dataclass
class _DelimScanState:
    """Tracks quote, escape, and bracket depth while scanning Mermaid statements."""

    in_quote: bool = False
    escaped: bool = False
    round_d: int = 0
    square_d: int = 0
    curly_d: int = 0

    def at_top_level(self) -> bool:
        return (
            not self.in_quote
            and not self.escaped
            and self.round_d == 0
            and self.square_d == 0
            and self.curly_d == 0
        )

    def advance(self, ch: str) -> None:
        if self.escaped:
            self.escaped = False
            return
        if ch == "\\" and self.in_quote:
            self.escaped = True
            return
        if ch == '"':
            self.in_quote = not self.in_quote
            return
        if not self.in_quote:
            self._update_depth(ch)

    def _update_depth(self, ch: str) -> None:
        if ch == "(":
            self.round_d += 1
        elif ch == ")" and self.round_d > 0:
            self.round_d -= 1
        elif ch == "[":
            self.square_d += 1
        elif ch == "]" and self.square_d > 0:
            self.square_d -= 1
        elif ch == "{":
            self.curly_d += 1
        elif ch == "}" and self.curly_d > 0:
            self.curly_d -= 1


def _split_line_semicolons(cleaned: str) -> list[str]:
    result: list[str] = []
    buf: list[str] = []
    state = _DelimScanState()
    for ch in cleaned:
        if ch == ";" and state.at_top_level():
            stmt = "".join(buf).strip()
            if stmt:
                result.append(stmt)
            buf = []
            continue
        buf.append(ch)
        state.advance(ch)
    stmt = "".join(buf).strip()
    if stmt:
        result.append(stmt)
    return result


def _split_flowchart_statements(
    body_lines: Sequence[tuple[int, str]],
) -> list[tuple[int, str]]:
    """Split flowchart body into logical statements on newlines and top-level semicolons."""
    statements: list[tuple[int, str]] = []
    for line_no, raw_line in body_lines:
        cleaned = _strip_mermaid_line_comment(raw_line).strip()
        if not cleaned:
            continue
        for stmt in _split_line_semicolons(cleaned):
            statements.append((line_no, stmt))
    return statements


def _is_bidirectional_op(operator: str) -> bool:
    return operator.startswith("<") and operator.endswith(">")


def _try_consume_simple_edge(stmt: str, idx: int) -> tuple[str, str, int] | None:
    simple_match = _EDGE_SIMPLE_RE.match(stmt[idx:])
    if simple_match is None:
        return None
    op = simple_match.group(0)
    end = idx + len(op)
    # Guard `o`/`x` link ends so node IDs like `Foo-->Bar` or `A---orange` do not misfire.
    if (
        op[0] in ("o", "x")
        and idx > 0
        and (stmt[idx - 1].isalnum() or stmt[idx - 1] == "_")
    ):
        return None
    if (
        op[-1] in ("o", "x")
        and end < len(stmt)
        and (stmt[end].isalnum() or stmt[end] == "_")
    ):
        return None
    if op[0] in ("o", "x") and op[-1] == "-" and end < len(stmt) and stmt[end] == ">":
        return None
    ws_end = end
    while ws_end < len(stmt) and stmt[ws_end] in (" ", "\t"):
        ws_end += 1
    if ws_end < len(stmt) and stmt[ws_end] == "|":
        close_pipe = stmt.find("|", ws_end + 1)
        if close_pipe != -1:
            label = stmt[ws_end + 1 : close_pipe].strip()
            return op, label, close_pipe + 1
    return op, "", end


def _try_consume_text_edge(stmt: str, idx: int) -> tuple[str, str, int] | None:
    text_open = _EDGE_TEXT_OPEN_RE.match(stmt[idx:])
    if text_open is None:
        return None
    prefix = text_open.group(1)
    close_candidates = {
        "--": ("-->", "---"),
        "-.": (".->", ".-"),
    }.get(prefix, ("==>", "==="))

    scan = idx + len(prefix)
    in_quote = False
    escaped = False
    while scan < len(stmt):
        ch = stmt[scan]
        if escaped:
            escaped = False
            scan += 1
            continue
        if ch == "\\" and in_quote:
            escaped = True
            scan += 1
            continue
        if ch == '"':
            in_quote = not in_quote
            scan += 1
            continue
        if not in_quote:
            for closing in close_candidates:
                if stmt.startswith(closing, scan):
                    raw_label = stmt[idx + len(prefix) : scan].strip()
                    label = _unquote_label(raw_label)
                    return prefix + closing, label, scan + len(closing)
        scan += 1
    return None


def _try_consume_edge_operator(stmt: str, idx: int) -> tuple[str, str, int] | None:
    """Attempt to match a Mermaid flowchart edge operator (with optional label) at idx."""
    simple_hit = _try_consume_simple_edge(stmt, idx)
    if simple_hit is not None:
        return simple_hit
    return _try_consume_text_edge(stmt, idx)


def _split_edge_chain(
    stmt: str,
) -> tuple[list[str], list[tuple[str, str, bool]]]:
    """Split a flowchart statement at depth-0 edge operators into endpoint groups and edges."""
    groups: list[str] = []
    edges: list[tuple[str, str, bool]] = []
    buf: list[str] = []
    state = _DelimScanState()
    idx = 0

    while idx < len(stmt):
        ch = stmt[idx]
        if state.at_top_level():
            edge_hit = _try_consume_edge_operator(stmt, idx)
            if edge_hit is not None:
                op, label, next_idx = edge_hit
                left = "".join(buf).strip()
                if left:
                    groups.append(left)
                elif groups or not edges:
                    raise InputError(
                        f"missing source node before edge operator {op!r} in {stmt!r}"
                    )
                buf = []
                edges.append((op, label, _is_bidirectional_op(op)))
                idx = next_idx
                continue
        buf.append(ch)
        state.advance(ch)
        idx += 1

    tail = "".join(buf).strip()
    if edges and not tail:
        raise InputError(f"missing target node after edge operator in {stmt!r}")
    if tail:
        groups.append(tail)
    return groups, edges


def _split_ampersand_endpoints(group: str) -> list[str]:
    """Split a node endpoint group on top-level `&` outside brackets and quotes."""
    parts: list[str] = []
    buf: list[str] = []
    state = _DelimScanState()
    for ch in group:
        if ch == "&" and state.at_top_level():
            part = "".join(buf).strip()
            if not part:
                raise InputError(f"empty endpoint around '&' in {group!r}")
            parts.append(part)
            buf = []
            continue
        buf.append(ch)
        state.advance(ch)
    part = "".join(buf).strip()
    if not part:
        raise InputError(f"empty endpoint around '&' in {group!r}")
    parts.append(part)
    return parts


def _unquote_label(raw: str) -> str:
    text = raw.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        inner = text[1:-1]
        if inner.startswith("`") and inner.endswith("`") and len(inner) >= 2:
            return inner[1:-1].strip()
        return inner.strip()
    return text


def _classify_node_shape(
    bracket_shape: str | None, label: str, raw_expr: str
) -> str | None:
    if _JOIN_ALL_LABEL_RE.search(label) is not None:
        return "join_all"
    if _FORK_LABEL_RE.search(label) is not None or "<<fork>>" in raw_expr.lower():
        return "fork"
    return bracket_shape


def _parse_node_expr(raw_expr: str, line_no: int) -> tuple[str, str, str | None]:
    """Parse one Mermaid node expression into (node_id, label, shape_or_none)."""
    expr = raw_expr.strip()
    while _CLASS_SUFFIX_RE.search(expr) is not None:
        expr = _CLASS_SUFFIX_RE.sub("", expr).strip()

    if not expr:
        raise InputError(f"line {line_no}: empty node expression")

    if expr.startswith('"') and expr.endswith('"') and len(expr) >= 2:
        inner = expr[1:-1]
        return inner, inner, None

    delim_pos = len(expr)
    for idx, ch in enumerate(expr):
        if ch in ("[", "(", "{", ">", "@"):
            delim_pos = idx
            break

    if delim_pos == len(expr):
        if "<<fork>>" in expr.lower():
            base_id = re.sub(r"<<\s*fork\s*>>", "", expr, flags=re.IGNORECASE).strip()
            if _NODE_ID_RE.fullmatch(base_id) is None:
                raise InputError(
                    f"line {line_no}: invalid node identifier {raw_expr!r}"
                )
            return base_id, "fork", "fork"
        if _NODE_ID_RE.fullmatch(expr) is None:
            raise InputError(f"line {line_no}: invalid node identifier {raw_expr!r}")
        return expr, "", None

    node_id = expr[:delim_pos].strip()
    if _NODE_ID_RE.fullmatch(node_id) is None:
        raise InputError(f"line {line_no}: invalid node identifier in {raw_expr!r}")

    shape_part = expr[delim_pos:].strip()

    if shape_part.startswith("@{") and shape_part.endswith("}"):
        inner = shape_part[2:-1]
        label_m = re.search(r'\blabel\s*:\s*"((?:[^"\\]|\\.)*)"', inner)
        shape_m = re.search(r"\bshape\s*:\s*([A-Za-z0-9_-]+)", inner)
        label = label_m.group(1).strip() if label_m is not None else ""
        raw_shape = shape_m.group(1).lower() if shape_m is not None else "rect"
        mapped_shape = (
            "diamond"
            if raw_shape in {"diamond", "decision", "diam"}
            else ("fork" if raw_shape in {"fork", "join"} else raw_shape)
        )
        return node_id, label, _classify_node_shape(mapped_shape, label, raw_expr)

    for open_d, close_d, bracket_shape in _SHAPE_DELIMITERS:
        if shape_part.startswith(open_d) and shape_part.endswith(close_d):
            if len(shape_part) < len(open_d) + len(close_d):
                continue
            inner = shape_part[len(open_d) : len(shape_part) - len(close_d)]
            label = _unquote_label(inner)
            final_shape = _classify_node_shape(bracket_shape, label, raw_expr)
            return node_id, label, final_shape

    raise InputError(f"line {line_no}: malformed node shape syntax in {raw_expr!r}")


def _upsert_flow_node(
    nodes: dict[str, FlowNode],
    node_id: str,
    label: str,
    shape: str | None,
    line_no: int,
) -> None:
    existing = nodes.get(node_id)
    if existing is None:
        nodes[node_id] = FlowNode(
            node_id=node_id,
            label=label,
            shape=shape if shape is not None else "default",
            line=line_no,
            shape_line=line_no,
        )
        return

    updated_label = existing.label if existing.label else label
    if shape is not None and existing.shape == "default":
        updated_shape = shape
        updated_shape_line = line_no
    elif shape in {"fork", "join_all"} and existing.shape not in {"fork", "join_all"}:
        updated_shape = shape
        updated_shape_line = line_no
    else:
        updated_shape = existing.shape
        updated_shape_line = existing.shape_line

    if (
        updated_label != existing.label
        or updated_shape != existing.shape
        or updated_shape_line != existing.shape_line
    ):
        nodes[node_id] = FlowNode(
            node_id=node_id,
            label=updated_label,
            shape=updated_shape,
            line=existing.line,
            shape_line=updated_shape_line,
        )


def _register_subgraph_id(rest: str, subgraph_ids: set[str]) -> None:
    if not rest:
        return
    bracket_idx = rest.find("[")
    candidate = rest[:bracket_idx].strip() if bracket_idx != -1 else rest
    if _NODE_ID_RE.fullmatch(candidate) is not None:
        subgraph_ids.add(candidate)


def _upsert_endpoint_group(
    nodes: dict[str, FlowNode],
    group: str,
    line_no: int,
    *,
    skip_ids: set[str] | None = None,
) -> list[str]:
    ids: list[str] = []
    for endpoint in _split_ampersand_endpoints(group):
        node_id, label, shape = _parse_node_expr(endpoint, line_no)
        if skip_ids is not None and node_id in skip_ids and shape is None and not label:
            continue
        _upsert_flow_node(nodes, node_id, label, shape, line_no)
        ids.append(node_id)
    return ids


def _append_chain_edges(
    edges: list[FlowEdge],
    parsed_groups: Sequence[Sequence[str]],
    chain_ops: Sequence[tuple[str, str, bool]],
    line_no: int,
) -> None:
    for idx, (op, label, bidirectional) in enumerate(chain_ops):
        srcs = parsed_groups[idx]
        dsts = parsed_groups[idx + 1]
        for src in srcs:
            for dst in dsts:
                edges.append(
                    FlowEdge(
                        source=src,
                        target=dst,
                        label=label,
                        operator=op,
                        bidirectional=bidirectional,
                        line=line_no,
                    )
                )
                if bidirectional:
                    edges.append(
                        FlowEdge(
                            source=dst,
                            target=src,
                            label=label,
                            operator=op,
                            bidirectional=True,
                            line=line_no,
                        )
                    )


def parse_flowchart(block: RawMermaidBlock) -> FlowchartGraph:
    """Parse a Mermaid flowchart/graph block into nodes and directed edges."""
    if block.kind != "flowchart":
        raise InputError(
            f"block {block.block_index} is {block.diagram_header}, not a flowchart"
        )

    nodes: dict[str, FlowNode] = {}
    edges: list[FlowEdge] = []
    subgraph_depth = 0
    subgraph_ids: set[str] = set()

    for line_no, stmt in _split_flowchart_statements(block.body_lines):
        if stmt.lower() == "end":
            if subgraph_depth > 0:
                subgraph_depth -= 1
            continue

        sub_match = _FLOW_SUBGRAPH_RE.match(stmt)
        if sub_match is not None:
            subgraph_depth += 1
            _register_subgraph_id((sub_match.group(1) or "").strip(), subgraph_ids)
            continue

        if (
            _FLOW_DIRECTION_RE.match(stmt) is not None
            or _FLOW_DIRECTIVE_RE.match(stmt) is not None
            or _ACCESSIBILITY_RE.match(stmt) is not None
        ):
            continue

        groups, chain_ops = _split_edge_chain(stmt)
        if not chain_ops:
            _upsert_endpoint_group(nodes, groups[0], line_no, skip_ids=subgraph_ids)
            continue

        parsed_groups = [
            _upsert_endpoint_group(nodes, group, line_no) for group in groups
        ]
        _append_chain_edges(edges, parsed_groups, chain_ops, line_no)

    return FlowchartGraph(
        block_index=block.block_index,
        start_line=block.start_line,
        diagram_header=block.diagram_header,
        nodes=nodes,
        edges=tuple(edges),
        directives=block.directives,
    )


def _tarjan_scc(
    nodes: Sequence[str],
    adj: dict[str, list[str]],
) -> list[list[str]]:
    """Compute strongly connected components deterministically via iterative-safe Tarjan."""
    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    sccs: list[list[str]] = []

    for start in nodes:
        if start in indices:
            continue
        call_stack: list[tuple[str, int]] = [(start, 0)]
        indices[start] = index_counter
        lowlink[start] = index_counter
        index_counter += 1
        stack.append(start)
        on_stack.add(start)

        while call_stack:
            v, edge_i = call_stack[-1]
            neighbors = adj[v]
            if edge_i < len(neighbors):
                call_stack[-1] = (v, edge_i + 1)
                w = neighbors[edge_i]
                if w not in indices:
                    indices[w] = index_counter
                    lowlink[w] = index_counter
                    index_counter += 1
                    stack.append(w)
                    on_stack.add(w)
                    call_stack.append((w, 0))
                elif w in on_stack:
                    if indices[w] < lowlink[v]:
                        lowlink[v] = indices[w]
            else:
                call_stack.pop()
                if call_stack:
                    parent = call_stack[-1][0]
                    if lowlink[v] < lowlink[parent]:
                        lowlink[parent] = lowlink[v]
                if lowlink[v] == indices[v]:
                    component: list[str] = []
                    while True:
                        member = stack.pop()
                        on_stack.remove(member)
                        component.append(member)
                        if member == v:
                            break
                    component.reverse()
                    sccs.append(component)

    return sccs


def _extract_cycle_witness(
    scc: Sequence[str],
    adj: dict[str, list[str]],
) -> list[str]:
    """Return a short elementary cycle path `[v, ..., v]` inside a cyclic SCC."""
    start = scc[0]
    scc_set = set(scc)
    if start in adj[start]:
        return [start, start]

    parent: dict[str, str] = {}
    queue: deque[str] = deque()
    for nxt in adj[start]:
        if nxt in scc_set:
            if nxt == start:
                return [start, start]
            if nxt not in parent:
                parent[nxt] = start
                queue.append(nxt)

    while queue:
        curr = queue.popleft()
        for nxt in adj[curr]:
            if nxt not in scc_set:
                continue
            if nxt == start:
                path = [start]
                trace: list[str] = [curr]
                cursor = curr
                while cursor != start:
                    cursor = parent[cursor]
                    if cursor != start:
                        trace.append(cursor)
                trace.reverse()
                path.extend(trace)
                path.append(start)
                return path
            if nxt not in parent:
                parent[nxt] = curr
                queue.append(nxt)
    return list(scc)


def _backward_ancestors_without_forks(
    start_node: str,
    join_node: str,
    nodes: dict[str, FlowNode],
    rev_adj: dict[str, list[str]],
) -> set[str]:
    """Collect ancestors reachable backward from start_node without crossing any fork node."""
    visited: set[str] = {start_node}
    queue: deque[str] = deque([start_node])
    while queue:
        curr = queue.popleft()
        if nodes[curr].shape == "fork":
            continue
        for pred in rev_adj[curr]:
            if pred == join_node or pred in visited:
                continue
            if nodes[pred].shape == "fork":
                continue
            visited.add(pred)
            queue.append(pred)
    return visited


def _nearest_common_ancestors(
    common: set[str],
    adj: dict[str, list[str]],
) -> list[str]:
    """Return minimal (nearest) common ancestors in the subgraph induced by `common`."""
    if not common:
        return []
    ordered = sorted(common)
    sub_adj = {v: [w for w in adj[v] if w in common] for v in ordered}
    sccs = _tarjan_scc(ordered, sub_adj)
    node_to_scc: dict[str, int] = {}
    for idx, comp in enumerate(sccs):
        for v in comp:
            node_to_scc[v] = idx

    has_downstream_scc: set[int] = set()
    for v in ordered:
        src_scc = node_to_scc[v]
        for w in sub_adj[v]:
            dst_scc = node_to_scc[w]
            if dst_scc != src_scc:
                has_downstream_scc.add(src_scc)
                break

    nearest: list[str] = []
    for idx, comp in enumerate(sccs):
        if idx not in has_downstream_scc:
            nearest.extend(comp)
    return nearest


def _check_isolated_nodes(
    graph: FlowchartGraph,
    node_ids: Sequence[str],
    in_deg: dict[str, int],
    out_deg: dict[str, int],
) -> list[MermaidFinding]:
    if len(graph.edges) < 1 and len(node_ids) < 2:
        return []
    findings: list[MermaidFinding] = []
    for nid in node_ids:
        if in_deg[nid] == 0 and out_deg[nid] == 0:
            node = graph.nodes[nid]
            findings.append(
                MermaidFinding(
                    block_index=graph.block_index,
                    line=node.line,
                    code="isolated_node",
                    message=f"isolated node '{nid}' has no incoming or outgoing edges",
                    witness={"node": nid},
                )
            )
    return findings


def _check_flowchart_diamonds(
    graph: FlowchartGraph,
    node_ids: Sequence[str],
    outgoing_edges: dict[str, list[FlowEdge]],
) -> list[MermaidFinding]:
    findings: list[MermaidFinding] = []
    for nid in node_ids:
        node = graph.nodes[nid]
        if node.shape != "diamond":
            continue
        outs = outgoing_edges[nid]
        if len(outs) < 2:
            findings.append(
                MermaidFinding(
                    block_index=graph.block_index,
                    line=node.shape_line,
                    code="diamond_underbranched",
                    message=(
                        f"decision diamond '{nid}' has {len(outs)} outgoing "
                        f"edge(s), expected at least 2"
                    ),
                    witness={"node": nid, "outgoing_count": len(outs)},
                )
            )
        for edge in outs:
            if not edge.label.strip():
                findings.append(
                    MermaidFinding(
                        block_index=graph.block_index,
                        line=edge.line,
                        code="diamond_unlabeled_edge",
                        message=(
                            f"outgoing edge '{edge.source} {edge.operator} "
                            f"{edge.target}' from diamond '{nid}' has an empty label"
                        ),
                        witness={"source": edge.source, "target": edge.target},
                    )
                )
    return findings


def _check_flowchart_cycles(
    graph: FlowchartGraph,
    node_ids: Sequence[str],
    adj: dict[str, list[str]],
    in_deg: dict[str, int],
    out_deg: dict[str, int],
) -> list[MermaidFinding]:
    entry_nodes = [nid for nid in node_ids if in_deg[nid] == 0 and out_deg[nid] > 0]
    reachable_from_entries: set[str] = set(entry_nodes)
    if entry_nodes:
        queue: deque[str] = deque(entry_nodes)
        while queue:
            curr = queue.popleft()
            for nxt in adj[curr]:
                if nxt not in reachable_from_entries:
                    reachable_from_entries.add(nxt)
                    queue.append(nxt)

    findings: list[MermaidFinding] = []
    for comp in _tarjan_scc(node_ids, adj):
        comp_set = set(comp)
        is_cyclic = len(comp) > 1 or (comp[0] in adj[comp[0]])
        if not is_cyclic:
            continue

        cycle_path = _extract_cycle_witness(comp, adj)
        first_line = min(graph.nodes[v].line for v in comp)

        if entry_nodes and comp[0] not in reachable_from_entries:
            findings.append(
                MermaidFinding(
                    block_index=graph.block_index,
                    line=first_line,
                    code="unreachable_cycle",
                    message=(
                        f"cyclic component ({' -> '.join(cycle_path)}) is "
                        "unreachable from any entry node"
                    ),
                    witness={"nodes": list(comp), "path": cycle_path},
                )
            )
            continue

        has_exit = any(nxt not in comp_set for member in comp for nxt in adj[member])
        if not has_exit:
            findings.append(
                MermaidFinding(
                    block_index=graph.block_index,
                    line=first_line,
                    code="trap_cycle",
                    message=(
                        f"trap cycle ({' -> '.join(cycle_path)}) has no "
                        "outgoing exit edge"
                    ),
                    witness={"nodes": list(comp), "path": cycle_path},
                )
            )
    return findings


def _find_xor_findings_for_join(
    graph: FlowchartGraph,
    join_node: FlowNode,
    preds: Sequence[str],
    adj: dict[str, list[str]],
    rev_adj: dict[str, list[str]],
) -> list[MermaidFinding]:
    nid = join_node.node_id
    branch_ancestors = [
        _backward_ancestors_without_forks(pred, nid, graph.nodes, rev_adj)
        for pred in preds
    ]
    findings: list[MermaidFinding] = []
    reported_splits: set[str] = set()
    for i in range(len(branch_ancestors)):
        for j in range(i + 1, len(branch_ancestors)):
            common = branch_ancestors[i] & branch_ancestors[j]
            if not common:
                continue
            for split_id in _nearest_common_ancestors(common, adj):
                if (
                    split_id in reported_splits
                    or graph.nodes[split_id].shape != "diamond"
                ):
                    continue
                reported_splits.add(split_id)
                findings.append(
                    MermaidFinding(
                        block_index=graph.block_index,
                        line=join_node.shape_line,
                        code="xor_to_and_join",
                        message=(
                            f"AND-join node '{nid}' merges branches from "
                            f"XOR diamond '{split_id}' without an intervening fork"
                        ),
                        witness={
                            "join_node": nid,
                            "split_node": split_id,
                            "branches": [preds[i], preds[j]],
                        },
                    )
                )
    return findings


def _check_xor_to_and_joins(
    graph: FlowchartGraph,
    node_ids: Sequence[str],
    adj: dict[str, list[str]],
    rev_adj: dict[str, list[str]],
) -> list[MermaidFinding]:
    findings: list[MermaidFinding] = []
    for nid in node_ids:
        node = graph.nodes[nid]
        if node.shape != "join_all":
            continue
        preds = [edge.source for edge in graph.edges if edge.target == nid]
        if len(preds) < 2:
            continue
        findings.extend(_find_xor_findings_for_join(graph, node, preds, adj, rev_adj))
    return findings


def lint_flowchart(graph: FlowchartGraph) -> list[MermaidFinding]:
    """Run structural checks on one parsed Mermaid flowchart."""
    node_ids = list(graph.nodes.keys())
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    rev_adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    outgoing_edges: dict[str, list[FlowEdge]] = {nid: [] for nid in node_ids}
    in_deg: dict[str, int] = {nid: 0 for nid in node_ids}
    out_deg: dict[str, int] = {nid: 0 for nid in node_ids}

    for edge in graph.edges:
        adj[edge.source].append(edge.target)
        rev_adj[edge.target].append(edge.source)
        outgoing_edges[edge.source].append(edge)
        out_deg[edge.source] += 1
        in_deg[edge.target] += 1

    findings: list[MermaidFinding] = []
    findings.extend(_check_isolated_nodes(graph, node_ids, in_deg, out_deg))
    findings.extend(_check_flowchart_diamonds(graph, node_ids, outgoing_edges))
    findings.extend(_check_flowchart_cycles(graph, node_ids, adj, in_deg, out_deg))
    findings.extend(_check_xor_to_and_joins(graph, node_ids, adj, rev_adj))
    return findings


def _upsert_state(
    states: dict[str, StateNode],
    state_id: str,
    label: str,
    kind: str,
    line_no: int,
) -> None:
    if state_id == "[*]":
        return
    existing = states.get(state_id)
    if existing is None:
        states[state_id] = StateNode(
            state_id=state_id,
            label=label,
            kind=kind,
            line=line_no,
        )
        return
    updated_label = existing.label if existing.label else label
    updated_kind = (
        kind if existing.kind == "state" and kind != "state" else existing.kind
    )
    if updated_label != existing.label or updated_kind != existing.kind:
        states[state_id] = StateNode(
            state_id=state_id,
            label=updated_label,
            kind=updated_kind,
            line=existing.line,
        )


def _strip_state_class_suffix(text: str) -> str:
    return re.sub(r":::[A-Za-z_][A-Za-z0-9_-]*", "", text).strip()


def _find_unquoted_char(text: str, target: str) -> int:
    in_quote = False
    escaped = False
    for idx, ch in enumerate(text):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_quote:
            escaped = True
            continue
        if ch == '"':
            in_quote = not in_quote
            continue
        if not in_quote and ch == target:
            return idx
    return -1


def _expand_statechart_braces(cleaned: str) -> list[str]:
    """Split single-line `state Id { ... }` constructs into brace-delimited sub-statements."""
    if not cleaned:
        return []
    if cleaned.startswith("state "):
        brace_idx = _find_unquoted_char(cleaned, "{")
        if brace_idx != -1:
            head = cleaned[: brace_idx + 1].strip()
            tail = cleaned[brace_idx + 1 :].strip()
            parts = [head]
            if tail:
                parts.extend(_expand_statechart_braces(tail))
            return parts
    if cleaned.endswith("}") and cleaned != "}" and ":" not in cleaned:
        prefix = cleaned[:-1].strip()
        parts = _expand_statechart_braces(prefix) if prefix else []
        parts.append("}")
        return parts
    return [cleaned]


@dataclass
class _MutableStateRegion:
    """Mutable builder for a single statechart region during parsing."""

    region_id: str
    owner_state: str | None
    states: dict[str, StateNode] = field(default_factory=dict)
    transitions: list[StateTransition] = field(default_factory=list)
    child_region_ids: list[str] = field(default_factory=list)


def _open_composite_region(
    state_id: str,
    curr_region: _MutableStateRegion,
    regions: dict[str, _MutableStateRegion],
    region_stack: list[str],
    composite_frame_stack: list[tuple[str, int]],
) -> None:
    child_id = state_id
    suffix = 2
    while child_id in regions:
        child_id = f"{state_id}#{suffix}"
        suffix += 1
    regions[child_id] = _MutableStateRegion(region_id=child_id, owner_state=state_id)
    curr_region.child_region_ids.append(child_id)
    region_stack.append(child_id)
    composite_frame_stack.append((state_id, 1))


def _open_concurrent_region(
    line_no: int,
    regions: dict[str, _MutableStateRegion],
    region_stack: list[str],
    composite_frame_stack: list[tuple[str, int]],
) -> None:
    if not composite_frame_stack:
        raise InputError(
            f"line {line_no}: concurrent separator '--' outside composite state"
        )
    owner_state, count = composite_frame_stack[-1]
    next_count = count + 1
    composite_frame_stack[-1] = (owner_state, next_count)
    new_region_id = f"{owner_state}#{next_count}"
    while new_region_id in regions:
        next_count += 1
        new_region_id = f"{owner_state}#{next_count}"
    regions[new_region_id] = _MutableStateRegion(
        region_id=new_region_id, owner_state=owner_state
    )
    parent_region_id = region_stack[-2]
    regions[parent_region_id].child_region_ids.append(new_region_id)
    region_stack[-1] = new_region_id


def _process_statechart_token(
    cleaned: str,
    line_no: int,
    regions: dict[str, _MutableStateRegion],
    region_stack: list[str],
    composite_frame_stack: list[tuple[str, int]],
) -> None:
    if cleaned == "--":
        _open_concurrent_region(line_no, regions, region_stack, composite_frame_stack)
        return
    if cleaned == "}":
        if len(region_stack) <= 1:
            raise InputError(f"line {line_no}: unexpected '}}' outside composite state")
        region_stack.pop()
        composite_frame_stack.pop()
        return

    curr_region = regions[region_stack[-1]]
    alias_m = _STATE_ALIAS_RE.match(cleaned)
    if alias_m is not None:
        raw_label, state_id, opens_brace = alias_m.groups()
        is_composite = opens_brace is not None
        _upsert_state(
            curr_region.states,
            state_id,
            raw_label.strip(),
            "composite" if is_composite else "state",
            line_no,
        )
        if is_composite:
            _open_composite_region(
                state_id, curr_region, regions, region_stack, composite_frame_stack
            )
        return

    stereo_m = _STATE_STEREOTYPE_RE.match(cleaned)
    if stereo_m is not None:
        state_id, stereotype = stereo_m.groups()
        _upsert_state(curr_region.states, state_id, "", stereotype.lower(), line_no)
        return

    comp_m = _STATE_COMPOSITE_OPEN_RE.match(cleaned)
    if comp_m is not None:
        state_id = comp_m.group(1)
        _upsert_state(curr_region.states, state_id, "", "composite", line_no)
        _open_composite_region(
            state_id, curr_region, regions, region_stack, composite_frame_stack
        )
        return

    trans_candidate = _strip_state_class_suffix(cleaned)
    trans_m = _STATE_TRANSITION_RE.match(trans_candidate)
    if trans_m is not None:
        src, dst, raw_label = trans_m.groups()
        label = (raw_label or "").strip()
        norm_label = " ".join(label.lower().split())
        _upsert_state(curr_region.states, src, "", "state", line_no)
        _upsert_state(curr_region.states, dst, "", "state", line_no)
        curr_region.transitions.append(
            StateTransition(
                source=src,
                target=dst,
                label=label,
                normalized_label=norm_label,
                line=line_no,
            )
        )
        return

    desc_m = _STATE_DESC_RE.match(trans_candidate)
    if desc_m is not None:
        state_id, desc = desc_m.groups()
        _upsert_state(curr_region.states, state_id, desc.strip(), "state", line_no)
        return

    if _NODE_ID_RE.fullmatch(trans_candidate) is not None:
        _upsert_state(curr_region.states, trans_candidate, "", "state", line_no)
        return

    raise InputError(f"line {line_no}: unrecognized stateDiagram statement {cleaned!r}")


def parse_statechart(block: RawMermaidBlock) -> StatechartDiagram:
    """Parse a Mermaid stateDiagram / stateDiagram-v2 block into scoped regions."""
    if block.kind != "statechart":
        raise InputError(
            f"block {block.block_index} is {block.diagram_header}, not a statechart"
        )

    root_id = "top"
    regions: dict[str, _MutableStateRegion] = {
        root_id: _MutableStateRegion(region_id=root_id, owner_state=None)
    }
    region_stack: list[str] = [root_id]
    composite_frame_stack: list[tuple[str, int]] = []
    in_note = False
    note_start_line = 0

    for line_no, raw_line in block.body_lines:
        cleaned_line = _strip_mermaid_line_comment(raw_line).strip()
        if not cleaned_line:
            continue

        if in_note:
            if cleaned_line.lower() == "end note":
                in_note = False
            continue

        if (
            _STATE_NOTE_START_RE.match(cleaned_line) is not None
            or _STATE_NOTE_FLOATING_RE.match(cleaned_line) is not None
        ):
            if ":" not in cleaned_line:
                in_note = True
                note_start_line = line_no
            continue

        if (
            _FLOW_DIRECTION_RE.match(cleaned_line) is not None
            or _FLOW_DIRECTIVE_RE.match(cleaned_line) is not None
            or _ACCESSIBILITY_RE.match(cleaned_line) is not None
            or _STATE_MISC_DIRECTIVE_RE.match(cleaned_line) is not None
        ):
            continue

        for cleaned in _expand_statechart_braces(cleaned_line):
            _process_statechart_token(
                cleaned, line_no, regions, region_stack, composite_frame_stack
            )

    if in_note:
        raise InputError(f"line {note_start_line}: unclosed note block")
    if len(region_stack) > 1:
        raise InputError("unclosed composite state block '{'")

    frozen_regions = {
        rid: StateRegion(
            region_id=r.region_id,
            owner_state=r.owner_state,
            states=r.states,
            transitions=tuple(r.transitions),
            child_region_ids=tuple(r.child_region_ids),
        )
        for rid, r in regions.items()
    }
    return StatechartDiagram(
        block_index=block.block_index,
        start_line=block.start_line,
        diagram_header=block.diagram_header,
        root_region_id=root_id,
        regions=frozen_regions,
        directives=block.directives,
    )


def _find_unreachable_states(
    diagram: StatechartDiagram,
    region: StateRegion,
    state_ids: Sequence[str],
    adj: dict[str, list[str]],
    start_targets: Sequence[str],
) -> tuple[set[str], list[MermaidFinding]]:
    if not start_targets:
        return set(state_ids), []
    reachable: set[str] = set()
    queue: deque[str] = deque()
    for target in start_targets:
        if target not in reachable:
            reachable.add(target)
            queue.append(target)
    while queue:
        curr = queue.popleft()
        for nxt in adj[curr]:
            if nxt not in reachable:
                reachable.add(nxt)
                queue.append(nxt)
    findings = [
        MermaidFinding(
            block_index=diagram.block_index,
            line=region.states[sid].line,
            code="unreachable_state",
            message=(
                f"state '{sid}' in region '{region.region_id}' is "
                "not reachable from '[*]'"
            ),
            witness={"region": region.region_id, "state": sid},
        )
        for sid in state_ids
        if sid not in reachable
    ]
    return reachable, findings


def _check_region_termination(
    diagram: StatechartDiagram,
    region: StateRegion,
    state_ids: Sequence[str],
    reachable: set[str],
    rev_adj: dict[str, list[str]],
    terminal_sources: Sequence[str],
    child_regions_by_owner: dict[str, list[str]],
    composite_clean_termination: dict[str, bool],
) -> tuple[bool, list[MermaidFinding]]:
    if not terminal_sources:
        return False, []
    can_terminate: set[str] = set()
    rev_queue: deque[str] = deque()
    for src in terminal_sources:
        if src not in can_terminate:
            can_terminate.add(src)
            rev_queue.append(src)
    for sid in state_ids:
        sub_ids = child_regions_by_owner.get(sid)
        if (
            sub_ids
            and all(composite_clean_termination.get(cid, False) for cid in sub_ids)
            and sid not in can_terminate
        ):
            can_terminate.add(sid)
            rev_queue.append(sid)

    while rev_queue:
        curr = rev_queue.popleft()
        for pred in rev_adj[curr]:
            if pred not in can_terminate:
                can_terminate.add(pred)
                rev_queue.append(pred)

    findings = [
        MermaidFinding(
            block_index=diagram.block_index,
            line=region.states[sid].line,
            code="no_path_to_terminal",
            message=(
                f"state '{sid}' in region '{region.region_id}' has "
                "no directed path to terminal '[*]'"
            ),
            witness={"region": region.region_id, "state": sid},
        )
        for sid in state_ids
        if sid in reachable and sid not in can_terminate
    ]
    return not findings, findings


def _find_ambiguous_transitions(
    block_index: int,
    region: StateRegion,
) -> list[MermaidFinding]:
    by_source_label: dict[tuple[str, str], list[StateTransition]] = {}
    for tr in region.transitions:
        if tr.normalized_label:
            by_source_label.setdefault((tr.source, tr.normalized_label), []).append(tr)

    findings: list[MermaidFinding] = []
    for (src, norm_label), group in by_source_label.items():
        distinct_targets: list[str] = []
        for tr in group:
            if tr.target not in distinct_targets:
                distinct_targets.append(tr.target)
        if len(distinct_targets) > 1:
            findings.append(
                MermaidFinding(
                    block_index=block_index,
                    line=group[1].line,
                    code="ambiguous_transition",
                    message=(
                        f"ambiguous transitions from '{src}' on label '{group[0].label}' "
                        f"to distinct targets {', '.join(distinct_targets)}"
                    ),
                    witness={
                        "region": region.region_id,
                        "source": src,
                        "label": norm_label,
                        "targets": distinct_targets,
                    },
                )
            )
    return findings


def _lint_state_region(
    diagram: StatechartDiagram,
    region: StateRegion,
    composite_clean_termination: dict[str, bool],
) -> tuple[list[MermaidFinding], bool]:
    """Lint one statechart region and return (findings, handles_termination_cleanly)."""
    if not region.states and not region.transitions:
        return [], False

    state_ids = list(region.states.keys())
    adj: dict[str, list[str]] = {sid: [] for sid in state_ids}
    rev_adj: dict[str, list[str]] = {sid: [] for sid in state_ids}
    start_targets: list[str] = []
    terminal_sources: list[str] = []

    for tr in region.transitions:
        if tr.source == "[*]" and tr.target != "[*]":
            start_targets.append(tr.target)
        elif tr.target == "[*]" and tr.source != "[*]":
            terminal_sources.append(tr.source)
        elif tr.source != "[*]" and tr.target != "[*]":
            adj[tr.source].append(tr.target)
            rev_adj[tr.target].append(tr.source)

    child_regions_by_owner: dict[str, list[str]] = {}
    for child_id in region.child_region_ids:
        child = diagram.regions[child_id]
        if child.owner_state is not None and (child.states or child.transitions):
            child_regions_by_owner.setdefault(child.owner_state, []).append(child_id)

    reachable, reach_findings = _find_unreachable_states(
        diagram, region, state_ids, adj, start_targets
    )
    handles_termination, term_findings = _check_region_termination(
        diagram,
        region,
        state_ids,
        reachable,
        rev_adj,
        terminal_sources,
        child_regions_by_owner,
        composite_clean_termination,
    )
    ambig_findings = _find_ambiguous_transitions(diagram.block_index, region)
    return [*reach_findings, *term_findings, *ambig_findings], handles_termination


def lint_statechart(diagram: StatechartDiagram) -> list[MermaidFinding]:
    """Lint all scoped regions of a parsed Mermaid statechart (bottom-up for composite termination)."""
    findings_by_region: dict[str, list[MermaidFinding]] = {}
    clean_termination: dict[str, bool] = {}

    def _visit(region_id: str) -> None:
        region = diagram.regions[region_id]
        for child_id in region.child_region_ids:
            _visit(child_id)
        reg_findings, handles_term = _lint_state_region(
            diagram, region, clean_termination
        )
        findings_by_region[region_id] = reg_findings
        clean_termination[region_id] = handles_term

    _visit(diagram.root_region_id)

    ordered_findings: list[MermaidFinding] = []
    for region_id in diagram.regions:
        ordered_findings.extend(findings_by_region.get(region_id, ()))
    return ordered_findings


def check_homomorphism(
    parent: FlowchartGraph,
    detail: FlowchartGraph,
    parent_map: dict[str, str],
) -> list[MermaidFinding]:
    """Verify parent-detail refinement homomorphism between two flowcharts."""
    findings: list[MermaidFinding] = []
    mapped_parents = set(parent_map.values())

    def resolve_parent(detail_node: str) -> str | None:
        if detail_node in parent_map:
            return parent_map[detail_node]
        if detail_node in parent.nodes and detail_node not in mapped_parents:
            return detail_node
        return None

    parent_edge_pairs = {(edge.source, edge.target) for edge in parent.edges}
    realized_pairs: set[tuple[str, str]] = set()
    reported_crossings: set[tuple[str, str, str, str]] = set()

    for edge in detail.edges:
        pu = resolve_parent(edge.source)
        pv = resolve_parent(edge.target)
        if pu is None or pv is None:
            continue
        if pu != pv:
            realized_pairs.add((pu, pv))
            if (pu, pv) not in parent_edge_pairs:
                key = (edge.source, edge.target, pu, pv)
                if key not in reported_crossings:
                    reported_crossings.add(key)
                    findings.append(
                        MermaidFinding(
                            block_index=detail.block_index,
                            line=edge.line,
                            code="undeclared_boundary_crossing",
                            message=(
                                f"detail edge '{edge.source} -> {edge.target}' induces "
                                f"parent crossing '{pu} -> {pv}' absent from parent block "
                                f"{parent.block_index}"
                            ),
                            witness={
                                "detail_edge": [edge.source, edge.target],
                                "parent_edge": [pu, pv],
                            },
                        )
                    )

    covered_parents = set(parent_map.values()) | {
        nid for nid in detail.nodes if nid not in parent_map and nid in parent.nodes
    }
    reported_unrealized: set[tuple[str, str]] = set()
    for edge in parent.edges:
        if edge.source == edge.target:
            continue
        if edge.source in covered_parents and edge.target in covered_parents:
            pair = (edge.source, edge.target)
            if pair not in realized_pairs and pair not in reported_unrealized:
                reported_unrealized.add(pair)
                findings.append(
                    MermaidFinding(
                        block_index=detail.block_index,
                        line=edge.line,
                        code="unrealized_parent_edge",
                        message=(
                            f"parent edge '{edge.source} -> {edge.target}' (block "
                            f"{parent.block_index}) is not realized in detail block "
                            f"{detail.block_index}"
                        ),
                        witness={"parent_edge": [edge.source, edge.target]},
                    )
                )

    return findings


def check_acyclic(graph: FlowchartGraph) -> list[MermaidFinding]:
    """Check that a flowchart contains no directed cycles via Tarjan SCC."""
    node_ids = list(graph.nodes.keys())
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for edge in graph.edges:
        adj[edge.source].append(edge.target)

    findings: list[MermaidFinding] = []
    for comp in _tarjan_scc(node_ids, adj):
        is_cyclic = len(comp) > 1 or (comp[0] in adj[comp[0]])
        if not is_cyclic:
            continue
        cycle_path = _extract_cycle_witness(comp, adj)
        first_line = min(graph.nodes[v].line for v in comp)
        findings.append(
            MermaidFinding(
                block_index=graph.block_index,
                line=first_line,
                code="dependency_cycle",
                message=f"dependency cycle detected: {' -> '.join(cycle_path)}",
                witness={"nodes": list(comp), "path": cycle_path},
            )
        )
    return findings


def check_mediation(
    nodes: Sequence[str],
    edges: Sequence[tuple[str, str, int]],
    rule: MediateRule,
    *,
    block_index: int,
) -> list[MermaidFinding]:
    """Verify every path from source to target passes through mediator using BFS."""
    node_set = set(nodes)
    missing = [
        name
        for name in (rule.source, rule.target, rule.mediator)
        if name not in node_set
    ]
    if missing:
        missing_str = ", ".join(missing)
        raise InputError(
            f"block {block_index}: mediation rule {rule.source} -> {rule.target} "
            f"via {rule.mediator} references missing node(s): {missing_str}"
        )

    if rule.source == rule.mediator or rule.target == rule.mediator:
        return []

    if rule.source == rule.target:
        return [
            MermaidFinding(
                block_index=block_index,
                line=rule.line,
                code="mediation_bypass",
                message=(
                    f"source '{rule.source}' reaches target '{rule.target}' "
                    f"without passing through '{rule.mediator}': {rule.source}"
                ),
                witness={
                    "source": rule.source,
                    "target": rule.target,
                    "mediator": rule.mediator,
                    "path": [rule.source],
                },
            )
        ]

    adj: dict[str, list[tuple[str, int]]] = {nid: [] for nid in nodes}
    for src, dst, line_no in edges:
        if src == rule.mediator or dst == rule.mediator:
            continue
        adj[src].append((dst, line_no))

    parent: dict[str, str] = {}
    edge_line_from_parent: dict[str, int] = {}
    queue: deque[str] = deque([rule.source])
    visited: set[str] = {rule.source}

    while queue:
        curr = queue.popleft()
        for nxt, line_no in adj[curr]:
            if nxt in visited:
                continue
            visited.add(nxt)
            parent[nxt] = curr
            edge_line_from_parent[nxt] = line_no
            if nxt == rule.target:
                path = [rule.target]
                cursor = rule.target
                while cursor != rule.source:
                    cursor = parent[cursor]
                    path.append(cursor)
                path.reverse()
                reported_line = (
                    rule.line
                    if rule.line is not None
                    else edge_line_from_parent.get(path[1])
                )
                return [
                    MermaidFinding(
                        block_index=block_index,
                        line=reported_line,
                        code="mediation_bypass",
                        message=(
                            f"path bypasses mediator '{rule.mediator}': "
                            f"{' -> '.join(path)}"
                        ),
                        witness={
                            "source": rule.source,
                            "target": rule.target,
                            "mediator": rule.mediator,
                            "path": path,
                        },
                    )
                ]
            queue.append(nxt)

    return []


def _graph_nodes_and_edges_for_mediation(
    parsed: FlowchartGraph | StatechartDiagram,
) -> tuple[list[str], list[tuple[str, str, int]]]:
    if isinstance(parsed, FlowchartGraph):
        return (
            list(parsed.nodes.keys()),
            [(e.source, e.target, e.line) for e in parsed.edges],
        )
    all_states: list[str] = []
    seen_states: set[str] = set()
    all_edges: list[tuple[str, str, int]] = []
    for region in parsed.regions.values():
        for sid in region.states:
            if sid not in seen_states:
                seen_states.add(sid)
                all_states.append(sid)
        for tr in region.transitions:
            if tr.source != "[*]" and tr.target != "[*]":
                all_edges.append((tr.source, tr.target, tr.line))
    return all_states, all_edges


def _select_checked_blocks(
    raw_blocks: Sequence[RawMermaidBlock],
    *,
    block_index: int | None,
    acyclic: bool,
) -> list[RawMermaidBlock]:
    if block_index is not None:
        target = raw_blocks[block_index]
        if target.kind == "skipped":
            raise InputError(
                f"block {block_index} has unsupported diagram type "
                f"{target.diagram_header!r}"
            )
        selected_blocks = [target]
    else:
        selected_blocks = list(raw_blocks)

    flowchart_indices = [
        b.block_index for b in selected_blocks if b.kind == "flowchart"
    ]
    if acyclic and not flowchart_indices:
        raise InputError("--acyclic requires at least one flowchart block")

    if block_index is not None and acyclic:
        target = raw_blocks[block_index]
        if target.kind != "flowchart":
            raise InputError(
                f"--acyclic requires a flowchart block, got {target.diagram_header!r} "
                f"at block {block_index}"
            )
    return selected_blocks


def _lint_selected_block(
    block: RawMermaidBlock,
    parsed_by_index: dict[int, FlowchartGraph | StatechartDiagram],
    *,
    acyclic: bool,
) -> tuple[BlockSummary, list[MermaidFinding]]:
    if block.kind == "skipped":
        if (
            block.directives.acyclic
            or block.directives.mediates
            or block.directives.parent_map is not None
        ):
            raise InputError(
                f"block {block.block_index} ({block.diagram_header}) cannot carry "
                "inline check or parent-map directives"
            )
        summary = BlockSummary(
            block_index=block.block_index,
            start_line=block.start_line,
            diagram_type=block.diagram_header,
            status="skipped_diagram_type",
            node_count=0,
            edge_count=0,
        )
        return summary, []

    parsed = parsed_by_index[block.block_index]
    findings: list[MermaidFinding] = []
    if isinstance(parsed, FlowchartGraph):
        summary = BlockSummary(
            block_index=block.block_index,
            start_line=block.start_line,
            diagram_type=block.diagram_header,
            status="checked",
            node_count=len(parsed.nodes),
            edge_count=len(parsed.edges),
        )
        findings.extend(lint_flowchart(parsed))
        if acyclic or block.directives.acyclic:
            findings.extend(check_acyclic(parsed))
    else:
        assert isinstance(parsed, StatechartDiagram)
        unique_states = {
            sid for region in parsed.regions.values() for sid in region.states
        }
        total_transitions = sum(
            len(region.transitions) for region in parsed.regions.values()
        )
        summary = BlockSummary(
            block_index=block.block_index,
            start_line=block.start_line,
            diagram_type=block.diagram_header,
            status="checked",
            node_count=len(unique_states),
            edge_count=total_transitions,
        )
        if block.directives.acyclic:
            raise InputError(
                f"line {block.directives.acyclic_line}: "
                "inline 'check: acyclic' is only supported on flowchart blocks"
            )
        findings.extend(lint_statechart(parsed))

    if block.directives.mediates:
        m_nodes, m_edges = _graph_nodes_and_edges_for_mediation(parsed)
        for rule in block.directives.mediates:
            findings.extend(
                check_mediation(m_nodes, m_edges, rule, block_index=block.block_index)
            )
    return summary, findings


def _run_cli_mediation_checks(
    cli_mediates: Sequence[MediateRule],
    parsed_by_index: dict[int, FlowchartGraph | StatechartDiagram],
    selected_blocks: Sequence[RawMermaidBlock],
    *,
    block_index: int | None,
) -> list[MermaidFinding]:
    if not cli_mediates:
        return []
    findings: list[MermaidFinding] = []
    if block_index is not None:
        parsed = parsed_by_index[block_index]
        m_nodes, m_edges = _graph_nodes_and_edges_for_mediation(parsed)
        for rule in cli_mediates:
            findings.extend(
                check_mediation(m_nodes, m_edges, rule, block_index=block_index)
            )
        return findings

    graph_blocks = [
        parsed_by_index[b.block_index] for b in selected_blocks if b.kind != "skipped"
    ]
    if not graph_blocks:
        raise InputError(
            "--must-mediate requires at least one flowchart or statechart block"
        )

    for rule in cli_mediates:
        if len(graph_blocks) == 1:
            only = graph_blocks[0]
            m_nodes, m_edges = _graph_nodes_and_edges_for_mediation(only)
            findings.extend(
                check_mediation(m_nodes, m_edges, rule, block_index=only.block_index)
            )
            continue

        matched_any = False
        for candidate in graph_blocks:
            m_nodes, m_edges = _graph_nodes_and_edges_for_mediation(candidate)
            node_set = set(m_nodes)
            if (
                rule.source in node_set
                and rule.target in node_set
                and rule.mediator in node_set
            ):
                matched_any = True
                findings.extend(
                    check_mediation(
                        m_nodes, m_edges, rule, block_index=candidate.block_index
                    )
                )
        if not matched_any:
            raise InputError(
                f"mediation rule {rule.source} -> {rule.target} via {rule.mediator}: "
                "no checkable block contains all three nodes"
            )
    return findings


def _run_homomorphism_checks(
    raw_blocks: Sequence[RawMermaidBlock],
    parsed_by_index: dict[int, FlowchartGraph | StatechartDiagram],
    *,
    cli_parent_map: dict[str, str] | None,
    parent_block: int | None,
    detail_block: int | None,
) -> list[MermaidFinding]:
    inline_parent_blocks = [
        b for b in raw_blocks if b.directives.parent_map is not None
    ]
    if (parent_block is not None or detail_block is not None) and (
        cli_parent_map is None and not inline_parent_blocks
    ):
        raise InputError(
            "--parent-block/--detail-block requires --parent-map or an inline parent-map directive"
        )

    homomorphism_jobs: list[tuple[int, int, dict[str, str]]] = []
    if cli_parent_map is not None:
        p_idx, d_idx = _resolve_homomorphism_pair(
            raw_blocks,
            parsed_by_index,
            parent_block=parent_block,
            detail_block=detail_block,
            inline_anchor_block=None,
            mapping=cli_parent_map,
        )
        homomorphism_jobs.append((p_idx, d_idx, cli_parent_map))
    elif inline_parent_blocks:
        if (parent_block is not None or detail_block is not None) and len(
            inline_parent_blocks
        ) > 1:
            raise InputError(
                "multiple inline parent-map directives found; specify --parent-map to disambiguate"
            )
        anchor_list = (
            [inline_parent_blocks[0]]
            if (parent_block is not None or detail_block is not None)
            else inline_parent_blocks
        )
        for anchor in anchor_list:
            assert anchor.directives.parent_map is not None
            p_idx, d_idx = _resolve_homomorphism_pair(
                raw_blocks,
                parsed_by_index,
                parent_block=parent_block,
                detail_block=detail_block,
                inline_anchor_block=anchor.block_index,
                mapping=anchor.directives.parent_map,
            )
            homomorphism_jobs.append((p_idx, d_idx, anchor.directives.parent_map))

    findings: list[MermaidFinding] = []
    for p_idx, d_idx, p_map in homomorphism_jobs:
        parent_graph = parsed_by_index[p_idx]
        detail_graph = parsed_by_index[d_idx]
        assert isinstance(parent_graph, FlowchartGraph)
        assert isinstance(detail_graph, FlowchartGraph)
        findings.extend(check_homomorphism(parent_graph, detail_graph, p_map))
    return findings


def analyze_blocks(
    raw_blocks: Sequence[RawMermaidBlock],
    *,
    block_index: int | None = None,
    parent_map_spec: str | None = None,
    parent_block: int | None = None,
    detail_block: int | None = None,
    acyclic: bool = False,
    mediate_specs: Sequence[str] = (),
) -> tuple[list[BlockSummary], list[MermaidFinding]]:
    """Parse extracted blocks and execute structural and architectural checks."""
    cli_parent_map = (
        parse_parent_map_spec(parent_map_spec, allow_file=True)
        if parent_map_spec is not None
        else None
    )
    cli_mediates = [parse_mediate_spec(spec) for spec in mediate_specs]

    if block_index is not None:
        if block_index < 0 or block_index >= len(raw_blocks):
            raise InputError(
                f"--block-index {block_index} is out of range "
                f"(found {len(raw_blocks)} mermaid block(s))"
            )
        if parent_block is not None or detail_block is not None:
            raise InputError(
                "--block-index cannot be combined with --parent-block or --detail-block"
            )
        if cli_parent_map is not None:
            raise InputError("--block-index cannot be combined with --parent-map")

    parsed_by_index: dict[int, FlowchartGraph | StatechartDiagram] = {}
    for block in raw_blocks:
        if block.kind == "flowchart":
            parsed_by_index[block.block_index] = parse_flowchart(block)
        elif block.kind == "statechart":
            parsed_by_index[block.block_index] = parse_statechart(block)

    selected_blocks = _select_checked_blocks(
        raw_blocks, block_index=block_index, acyclic=acyclic
    )

    summaries: list[BlockSummary] = []
    findings: list[MermaidFinding] = []
    for block in selected_blocks:
        summary, block_findings = _lint_selected_block(
            block, parsed_by_index, acyclic=acyclic
        )
        summaries.append(summary)
        findings.extend(block_findings)

    findings.extend(
        _run_cli_mediation_checks(
            cli_mediates, parsed_by_index, selected_blocks, block_index=block_index
        )
    )

    if block_index is None:
        findings.extend(
            _run_homomorphism_checks(
                raw_blocks,
                parsed_by_index,
                cli_parent_map=cli_parent_map,
                parent_block=parent_block,
                detail_block=detail_block,
            )
        )

    return summaries, findings


def _resolve_homomorphism_pair(
    raw_blocks: Sequence[RawMermaidBlock],
    parsed_by_index: dict[int, FlowchartGraph | StatechartDiagram],
    *,
    parent_block: int | None,
    detail_block: int | None,
    inline_anchor_block: int | None,
    mapping: dict[str, str],
) -> tuple[int, int]:
    """Validate and resolve (parent_block_index, detail_block_index) for homomorphism."""

    def validate_flowchart_idx(idx: int, flag_name: str) -> int:
        if idx < 0 or idx >= len(raw_blocks):
            raise InputError(
                f"{flag_name} {idx} is out of range (found {len(raw_blocks)} block(s))"
            )
        blk = raw_blocks[idx]
        if blk.kind != "flowchart":
            raise InputError(
                f"{flag_name} {idx} targets {blk.diagram_header!r}, expected a flowchart block"
            )
        return idx

    if parent_block is not None:
        validate_flowchart_idx(parent_block, "--parent-block")
    if detail_block is not None:
        validate_flowchart_idx(detail_block, "--detail-block")

    flowchart_blocks = [b.block_index for b in raw_blocks if b.kind == "flowchart"]
    if len(flowchart_blocks) < 2:
        raise InputError(
            "parent-map homomorphism check requires at least 2 flowchart blocks"
        )

    if parent_block is not None and detail_block is not None:
        p_idx = parent_block
        d_idx = detail_block
    elif parent_block is not None:
        p_idx = parent_block
        d_idx = (
            1
            if p_idx != 1 and 1 in flowchart_blocks
            else next(idx for idx in flowchart_blocks if idx != p_idx)
        )
    elif detail_block is not None:
        d_idx = detail_block
        p_idx = (
            0
            if d_idx != 0 and 0 in flowchart_blocks
            else next(idx for idx in flowchart_blocks if idx != d_idx)
        )
    elif inline_anchor_block is not None and inline_anchor_block in flowchart_blocks:
        anchor_pos = flowchart_blocks.index(inline_anchor_block)
        anchor_graph = parsed_by_index[inline_anchor_block]
        assert isinstance(anchor_graph, FlowchartGraph)
        child_keys = set(mapping.keys())
        parent_vals = set(mapping.values())
        node_set = set(anchor_graph.nodes.keys())
        if anchor_pos > 0 and (child_keys & node_set) and not (parent_vals & node_set):
            d_idx = inline_anchor_block
            p_idx = flowchart_blocks[anchor_pos - 1]
        elif anchor_pos == 0:
            p_idx = flowchart_blocks[0]
            d_idx = flowchart_blocks[1]
        else:
            d_idx = inline_anchor_block
            p_idx = flowchart_blocks[anchor_pos - 1]
    else:
        p_idx = flowchart_blocks[0]
        d_idx = flowchart_blocks[1]

    if p_idx == d_idx:
        raise InputError(
            f"--parent-block and --detail-block cannot refer to the same block ({p_idx})"
        )
    return p_idx, d_idx


def _finding_to_dict(finding: MermaidFinding) -> dict[str, Any]:
    return {
        "block_index": finding.block_index,
        "line": finding.line,
        "code": finding.code,
        "message": finding.message,
        "witness": finding.witness,
    }


def _format_json_report(
    source: str,
    summaries: Sequence[BlockSummary],
    findings: Sequence[MermaidFinding],
) -> str:
    findings_by_block: dict[int, list[MermaidFinding]] = {}
    for finding in findings:
        findings_by_block.setdefault(finding.block_index, []).append(finding)

    ok = not findings
    payload: dict[str, Any] = {
        "ok": ok,
        "status": "verified" if ok else "failed",
        "path": source,
        "blocks": [
            {
                "block_index": summary.block_index,
                "start_line": summary.start_line,
                "diagram_type": summary.diagram_type,
                "status": summary.status,
                "node_count": summary.node_count,
                "edge_count": summary.edge_count,
                "findings": [
                    _finding_to_dict(f)
                    for f in findings_by_block.get(summary.block_index, ())
                ],
            }
            for summary in summaries
        ],
        "findings": [_finding_to_dict(f) for f in findings],
    }
    return json.dumps(payload, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        metavar="PATH",
        help="Markdown (.md), Mermaid (.mmd) file path, or '-' for standard input",
    )
    parser.add_argument(
        "--block-index",
        type=int,
        default=None,
        help="0-based index of a single Mermaid block to inspect",
    )
    parser.add_argument(
        "--parent-map",
        dest="parent_map_spec",
        default=None,
        help="child-to-parent mapping as JSON object, JSON file path, or Child=Parent,...",
    )
    parser.add_argument(
        "--parent-block",
        type=int,
        default=None,
        help="0-based index of the parent flowchart block for homomorphism checks",
    )
    parser.add_argument(
        "--detail-block",
        type=int,
        default=None,
        help="0-based index of the detail flowchart block for homomorphism checks",
    )
    parser.add_argument(
        "--acyclic",
        action="store_true",
        help="require all checked flowchart blocks to be acyclic",
    )
    parser.add_argument(
        "--must-mediate",
        dest="mediate_specs",
        action="append",
        default=[],
        help="require paths from SRC to DST pass through MEDIATOR (SRC:DST:MEDIATOR)",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit JSON report",
    )
    args = parser.parse_args(argv)

    try:
        if args.block_index is not None and args.block_index < 0:
            raise InputError(f"--block-index must be >= 0, got {args.block_index}")
        if args.parent_block is not None and args.parent_block < 0:
            raise InputError(f"--parent-block must be >= 0, got {args.parent_block}")
        if args.detail_block is not None and args.detail_block < 0:
            raise InputError(f"--detail-block must be >= 0, got {args.detail_block}")

        text = _read_source_text(args.path)
        raw_blocks = extract_blocks(text, source=args.path)
        summaries, findings = analyze_blocks(
            raw_blocks,
            block_index=args.block_index,
            parent_map_spec=args.parent_map_spec,
            parent_block=args.parent_block,
            detail_block=args.detail_block,
            acyclic=args.acyclic,
            mediate_specs=args.mediate_specs,
        )
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.as_json:
        print(_format_json_report(args.path, summaries, findings))
    else:
        if not findings:
            if not summaries:
                print(f"PASS {args.path} (no mermaid blocks)")
            else:
                checked = [s for s in summaries if s.status == "checked"]
                skipped = [s for s in summaries if s.status == "skipped_diagram_type"]
                if not checked:
                    print(
                        f"PASS {args.path} (0 checkable mermaid blocks; {len(skipped)} skipped)"
                    )
                else:
                    for summary in checked:
                        print(
                            f"PASS {args.path} (block {summary.block_index}: "
                            f"{summary.diagram_type}, {summary.node_count} nodes, "
                            f"{summary.edge_count} edges)"
                        )
        else:
            for finding in findings:
                loc = (
                    f"{args.path}:{finding.line}"
                    if finding.line is not None
                    else args.path
                )
                print(
                    f"{loc}: [{finding.code}] (block {finding.block_index}) "
                    f"{finding.message}"
                )

    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
