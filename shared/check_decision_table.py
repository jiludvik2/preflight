#!/usr/bin/env python3
"""Deterministically compile Markdown decision tables and verify them with Z3."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
import errno
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from typing import Any, Literal, TypeAlias


MAX_BYTES = 2 * 1024 * 1024
DEFAULT_TIMEOUT_MS = 5000

HitPolicy: TypeAlias = Literal["unique", "first", "all"]
IntCmpOp: TypeAlias = Literal["=", "!=", "<", "<=", ">", ">="]
SmtVerdict: TypeAlias = Literal["sat", "unsat", "unknown"]

_VALID_HIT_POLICIES = frozenset({"unique", "first", "all"})
_VALID_DIRECTIVE_KEYS = frozenset({"hit_policy", "inputs", "outputs"})
_INT_LITERAL_RE = re.compile(r"^[+-]?\d+$")
_INT_RANGE_RE = re.compile(r"^([+-]?\d+)\s*\.\.\s*([+-]?\d+)$")
_ENUM_LITERAL_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./:-]*$")
_SEPARATOR_CELL_RE = re.compile(r"^:?-{1,}:?$")
_FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
_FENCE_CLOSE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
_META_START_RE = re.compile(r"^<!--\s*decision-table\s*:(.*)$", re.DOTALL)
_KEY_START_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*=")
_DOMAIN_INT_BOUNDS_RE = re.compile(r"^int\(\s*([+-]?\d+)?\s*\.\.\s*([+-]?\d+)?\s*\)$")
_DOMAIN_ENUM_RE = re.compile(r"^enum\((.*)\)$", re.DOTALL)
_DISALLOWED_BARE_WORDS = frozenset({"and", "or", "not"})
_BOOL_LITERALS = frozenset({"true", "false"})
_TRI_LITERALS = frozenset({"true", "false", "unknown"})


class InputError(Exception):
    """Raised when input files, CLI flags, table syntax, or predicates are invalid."""


class SolverError(Exception):
    """Raised when Z3 execution fails or emits malformed output."""


@dataclass(frozen=True)
class BoolDomain:
    """Two-valued boolean domain (true, false)."""


@dataclass(frozen=True)
class TriDomain:
    """Three-valued Kleene domain (true, false, unknown)."""


@dataclass(frozen=True)
class IntDomain:
    """Integer domain with optional inclusive lower and upper bounds."""

    lo: int | None = None
    hi: int | None = None

    def __post_init__(self) -> None:
        if self.lo is not None and self.hi is not None and self.lo > self.hi:
            raise InputError(
                f"invalid int domain bounds {self.lo}..{self.hi}: lower bound exceeds upper bound"
            )


@dataclass(frozen=True)
class EnumDomain:
    """Finite enumeration domain with distinct literal names."""

    values: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.values:
            raise InputError("enum domain must contain at least one value")
        if len(set(self.values)) != len(self.values):
            raise InputError(f"enum domain contains duplicate values: {self.values}")


Domain: TypeAlias = BoolDomain | TriDomain | IntDomain | EnumDomain


@dataclass(frozen=True)
class Wildcard:
    """Matches every value in a column domain."""


@dataclass(frozen=True)
class Eq:
    """Matches an exact literal value."""

    value: str


@dataclass(frozen=True)
class Neq:
    """Matches any domain value other than the given literal."""

    value: str


@dataclass(frozen=True)
class OneOf:
    """Matches any literal in a finite set."""

    values: tuple[str, ...]


@dataclass(frozen=True)
class IntCmp:
    """Matches an integer comparison against a constant."""

    op: IntCmpOp
    value: int


@dataclass(frozen=True)
class IntRange:
    """Matches an inclusive integer interval [lo, hi]."""

    lo: int
    hi: int

    def __post_init__(self) -> None:
        if self.lo > self.hi:
            raise InputError(
                f"invalid integer range {self.lo}..{self.hi}: lower bound exceeds upper bound"
            )


@dataclass(frozen=True)
class AllOf:
    """Conjunction of predicates in one cell."""

    predicates: tuple[CellPred, ...]


CellPred: TypeAlias = Wildcard | Eq | Neq | OneOf | IntCmp | IntRange | AllOf


@dataclass(frozen=True)
class ColumnSpec:
    """Input column name paired with its resolved domain."""

    name: str
    domain: Domain


@dataclass(frozen=True)
class DecisionRow:
    """Single parsed decision table rule row."""

    line: int
    row_num: int
    inputs: tuple[CellPred, ...]
    outputs: tuple[str, ...]


@dataclass(frozen=True)
class DecisionTable:
    """Validated Markdown decision table ready for SMT compilation."""

    table_index: int
    header_line: int
    hit_policy: HitPolicy
    inputs: tuple[ColumnSpec, ...]
    outputs: tuple[str, ...]
    rows: tuple[DecisionRow, ...]


@dataclass(frozen=True)
class TableFinding:
    """Verification finding emitted by Z3 checks for a decision table."""

    table_index: int
    line: int | None
    code: str
    message: str
    witness: dict[str, str] | None = None


@dataclass(frozen=True)
class _CommentMeta:
    line: int
    hit_policy: HitPolicy | None
    inputs: dict[str, Domain] | None
    outputs: tuple[str, ...] | None


@dataclass(frozen=True)
class _RawTable:
    table_index: int
    header_line: int
    headers: tuple[str, ...]
    double_pipe_split: int | None
    rows: tuple[tuple[int, tuple[str, ...]], ...]
    comment_meta: tuple[int, str] | None


@dataclass(frozen=True)
class _CompiledTable:
    table: DecisionTable
    preamble: tuple[str, ...]
    domain_assertions: tuple[str, ...]
    col_vars: tuple[str, ...]
    var_to_col: dict[str, ColumnSpec]
    enum_to_ctor: tuple[dict[str, str], ...]
    ctor_to_enum: dict[str, str]
    row_exprs: tuple[str, ...]


@dataclass(frozen=True)
class _SmtCheck:
    kind: str
    label: str
    line: int | None
    assertions: tuple[str, ...]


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


def _has_unescaped_pipe(line: str) -> bool:
    idx = 0
    while idx < len(line):
        ch = line[idx]
        if ch == "\\":
            idx += 2
            continue
        if ch == "|":
            return True
        idx += 1
    return False


def _split_table_row(line: str) -> tuple[list[str], list[int]] | None:
    """Split a Markdown pipe-table row, tracking unescaped `||` boundaries."""
    stripped = line.strip()
    if not stripped or not _has_unescaped_pipe(stripped):
        return None
    if stripped.startswith("||"):
        return None
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not _is_escaped_at(stripped, len(stripped) - 1):
        stripped = stripped[:-1]

    cells: list[str] = []
    double_splits: list[int] = []
    buf: list[str] = []
    idx = 0
    while idx < len(stripped):
        ch = stripped[idx]
        if ch == "\\":
            if idx + 1 < len(stripped) and stripped[idx + 1] in ("|", "\\"):
                buf.append(stripped[idx + 1])
                idx += 2
                continue
            buf.append(ch)
            idx += 1
            continue
        if ch == "|":
            cells.append("".join(buf).strip())
            buf = []
            if idx + 1 < len(stripped) and stripped[idx + 1] == "|":
                double_splits.append(len(cells))
                idx += 2
                continue
            idx += 1
            continue
        buf.append(ch)
        idx += 1
    cells.append("".join(buf).strip())
    return cells, double_splits


def _is_escaped_at(text: str, index: int) -> bool:
    backslashes = 0
    pos = index - 1
    while pos >= 0 and text[pos] == "\\":
        backslashes += 1
        pos -= 1
    return (backslashes % 2) == 1


def _is_separator_row(cells: Sequence[str]) -> bool:
    return bool(cells) and all(
        _SEPARATOR_CELL_RE.fullmatch(cell.strip()) is not None for cell in cells
    )


def _consume_html_comment(
    lines: Sequence[str], start_idx: int
) -> tuple[int, tuple[int, str] | None]:
    comment_start_line = start_idx + 1
    first_stripped = lines[start_idx].strip()
    comment_chunks = [first_stripped]
    end_pos = first_stripped.find("-->", 4)
    idx = start_idx
    while end_pos == -1:
        idx += 1
        if idx >= len(lines):
            if _META_START_RE.match("\n".join(comment_chunks).strip()) is not None:
                raise InputError(
                    f"line {comment_start_line}: unclosed decision-table HTML comment"
                )
            return idx + 1, None
        next_line = lines[idx]
        comment_chunks.append(next_line)
        end_pos = next_line.find("-->")

    full_comment = "\n".join(comment_chunks)
    before_close, trailing_after = full_comment.split("-->", 1)
    meta_match = _META_START_RE.match(before_close.strip())
    if meta_match is not None:
        if trailing_after.strip():
            raise InputError(
                f"line {comment_start_line}: unexpected trailing text after decision-table comment"
            )
        return idx + 1, (comment_start_line, meta_match.group(1).strip())
    return idx + 1, None


def _parse_raw_table_rows(
    lines: Sequence[str],
    start_row_idx: int,
    num_cols: int,
    double_split: int | None,
) -> tuple[tuple[tuple[int, tuple[str, ...]], ...], int]:
    table_rows: list[tuple[int, tuple[str, ...]]] = []
    row_idx = start_row_idx
    n = len(lines)
    while row_idx < n:
        row_line = lines[row_idx]
        if (
            not row_line.strip()
            or _FENCE_OPEN_RE.match(row_line) is not None
            or row_line.lstrip().startswith("<!--")
        ):
            break
        row_parsed = _split_table_row(row_line)
        if row_parsed is None:
            break
        row_cells, row_splits = row_parsed
        if len(row_cells) != num_cols:
            raise InputError(
                f"line {row_idx + 1}: expected {num_cols} columns, got {len(row_cells)}"
            )
        if row_splits and (double_split is None or row_splits != [double_split]):
            raise InputError(
                f"line {row_idx + 1}: row '||' boundary does not match header"
            )
        table_rows.append((row_idx + 1, tuple(row_cells)))
        row_idx += 1
    return tuple(table_rows), row_idx


def _try_parse_raw_table(
    lines: Sequence[str],
    start_idx: int,
    table_index: int,
    active_meta: tuple[int, str] | None,
) -> tuple[_RawTable, int] | None:
    if start_idx + 1 >= len(lines):
        return None
    header_parsed = _split_table_row(lines[start_idx])
    if header_parsed is None:
        return None
    next_line = lines[start_idx + 1]
    if _FENCE_OPEN_RE.match(next_line) is not None:
        return None
    sep_parsed = _split_table_row(next_line)
    if (
        sep_parsed is None
        or not _is_separator_row(sep_parsed[0])
        or len(header_parsed[0]) != len(sep_parsed[0])
    ):
        return None

    header_cells, header_splits = header_parsed
    _, sep_splits = sep_parsed
    line_no = start_idx + 1
    if len(header_splits) > 1:
        raise InputError(
            f"line {line_no}: header has multiple '||' input/output separators"
        )
    if len(sep_splits) > 1 or (sep_splits and header_splits != sep_splits):
        raise InputError(f"line {line_no + 1}: separator '||' does not match header")
    double_split = header_splits[0] if header_splits else None
    table_rows, next_idx = _parse_raw_table_rows(
        lines, start_idx + 2, len(header_cells), double_split
    )
    raw_table = _RawTable(
        table_index=table_index,
        header_line=line_no,
        headers=tuple(header_cells),
        double_pipe_split=double_split,
        rows=table_rows,
        comment_meta=active_meta,
    )
    return raw_table, next_idx


def _extract_raw_tables(text: str) -> list[_RawTable]:
    lines = text.splitlines()
    n = len(lines)
    raw_tables: list[_RawTable] = []

    fence_char: str | None = None
    fence_len = 0
    active_meta: tuple[int, str] | None = None
    idx = 0

    while idx < n:
        line = lines[idx]

        if fence_char is not None:
            close_match = _FENCE_CLOSE_RE.match(line)
            if (
                close_match is not None
                and close_match.group(1)[0] == fence_char
                and len(close_match.group(1)) >= fence_len
            ):
                fence_char = None
                fence_len = 0
            idx += 1
            continue

        open_match = _FENCE_OPEN_RE.match(line)
        if open_match is not None:
            run, rest = open_match.groups()
            if not (run[0] == "`" and "`" in rest):
                fence_char = run[0]
                fence_len = len(run)
                active_meta = None
                idx += 1
                continue

        stripped = line.strip()
        if not stripped:
            idx += 1
            continue

        if stripped.startswith("<!--"):
            idx, active_meta = _consume_html_comment(lines, idx)
            continue

        parsed_table = _try_parse_raw_table(lines, idx, len(raw_tables), active_meta)
        if parsed_table is not None:
            raw_table, idx = parsed_table
            raw_tables.append(raw_table)
            active_meta = None
            continue

        active_meta = None
        idx += 1

    return raw_tables


def _split_top_level(text: str, separators: frozenset[str], context: str) -> list[str]:
    """Split text on separator characters outside parentheses."""
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise InputError(f"unmatched ')' in {context}")
            current.append(ch)
        elif depth == 0 and ch in separators:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    if depth != 0:
        raise InputError(f"unclosed '(' in {context}")
    parts.append("".join(current))
    return parts


def _find_directive_key_spans(body: str, line_no: int) -> list[tuple[int, int, str]]:
    depth_zero_spans: list[tuple[int, int, str]] = []
    depth = 0
    idx = 0
    while idx < len(body):
        ch = body[idx]
        if ch == "(":
            depth += 1
            idx += 1
            continue
        if ch == ")":
            depth -= 1
            if depth < 0:
                raise InputError(
                    f"line {line_no}: unmatched ')' in decision-table metadata"
                )
            idx += 1
            continue
        if depth == 0:
            match = _KEY_START_RE.match(body, idx)
            if match is not None and (
                idx == 0 or body[idx - 1] in (";", ",", " ", "\t", "\n", "\r")
            ):
                depth_zero_spans.append((match.start(), match.end(), match.group(1)))
                idx = match.end()
                continue
        idx += 1

    if depth != 0:
        raise InputError(f"line {line_no}: unclosed '(' in decision-table metadata")
    return depth_zero_spans


def _split_directives(body: str, line_no: int) -> dict[str, str]:
    """Parse `key=value` directives separated by `;` or `,` at paren depth 0."""
    if not body.strip():
        raise InputError(f"line {line_no}: empty decision-table metadata comment")

    depth_zero_spans = _find_directive_key_spans(body, line_no)
    if not depth_zero_spans:
        raise InputError(
            f"line {line_no}: invalid decision-table metadata {body!r}; expected hit_policy=, inputs=, or outputs="
        )

    leading = body[: depth_zero_spans[0][0]].strip()
    if leading:
        raise InputError(
            f"line {line_no}: unexpected metadata token {leading!r} before first directive"
        )

    directives: dict[str, str] = {}
    for pos, (_, val_start, key) in enumerate(depth_zero_spans):
        val_end = (
            depth_zero_spans[pos + 1][0]
            if pos + 1 < len(depth_zero_spans)
            else len(body)
        )
        raw_val = body[val_start:val_end].strip().rstrip(";,").strip()
        if not raw_val:
            raise InputError(f"line {line_no}: empty value for metadata key {key!r}")
        if key not in _VALID_DIRECTIVE_KEYS:
            raise InputError(f"line {line_no}: unknown metadata key {key!r}")
        if key in directives:
            raise InputError(f"line {line_no}: duplicate metadata key {key!r}")
        directives[key] = raw_val
    return directives


def _validate_hit_policy(raw: str, line_no: int | None) -> HitPolicy:
    policy = raw.strip().lower()
    if policy == "unique":
        return "unique"
    if policy == "first":
        return "first"
    if policy == "all":
        return "all"
    loc = f"line {line_no}: " if line_no is not None else ""
    raise InputError(
        f"{loc}invalid hit_policy {raw!r}; expected one of: unique, first, all"
    )


def _parse_domain_spec(raw: str, col_name: str, line_no: int | None) -> Domain:
    spec = raw.strip()
    loc = f"line {line_no}: " if line_no is not None else ""
    lower = spec.lower()
    if lower == "bool":
        return BoolDomain()
    if lower == "tri":
        return TriDomain()
    if lower == "int":
        return IntDomain()

    int_match = _DOMAIN_INT_BOUNDS_RE.fullmatch(spec)
    if int_match is not None:
        lo_raw, hi_raw = int_match.groups()
        if lo_raw is None and hi_raw is None:
            raise InputError(
                f"{loc}invalid int domain {spec!r} for column {col_name!r}; specify bounds like int(0..120)"
            )
        lo = int(lo_raw) if lo_raw is not None else None
        hi = int(hi_raw) if hi_raw is not None else None
        return IntDomain(lo=lo, hi=hi)

    enum_match = _DOMAIN_ENUM_RE.fullmatch(spec)
    if enum_match is not None:
        inner = enum_match.group(1).strip()
        if not inner:
            raise InputError(
                f"{loc}empty enum domain for column {col_name!r}; expected enum(a, b)"
            )
        raw_items = [item.strip() for item in inner.split(",")]
        values: list[str] = []
        for item in raw_items:
            if not item:
                raise InputError(
                    f"{loc}empty value in enum domain {spec!r} for column {col_name!r}"
                )
            if item in ("*", "-") or item.lower() in (
                "any",
                *_DISALLOWED_BARE_WORDS,
            ):
                raise InputError(
                    f"{loc}reserved token {item!r} cannot be an enum value for column {col_name!r}"
                )
            if ".." in item or _ENUM_LITERAL_RE.fullmatch(item) is None:
                raise InputError(
                    f"{loc}invalid enum value {item!r} for column {col_name!r}"
                )
            values.append(item)
        return EnumDomain(values=tuple(values))

    raise InputError(
        f"{loc}unsupported domain {spec!r} for column {col_name!r}; expected bool, tri, int, int(lo..hi), or enum(...)"
    )


def _parse_inputs_spec(spec: str, line_no: int | None) -> dict[str, Domain]:
    loc = f"line {line_no}: " if line_no is not None else ""
    tokens = _split_top_level(spec, frozenset({",", ";"}), "inputs specification")
    parsed: dict[str, Domain] = {}
    for token in tokens:
        entry = token.strip()
        if not entry:
            raise InputError(f"{loc}empty entry in inputs specification {spec!r}")
        if ":" not in entry:
            raise InputError(
                f"{loc}invalid input column spec {entry!r}; expected '<name>:<domain>'"
            )
        col_name, dom_spec = entry.split(":", 1)
        col_name = col_name.strip()
        dom_spec = dom_spec.strip()
        if not col_name:
            raise InputError(f"{loc}missing column name in input spec {entry!r}")
        if not dom_spec:
            raise InputError(f"{loc}missing domain in input spec {entry!r}")
        if col_name in parsed:
            raise InputError(f"{loc}duplicate column {col_name!r} in inputs spec")
        parsed[col_name] = _parse_domain_spec(dom_spec, col_name, line_no)
    return parsed


def _parse_outputs_spec(spec: str, line_no: int | None) -> tuple[str, ...]:
    loc = f"line {line_no}: " if line_no is not None else ""
    tokens = _split_top_level(spec, frozenset({",", ";"}), "outputs specification")
    cols: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        name = token.strip()
        if not name:
            raise InputError(
                f"{loc}empty column name in outputs specification {spec!r}"
            )
        if name in seen:
            raise InputError(f"{loc}duplicate output column {name!r}")
        seen.add(name)
        cols.append(name)
    return tuple(cols)


def _parse_comment_meta(line_no: int, body: str) -> _CommentMeta:
    directives = _split_directives(body, line_no)
    hit_policy = (
        _validate_hit_policy(directives["hit_policy"], line_no)
        if "hit_policy" in directives
        else None
    )
    inputs = (
        _parse_inputs_spec(directives["inputs"], line_no)
        if "inputs" in directives
        else None
    )
    outputs = (
        _parse_outputs_spec(directives["outputs"], line_no)
        if "outputs" in directives
        else None
    )
    return _CommentMeta(
        line=line_no,
        hit_policy=hit_policy,
        inputs=inputs,
        outputs=outputs,
    )


def _unwrap_input_cell(raw: str, line_no: int, col_name: str) -> str:
    text = raw.strip()
    if "`" in text:
        if (
            len(text) >= 2
            and text.startswith("`")
            and text.endswith("`")
            and "`" not in text[1:-1]
        ):
            text = text[1:-1].strip()
        else:
            raise InputError(
                f"line {line_no} column {col_name!r}: malformed backtick quoting in {raw!r}"
            )
    if not text:
        raise InputError(f"line {line_no} column {col_name!r}: empty input cell")
    return text


def _parse_atomic_literal(text: str, line_no: int, col_name: str) -> str:
    token = text.strip()
    if not token:
        raise InputError(f"line {line_no} column {col_name!r}: empty literal")
    if token == "?":
        return "unknown"
    lower = token.lower()
    if token in ("*", "-") or lower == "any":
        raise InputError(
            f"line {line_no} column {col_name!r}: wildcard {token!r} cannot be used as a literal"
        )
    if lower in _DISALLOWED_BARE_WORDS:
        raise InputError(
            f"line {line_no} column {col_name!r}: unexpected keyword {token!r}"
        )
    if _INT_LITERAL_RE.fullmatch(token) is not None:
        return token
    if ".." in token or _ENUM_LITERAL_RE.fullmatch(token) is None:
        raise InputError(
            f"line {line_no} column {col_name!r}: invalid literal {token!r}"
        )
    return token


def _parse_one_of_items(
    items: Sequence[str], line_no: int, col_name: str, raw_cell: str
) -> OneOf:
    parsed: list[str] = []
    for item in items:
        part = item.strip()
        if not part:
            raise InputError(
                f"line {line_no} column {col_name!r}: empty item in set {raw_cell!r}"
            )
        parsed.append(_parse_atomic_literal(part, line_no, col_name))
    return OneOf(values=tuple(parsed))


def _parse_braced_one_of(token: str, line_no: int, col_name: str) -> OneOf:
    if not (token.startswith("{") and token.endswith("}")):
        raise InputError(
            f"line {line_no} column {col_name!r}: unbalanced braces in {token!r}"
        )
    inner = token[1:-1].strip()
    if not inner or "{" in inner or "}" in inner:
        raise InputError(
            f"line {line_no} column {col_name!r}: invalid set predicate {token!r}"
        )
    return _parse_one_of_items(inner.split(","), line_no, col_name, token)


def _parse_operator_predicate(
    token: str, line_no: int, col_name: str
) -> CellPred | None:
    for bad_op in ("===", "!==", "<>", "=>", "=<", "~="):
        if token.startswith(bad_op):
            raise InputError(
                f"line {line_no} column {col_name!r}: unsupported operator {bad_op!r} in {token!r}"
            )

    if token.startswith("!="):
        rest = token[2:].strip()
        if not rest:
            raise InputError(
                f"line {line_no} column {col_name!r}: missing value after '!=' in {token!r}"
            )
        return Neq(value=_parse_atomic_literal(rest, line_no, col_name))

    if token.startswith("=="):
        rest = token[2:].strip()
        if not rest:
            raise InputError(
                f"line {line_no} column {col_name!r}: missing value after '==' in {token!r}"
            )
        return Eq(value=_parse_atomic_literal(rest, line_no, col_name))

    for cmp_op in ("<=", ">=", "<", ">"):
        if token.startswith(cmp_op):
            rest = token[len(cmp_op) :].strip()
            if _INT_LITERAL_RE.fullmatch(rest) is None:
                raise InputError(
                    f"line {line_no} column {col_name!r}: expected integer after {cmp_op!r} in {token!r}"
                )
            typed_op: IntCmpOp = cmp_op
            return IntCmp(op=typed_op, value=int(rest))

    if token.startswith("="):
        rest = token[1:].strip()
        if not rest:
            raise InputError(
                f"line {line_no} column {col_name!r}: missing value after '=' in {token!r}"
            )
        return Eq(value=_parse_atomic_literal(rest, line_no, col_name))

    return None


def _parse_single_predicate(
    text: str, line_no: int, col_name: str, *, allow_unbraced_comma: bool
) -> CellPred:
    token = text.strip()
    if not token:
        raise InputError(f"line {line_no} column {col_name!r}: empty predicate")

    if token in ("*", "-") or token.lower() == "any":
        return Wildcard()

    if token.startswith("{") or token.endswith("}"):
        return _parse_braced_one_of(token, line_no, col_name)

    if "," in token:
        if not allow_unbraced_comma:
            raise InputError(
                f"line {line_no} column {col_name!r}: wrap comma list in '{{...}}' when combining with 'and'/'&' in {token!r}"
            )
        return _parse_one_of_items(token.split(","), line_no, col_name, token)

    op_pred = _parse_operator_predicate(token, line_no, col_name)
    if op_pred is not None:
        return op_pred

    range_match = _INT_RANGE_RE.fullmatch(token)
    if range_match is not None:
        lo = int(range_match.group(1))
        hi = int(range_match.group(2))
        return IntRange(lo=lo, hi=hi)

    if ".." in token:
        raise InputError(
            f"line {line_no} column {col_name!r}: malformed integer range {token!r}"
        )

    if token.startswith("!"):
        raise InputError(
            f"line {line_no} column {col_name!r}: unsupported '!' syntax in {token!r}; use '!=' for negation"
        )

    return Eq(value=_parse_atomic_literal(token, line_no, col_name))


def _split_conjunction(text: str, line_no: int, col_name: str) -> list[str]:
    """Split conjunctions on `and` or `&` outside `{...}` braces."""
    parts: list[str] = []
    buf: list[str] = []
    brace_depth = 0
    idx = 0
    n = len(text)
    while idx < n:
        ch = text[idx]
        if ch == "{":
            brace_depth += 1
            buf.append(ch)
            idx += 1
            continue
        if ch == "}":
            brace_depth -= 1
            if brace_depth < 0:
                raise InputError(
                    f"line {line_no} column {col_name!r}: unmatched '}}' in {text!r}"
                )
            buf.append(ch)
            idx += 1
            continue
        if brace_depth == 0:
            if ch == "&":
                if idx + 1 < n and text[idx + 1] == "&":
                    raise InputError(
                        f"line {line_no} column {col_name!r}: unsupported '&&' in {text!r}; use 'and' or '&'"
                    )
                parts.append("".join(buf))
                buf = []
                idx += 1
                continue
            if (
                text[idx : idx + 3].lower() == "and"
                and (idx == 0 or text[idx - 1].isspace())
                and (idx + 3 == n or text[idx + 3].isspace())
            ):
                parts.append("".join(buf))
                buf = []
                idx += 3
                continue
        buf.append(ch)
        idx += 1
    if brace_depth != 0:
        raise InputError(
            f"line {line_no} column {col_name!r}: unclosed '{{' in {text!r}"
        )
    parts.append("".join(buf))
    return parts


def _parse_cell_predicate(raw: str, line_no: int, col_name: str) -> CellPred:
    text = _unwrap_input_cell(raw, line_no, col_name)
    conjuncts = _split_conjunction(text, line_no, col_name)
    if len(conjuncts) == 1:
        return _parse_single_predicate(
            conjuncts[0], line_no, col_name, allow_unbraced_comma=True
        )
    parsed: list[CellPred] = []
    for part in conjuncts:
        part_stripped = part.strip()
        if not part_stripped:
            raise InputError(
                f"line {line_no} column {col_name!r}: empty operand in conjunction {text!r}"
            )
        pred = _parse_single_predicate(
            part_stripped, line_no, col_name, allow_unbraced_comma=False
        )
        if isinstance(pred, Wildcard):
            raise InputError(
                f"line {line_no} column {col_name!r}: wildcard cannot appear inside conjunction {text!r}"
            )
        parsed.append(pred)
    return AllOf(predicates=tuple(parsed))


def _iter_atomic_preds(pred: CellPred) -> list[CellPred]:
    if isinstance(pred, AllOf):
        items: list[CellPred] = []
        for sub in pred.predicates:
            items.extend(_iter_atomic_preds(sub))
        return items
    if isinstance(pred, Wildcard):
        return []
    return [pred]


def _infer_column_domain(
    col_name: str, preds: Sequence[CellPred], header_line: int
) -> Domain:
    atoms: list[CellPred] = []
    for pred in preds:
        atoms.extend(_iter_atomic_preds(pred))
    if not atoms:
        raise InputError(
            f"line {header_line}: cannot infer domain for wildcard-only column {col_name!r}; declare it in metadata or --inputs"
        )

    has_int_ops = False
    literals: list[str] = []
    for atom in atoms:
        if isinstance(atom, (IntCmp, IntRange)):
            has_int_ops = True
        elif isinstance(atom, (Eq, Neq)):
            literals.append(atom.value)
        elif isinstance(atom, OneOf):
            literals.extend(atom.values)

    int_lits = [lit for lit in literals if _INT_LITERAL_RE.fullmatch(lit) is not None]
    non_int_lits = [lit for lit in literals if _INT_LITERAL_RE.fullmatch(lit) is None]

    if has_int_ops or int_lits:
        if non_int_lits:
            raise InputError(
                f"line {header_line}: column {col_name!r} mixes integers with non-integer literals {sorted(set(non_int_lits))}"
            )
        return IntDomain()

    distinct_lits = tuple(dict.fromkeys(non_int_lits))
    if all(lit.lower() in _TRI_LITERALS for lit in distinct_lits):
        if any(lit.lower() == "unknown" for lit in distinct_lits):
            return TriDomain()
        return BoolDomain()

    return EnumDomain(values=distinct_lits)


def _normalize_bool_tri_pred(
    pred: CellPred, domain: BoolDomain | TriDomain, line_no: int, col_name: str
) -> CellPred:
    allowed_lits = _BOOL_LITERALS if isinstance(domain, BoolDomain) else _TRI_LITERALS
    kind = "bool" if isinstance(domain, BoolDomain) else "tri"
    if isinstance(pred, (Eq, Neq)):
        low = pred.value.lower()
        if low not in allowed_lits:
            raise InputError(
                f"line {line_no} column {col_name!r}: invalid {kind} literal {pred.value!r}"
            )
        return Eq(value=low) if isinstance(pred, Eq) else Neq(value=low)
    if isinstance(pred, OneOf):
        normed: list[str] = []
        for v in pred.values:
            low = v.lower()
            if low not in allowed_lits:
                raise InputError(
                    f"line {line_no} column {col_name!r}: invalid {kind} literal {v!r}"
                )
            normed.append(low)
        return OneOf(values=tuple(normed))
    raise InputError(
        f"line {line_no} column {col_name!r}: integer predicate {pred!r} is invalid for {kind} column"
    )


def _normalize_int_pred(pred: CellPred, line_no: int, col_name: str) -> CellPred:
    if isinstance(pred, (IntCmp, IntRange)):
        return pred
    if isinstance(pred, (Eq, Neq)):
        if _INT_LITERAL_RE.fullmatch(pred.value) is None:
            raise InputError(
                f"line {line_no} column {col_name!r}: expected integer literal, got {pred.value!r}"
            )
        norm = str(int(pred.value))
        return Eq(value=norm) if isinstance(pred, Eq) else Neq(value=norm)
    if isinstance(pred, OneOf):
        bad = [v for v in pred.values if _INT_LITERAL_RE.fullmatch(v) is None]
        if bad:
            raise InputError(
                f"line {line_no} column {col_name!r}: expected integer literals in set, got {bad!r}"
            )
        return OneOf(values=tuple(str(int(v)) for v in pred.values))
    raise AssertionError(f"unhandled integer predicate: {pred!r}")


def _normalize_enum_pred(
    pred: CellPred, domain: EnumDomain, line_no: int, col_name: str
) -> CellPred:
    allowed = set(domain.values)
    if isinstance(pred, (Eq, Neq)):
        if pred.value not in allowed:
            raise InputError(
                f"line {line_no} column {col_name!r}: value {pred.value!r} not in enum {domain.values!r}"
            )
        return pred
    if isinstance(pred, OneOf):
        bad = [v for v in pred.values if v not in allowed]
        if bad:
            raise InputError(
                f"line {line_no} column {col_name!r}: values {bad!r} not in enum {domain.values!r}"
            )
        return pred
    raise InputError(
        f"line {line_no} column {col_name!r}: integer predicate {pred!r} is invalid for enum column"
    )


def _normalize_and_validate_pred(
    pred: CellPred, domain: Domain, line_no: int, col_name: str
) -> CellPred:
    if isinstance(pred, Wildcard):
        return pred
    if isinstance(pred, AllOf):
        return AllOf(
            predicates=tuple(
                _normalize_and_validate_pred(sub, domain, line_no, col_name)
                for sub in pred.predicates
            )
        )
    if isinstance(domain, (BoolDomain, TriDomain)):
        return _normalize_bool_tri_pred(pred, domain, line_no, col_name)
    if isinstance(domain, IntDomain):
        return _normalize_int_pred(pred, line_no, col_name)
    if isinstance(domain, EnumDomain):
        return _normalize_enum_pred(pred, domain, line_no, col_name)
    raise AssertionError(f"unhandled domain: {domain!r}")


def _resolve_columns(
    headers: tuple[str, ...],
    header_line: int,
    double_pipe_split: int | None,
    explicit_outputs: tuple[str, ...] | None,
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    seen: set[str] = set()
    for name in headers:
        if not name:
            raise InputError(f"line {header_line}: empty header column name")
        if name in seen:
            raise InputError(f"line {header_line}: duplicate header column {name!r}")
        seen.add(name)

    if len(headers) < 2:
        raise InputError(
            f"line {header_line}: decision table requires at least 1 input column and 1 output column"
        )

    if explicit_outputs is not None:
        name_to_idx = {name: idx for idx, name in enumerate(headers)}
        output_indices: list[int] = []
        for out_name in explicit_outputs:
            if out_name not in name_to_idx:
                raise InputError(
                    f"line {header_line}: declared output column {out_name!r} not found in headers {headers!r}"
                )
            output_indices.append(name_to_idx[out_name])
        output_set = set(output_indices)
        input_indices = [idx for idx in range(len(headers)) if idx not in output_set]
    elif double_pipe_split is not None:
        if double_pipe_split <= 0 or double_pipe_split >= len(headers):
            raise InputError(f"line {header_line}: invalid '||' column split position")
        input_indices = list(range(double_pipe_split))
        output_indices = list(range(double_pipe_split, len(headers)))
    else:
        input_indices = list(range(len(headers) - 1))
        output_indices = [len(headers) - 1]

    if not input_indices or not output_indices:
        raise InputError(
            f"line {header_line}: decision table requires >= 1 input column and >= 1 output column"
        )
    return tuple(input_indices), tuple(output_indices)


def _build_decision_table(
    raw: _RawTable,
    *,
    cli_hit_policy: HitPolicy | None,
    cli_inputs: dict[str, Domain] | None,
    cli_outputs: tuple[str, ...] | None,
) -> DecisionTable:
    if not raw.rows:
        raise InputError(
            f"line {raw.header_line}: decision table requires at least 1 data row"
        )

    meta = (
        _parse_comment_meta(raw.comment_meta[0], raw.comment_meta[1])
        if raw.comment_meta is not None
        else None
    )

    hit_policy: HitPolicy = (
        cli_hit_policy
        if cli_hit_policy is not None
        else (meta.hit_policy if meta is not None and meta.hit_policy else "unique")
    )
    explicit_outputs = (
        cli_outputs
        if cli_outputs is not None
        else (meta.outputs if meta is not None else None)
    )
    declared_inputs = (
        cli_inputs
        if cli_inputs is not None
        else (meta.inputs if meta is not None else None)
    )

    input_indices, output_indices = _resolve_columns(
        raw.headers, raw.header_line, raw.double_pipe_split, explicit_outputs
    )
    input_names = tuple(raw.headers[idx] for idx in input_indices)
    output_names = tuple(raw.headers[idx] for idx in output_indices)

    if declared_inputs is not None:
        input_name_set = set(input_names)
        unknown_inputs = [
            name for name in declared_inputs if name not in input_name_set
        ]
        if unknown_inputs:
            raise InputError(
                f"line {raw.header_line}: declared input columns {unknown_inputs!r} do not match table inputs {input_names!r}"
            )

    parsed_inputs_per_col: list[list[CellPred]] = [[] for _ in input_indices]
    parsed_outputs_per_row: list[tuple[str, ...]] = []

    for row_line, cells in raw.rows:
        for pos, col_idx in enumerate(input_indices):
            pred = _parse_cell_predicate(cells[col_idx], row_line, raw.headers[col_idx])
            parsed_inputs_per_col[pos].append(pred)
        out_vals: list[str] = []
        for col_idx in output_indices:
            out_val = cells[col_idx].strip()
            if not out_val:
                raise InputError(
                    f"line {row_line} column {raw.headers[col_idx]!r}: empty output cell"
                )
            out_vals.append(out_val)
        parsed_outputs_per_row.append(tuple(out_vals))

    columns: list[ColumnSpec] = []
    for pos, col_name in enumerate(input_names):
        if declared_inputs is not None and col_name in declared_inputs:
            domain = declared_inputs[col_name]
        else:
            domain = _infer_column_domain(
                col_name, parsed_inputs_per_col[pos], raw.header_line
            )
        for row_idx, pred in enumerate(parsed_inputs_per_col[pos]):
            row_line = raw.rows[row_idx][0]
            parsed_inputs_per_col[pos][row_idx] = _normalize_and_validate_pred(
                pred, domain, row_line, col_name
            )
        columns.append(ColumnSpec(name=col_name, domain=domain))

    rows = tuple(
        DecisionRow(
            line=raw.rows[r][0],
            row_num=r + 1,
            inputs=tuple(
                parsed_inputs_per_col[c][r] for c in range(len(input_indices))
            ),
            outputs=parsed_outputs_per_row[r],
        )
        for r in range(len(raw.rows))
    )

    return DecisionTable(
        table_index=raw.table_index,
        header_line=raw.header_line,
        hit_policy=hit_policy,
        inputs=tuple(columns),
        outputs=output_names,
        rows=rows,
    )


def parse_tables(
    text: str,
    *,
    hit_policy: HitPolicy | None = None,
    inputs_spec: str | None = None,
    outputs_spec: str | None = None,
    table_index: int | None = None,
) -> list[DecisionTable]:
    """Extract and validate Markdown decision tables from text."""
    cli_inputs = (
        _parse_inputs_spec(inputs_spec, None) if inputs_spec is not None else None
    )
    cli_outputs = (
        _parse_outputs_spec(outputs_spec, None) if outputs_spec is not None else None
    )
    raw_tables = _extract_raw_tables(text)
    if not raw_tables:
        raise InputError("no Markdown decision tables found")
    if table_index is not None:
        if table_index < 0 or table_index >= len(raw_tables):
            raise InputError(
                f"table index {table_index} out of range (found {len(raw_tables)} tables)"
            )
        selected = [raw_tables[table_index]]
    else:
        selected = raw_tables

    return [
        _build_decision_table(
            raw,
            cli_hit_policy=hit_policy,
            cli_inputs=cli_inputs,
            cli_outputs=cli_outputs,
        )
        for raw in selected
    ]


def _smt_int(value: int) -> str:
    return f"(- {-value})" if value < 0 else str(value)


def _smt_slug(name: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name).strip("_")
    return cleaned[:24] if cleaned else fallback


def _compile_pred(
    var: str, domain: Domain, pred: CellPred, enum_map: dict[str, str]
) -> str:
    if isinstance(pred, Wildcard):
        return "true"
    if isinstance(pred, AllOf):
        parts = [_compile_pred(var, domain, sub, enum_map) for sub in pred.predicates]
        if len(parts) == 1:
            return parts[0]
        return f"(and {' '.join(parts)})"
    if isinstance(pred, Eq):
        if isinstance(domain, BoolDomain):
            return f"(= {var} {pred.value})"
        if isinstance(domain, TriDomain):
            return f"(= {var} tri_{pred.value})"
        if isinstance(domain, IntDomain):
            return f"(= {var} {_smt_int(int(pred.value))})"
        return f"(= {var} {enum_map[pred.value]})"
    if isinstance(pred, Neq):
        eq_expr = _compile_pred(var, domain, Eq(value=pred.value), enum_map)
        return f"(not {eq_expr})"
    if isinstance(pred, OneOf):
        clauses = [
            _compile_pred(var, domain, Eq(value=val), enum_map) for val in pred.values
        ]
        if len(clauses) == 1:
            return clauses[0]
        return f"(or {' '.join(clauses)})"
    if isinstance(pred, IntCmp):
        lit = _smt_int(pred.value)
        if pred.op == "=":
            return f"(= {var} {lit})"
        if pred.op == "!=":
            return f"(not (= {var} {lit}))"
        return f"({pred.op} {var} {lit})"
    if isinstance(pred, IntRange):
        return f"(and (<= {_smt_int(pred.lo)} {var}) (<= {var} {_smt_int(pred.hi)}))"
    raise AssertionError(f"unhandled predicate: {pred!r}")


def _compile_table_context(table: DecisionTable) -> _CompiledTable:
    preamble: list[str] = ["(set-logic ALL)"]
    domain_assertions: list[str] = []
    col_vars: list[str] = []
    var_to_col: dict[str, ColumnSpec] = {}
    enum_to_ctor: list[dict[str, str]] = []
    ctor_to_enum: dict[str, str] = {}

    if any(isinstance(col.domain, TriDomain) for col in table.inputs):
        preamble.append("(declare-datatypes () ((Tri tri_true tri_false tri_unknown)))")

    for idx, col in enumerate(table.inputs):
        var = f"c_{idx}_{_smt_slug(col.name, 'col')}"
        col_vars.append(var)
        var_to_col[var] = col
        dom = col.domain
        if isinstance(dom, BoolDomain):
            preamble.append(f"(declare-const {var} Bool)")
            enum_to_ctor.append({})
        elif isinstance(dom, TriDomain):
            preamble.append(f"(declare-const {var} Tri)")
            enum_to_ctor.append({})
        elif isinstance(dom, IntDomain):
            preamble.append(f"(declare-const {var} Int)")
            if dom.lo is not None:
                domain_assertions.append(f"(assert (<= {_smt_int(dom.lo)} {var}))")
            if dom.hi is not None:
                domain_assertions.append(f"(assert (<= {var} {_smt_int(dom.hi)}))")
            enum_to_ctor.append({})
        else:
            sort_name = f"Enum_{idx}"
            val_map: dict[str, str] = {}
            ctors: list[str] = []
            for v_idx, val in enumerate(dom.values):
                ctor = f"e_{idx}_{v_idx}_{_smt_slug(val, 'v')}"
                val_map[val] = ctor
                ctor_to_enum[ctor] = val
                ctors.append(ctor)
            preamble.append(f"(declare-datatypes () (({sort_name} {' '.join(ctors)})))")
            preamble.append(f"(declare-const {var} {sort_name})")
            enum_to_ctor.append(val_map)

    row_exprs: list[str] = []
    for row in table.rows:
        col_exprs = [
            _compile_pred(col_vars[i], col.domain, row.inputs[i], enum_to_ctor[i])
            for i, col in enumerate(table.inputs)
        ]
        if len(col_exprs) == 1:
            row_exprs.append(col_exprs[0])
        else:
            row_exprs.append(f"(and {' '.join(col_exprs)})")

    return _CompiledTable(
        table=table,
        preamble=tuple(preamble),
        domain_assertions=tuple(domain_assertions),
        col_vars=tuple(col_vars),
        var_to_col=var_to_col,
        enum_to_ctor=tuple(enum_to_ctor),
        ctor_to_enum=ctor_to_enum,
        row_exprs=tuple(row_exprs),
    )


@dataclass(frozen=True)
class _PendingWitnessFinding:
    query: _SmtCheck
    line: int | None
    code: str
    message: str
    unknown_message: str


def _first_prefix_defs(n_rows: int) -> tuple[str, ...]:
    if n_rows < 2:
        return ()
    defs = ["(define-fun _prefix_0 () Bool _row_0)"]
    for k in range(1, n_rows - 1):
        defs.append(f"(define-fun _prefix_{k} () Bool (or _prefix_{k - 1} _row_{k}))")
    return tuple(defs)


def _format_smt_batch(
    ctx: _CompiledTable,
    checks: Sequence[_SmtCheck],
    *,
    timeout_ms: int | None = None,
    extra_defs: Sequence[str] = (),
    include_get_value: bool = False,
    include_labels: bool = False,
) -> str:
    lines: list[str] = []
    if timeout_ms is not None:
        lines.append(f"(set-option :timeout {timeout_ms})")
    lines.extend(ctx.preamble)
    lines.extend(ctx.domain_assertions)
    for i, expr in enumerate(ctx.row_exprs):
        lines.append(f"(define-fun _row_{i} () Bool {expr})")
    lines.extend(extra_defs)
    for check in checks:
        if include_labels and check.label:
            lines.append(f"; {check.label}")
        lines.append("(push 1)")
        lines.extend(check.assertions)
        lines.append("(check-sat)")
        if include_get_value:
            lines.append(f"(get-value ({' '.join(ctx.col_vars)}))")
        lines.append("(pop 1)")
    return "\n".join(lines) + "\n"


def _build_all_checks(ctx: _CompiledTable) -> list[_SmtCheck]:
    table = ctx.table
    checks: list[_SmtCheck] = []
    for i, row in enumerate(table.rows):
        checks.append(
            _SmtCheck(
                kind="row_sat",
                label=f"table {table.table_index} row {row.row_num} premise sat",
                line=row.line,
                assertions=(f"(assert _row_{i})",),
            )
        )

    n_rows = len(table.rows)
    if table.hit_policy == "unique":
        for i in range(n_rows):
            for j in range(i + 1, n_rows):
                checks.append(
                    _SmtCheck(
                        kind="overlap",
                        label=(
                            f"table {table.table_index} rows {table.rows[i].row_num} "
                            f"and {table.rows[j].row_num} overlap"
                        ),
                        line=table.rows[j].line,
                        assertions=(f"(assert (and _row_{i} _row_{j}))",),
                    )
                )
    elif table.hit_policy == "first":
        for k in range(1, n_rows):
            checks.append(
                _SmtCheck(
                    kind="shadowed_row",
                    label=(
                        f"table {table.table_index} row {table.rows[k].row_num} reachability"
                    ),
                    line=table.rows[k].line,
                    assertions=(f"(assert (and _row_{k} (not _prefix_{k - 1})))",),
                )
            )
    elif table.hit_policy == "all":
        for i in range(n_rows):
            for j in range(i + 1, n_rows):
                if table.rows[i].outputs == table.rows[j].outputs:
                    continue
                checks.append(
                    _SmtCheck(
                        kind="conflicting_overlap",
                        label=(
                            f"table {table.table_index} rows {table.rows[i].row_num} "
                            f"and {table.rows[j].row_num} conflicting overlap"
                        ),
                        line=table.rows[j].line,
                        assertions=(f"(assert (and _row_{i} _row_{j}))",),
                    )
                )

    all_disj = (
        "_row_0"
        if n_rows == 1
        else f"(or {' '.join(f'_row_{i}' for i in range(n_rows))})"
    )
    checks.append(
        _SmtCheck(
            kind="gap",
            label=f"table {table.table_index} completeness",
            line=table.header_line,
            assertions=(f"(assert (not {all_disj}))",),
        )
    )
    return checks


def emit_smt2(tables: Sequence[DecisionTable]) -> str:
    """Emit deterministic SMT-LIB2 scripts for all checks across the given tables."""
    sections: list[str] = []
    for table in tables:
        ctx = _compile_table_context(table)
        extra_defs = (
            _first_prefix_defs(len(table.rows)) if table.hit_policy == "first" else ()
        )
        checks = _build_all_checks(ctx)
        sections.append(
            _format_smt_batch(
                ctx,
                checks,
                extra_defs=extra_defs,
                include_get_value=False,
                include_labels=True,
            )
        )
    return "\n(reset)\n\n".join(sections)


def _tokenize_sexpr(text: str) -> list[str]:
    tokens: list[str] = []
    idx = 0
    n = len(text)
    while idx < n:
        ch = text[idx]
        if ch.isspace():
            idx += 1
            continue
        if ch in ("(", ")"):
            tokens.append(ch)
            idx += 1
            continue
        if ch == "|":
            end = text.find("|", idx + 1)
            if end == -1:
                raise SolverError("unclosed quoted SMT symbol in Z3 output")
            tokens.append(text[idx : end + 1])
            idx = end + 1
            continue
        if ch == '"':
            buf = ['"']
            idx += 1
            while idx < n:
                c = text[idx]
                buf.append(c)
                if c == '"' and idx + 1 < n and text[idx + 1] == '"':
                    buf.append('"')
                    idx += 2
                    continue
                if c == '"':
                    idx += 1
                    break
                idx += 1
            else:
                raise SolverError("unclosed string literal in Z3 output")
            tokens.append("".join(buf))
            continue
        start = idx
        while idx < n and not text[idx].isspace() and text[idx] not in ("(", ")"):
            idx += 1
        tokens.append(text[start:idx])
    return tokens


def _parse_sexprs(text: str) -> list[Any]:
    tokens = _tokenize_sexpr(text)
    pos = 0

    def parse_one() -> Any:
        nonlocal pos
        if pos >= len(tokens):
            raise SolverError("unexpected end of Z3 S-expression")
        tok = tokens[pos]
        if tok == "(":
            pos += 1
            items: list[Any] = []
            while pos < len(tokens) and tokens[pos] != ")":
                items.append(parse_one())
            if pos >= len(tokens):
                raise SolverError("unclosed '(' in Z3 S-expression")
            pos += 1
            return items
        if tok == ")":
            raise SolverError("unexpected ')' in Z3 S-expression")
        pos += 1
        return tok

    exprs: list[Any] = []
    while pos < len(tokens):
        exprs.append(parse_one())
    return exprs


def _decode_witness(value_expr: Any, ctx: _CompiledTable) -> dict[str, str]:
    if not isinstance(value_expr, list):
        raise SolverError(
            f"expected S-expression list from get-value, got {value_expr!r}"
        )

    witness: dict[str, str] = {}
    for pair in value_expr:
        if not isinstance(pair, list) or len(pair) != 2:
            raise SolverError(f"malformed get-value entry {pair!r}")
        var_sym, raw_val = pair
        if not isinstance(var_sym, str) or var_sym not in ctx.var_to_col:
            raise SolverError(f"unexpected variable symbol {var_sym!r} in Z3 witness")
        col = ctx.var_to_col[var_sym]
        dom = col.domain
        if isinstance(dom, BoolDomain):
            if raw_val not in ("true", "false"):
                raise SolverError(f"unexpected Bool witness value {raw_val!r}")
            witness[col.name] = raw_val
        elif isinstance(dom, TriDomain):
            tri_map = {
                "tri_true": "true",
                "tri_false": "false",
                "tri_unknown": "unknown",
            }
            if not isinstance(raw_val, str) or raw_val not in tri_map:
                raise SolverError(f"unexpected Tri witness value {raw_val!r}")
            witness[col.name] = tri_map[raw_val]
        elif isinstance(dom, IntDomain):
            if (
                isinstance(raw_val, str)
                and _INT_LITERAL_RE.fullmatch(raw_val) is not None
            ):
                witness[col.name] = str(int(raw_val))
            elif (
                isinstance(raw_val, list)
                and len(raw_val) == 2
                and raw_val[0] == "-"
                and isinstance(raw_val[1], str)
                and raw_val[1].isdigit()
            ):
                witness[col.name] = str(-int(raw_val[1]))
            else:
                raise SolverError(f"unexpected Int witness value {raw_val!r}")
        else:
            if not isinstance(raw_val, str) or raw_val not in ctx.ctor_to_enum:
                raise SolverError(f"unexpected Enum witness value {raw_val!r}")
            witness[col.name] = ctx.ctor_to_enum[raw_val]

    expected_cols = [col.name for col in ctx.table.inputs]
    if set(witness.keys()) != set(expected_cols):
        raise SolverError(
            f"incomplete Z3 witness: expected {expected_cols!r}, got {list(witness.keys())!r}"
        )
    return {name: witness[name] for name in expected_cols}


def _parse_batch_results(
    exprs: Sequence[Any],
    expected_count: int,
    ctx: _CompiledTable,
    *,
    include_get_value: bool,
) -> list[tuple[SmtVerdict, dict[str, str] | None]]:
    idx = 0
    results: list[tuple[SmtVerdict, dict[str, str] | None]] = []
    for _ in range(expected_count):
        if idx >= len(exprs):
            raise SolverError(
                f"expected {expected_count} z3 verdicts, got {len(results)}"
            )
        verdict_raw = exprs[idx]
        idx += 1
        if verdict_raw not in ("sat", "unsat", "unknown"):
            raise SolverError(f"unexpected z3 verdict {verdict_raw!r}")
        verdict: SmtVerdict = verdict_raw
        witness: dict[str, str] | None = None
        if include_get_value and verdict == "sat":
            if idx >= len(exprs):
                raise SolverError(
                    "expected (get-value ...) output after sat, got end of output"
                )
            witness = _decode_witness(exprs[idx], ctx)
            idx += 1
        results.append((verdict, witness))
    if idx != len(exprs):
        raise SolverError(f"unexpected extra S-expressions from z3: {exprs[idx:]!r}")
    return results


def _run_z3_batch(
    ctx: _CompiledTable,
    checks: Sequence[_SmtCheck],
    *,
    timeout_ms: int,
    extra_defs: Sequence[str] = (),
    include_get_value: bool = False,
) -> list[tuple[SmtVerdict, dict[str, str] | None]]:
    if not checks:
        return []
    smt = _format_smt_batch(
        ctx,
        checks,
        timeout_ms=timeout_ms,
        extra_defs=extra_defs,
        include_get_value=include_get_value,
    )
    wall_timeout = max(30.0, (timeout_ms / 1000.0) * max(1, len(checks)) + 15.0)
    try:
        proc = subprocess.run(
            ["z3", "-smt2", "-in"],
            input=smt,
            text=True,
            capture_output=True,
            check=False,
            timeout=wall_timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise SolverError(f"z3 timed out after {wall_timeout:.1f}s") from error
    except OSError as error:
        raise SolverError(f"failed to execute z3: {error}") from error

    combined_lines = (proc.stdout + "\n" + proc.stderr).splitlines()
    error_lines = [
        line.strip() for line in combined_lines if line.lstrip().startswith("(error")
    ]
    if proc.returncode != 0 or error_lines or proc.stderr.strip():
        detail = "; ".join(error_lines) or proc.stderr.strip() or proc.stdout.strip()
        raise SolverError(
            f"z3 exited with status {proc.returncode}: {detail or 'unknown solver error'}"
        )

    exprs = _parse_sexprs(proc.stdout)
    if not exprs:
        raise SolverError("z3 returned empty output")
    return _parse_batch_results(
        exprs, len(checks), ctx, include_get_value=include_get_value
    )


def _format_outputs(outputs: tuple[str, ...]) -> str:
    return ", ".join(outputs)


@dataclass(frozen=True)
class _Phase1Plan:
    checks: list[_SmtCheck]
    extra_defs: list[str]
    gap_idx: int
    guard_idx: int | None
    first_start_idx: int | None


def _append_all_policy_guard(
    table: DecisionTable,
    phase1_checks: list[_SmtCheck],
    extra_defs: list[str],
) -> int | None:
    groups: dict[tuple[str, ...], list[int]] = {}
    for i, row in enumerate(table.rows):
        groups.setdefault(row.outputs, []).append(i)
    if len(groups) < 2:
        return None
    for g, row_idxs in enumerate(groups.values()):
        grp_expr = (
            f"_row_{row_idxs[0]}"
            if len(row_idxs) == 1
            else f"(or {' '.join(f'_row_{idx}' for idx in row_idxs)})"
        )
        extra_defs.append(f"(define-fun _grp_{g} () Bool {grp_expr})")
    sum_terms = " ".join(f"(ite _grp_{g} 1 0)" for g in range(len(groups)))
    guard_idx = len(phase1_checks)
    phase1_checks.append(
        _SmtCheck(
            kind="all_guard",
            label="all_guard",
            line=table.header_line,
            assertions=(f"(assert (>= (+ {sum_terms}) 2))",),
        )
    )
    return guard_idx


def _build_phase1_plan(table: DecisionTable) -> _Phase1Plan:
    n_rows = len(table.rows)
    extra_defs: list[str] = []
    phase1_checks: list[_SmtCheck] = [
        _SmtCheck(
            kind="row_sat",
            label=f"row_{i}",
            line=row.line,
            assertions=(f"(assert _row_{i})",),
        )
        for i, row in enumerate(table.rows)
    ]

    all_disj = (
        "_row_0"
        if n_rows == 1
        else f"(or {' '.join(f'_row_{i}' for i in range(n_rows))})"
    )
    gap_idx = len(phase1_checks)
    phase1_checks.append(
        _SmtCheck(
            kind="gap",
            label="gap",
            line=table.header_line,
            assertions=(f"(assert (not {all_disj}))",),
        )
    )

    guard_idx: int | None = None
    first_start_idx: int | None = None
    if table.hit_policy == "unique" and n_rows >= 2:
        sum_terms = " ".join(f"(ite _row_{i} 1 0)" for i in range(n_rows))
        guard_idx = len(phase1_checks)
        phase1_checks.append(
            _SmtCheck(
                kind="unique_guard",
                label="unique_guard",
                line=table.header_line,
                assertions=(f"(assert (>= (+ {sum_terms}) 2))",),
            )
        )
    elif table.hit_policy == "first" and n_rows >= 2:
        extra_defs.extend(_first_prefix_defs(n_rows))
        first_start_idx = len(phase1_checks)
        for k in range(1, n_rows):
            phase1_checks.append(
                _SmtCheck(
                    kind="shadowed_row",
                    label=f"shadowed_{k}",
                    line=table.rows[k].line,
                    assertions=(f"(assert (and _row_{k} (not _prefix_{k - 1})))",),
                )
            )
    elif table.hit_policy == "all" and n_rows >= 2:
        guard_idx = _append_all_policy_guard(table, phase1_checks, extra_defs)

    return _Phase1Plan(
        checks=phase1_checks,
        extra_defs=extra_defs,
        gap_idx=gap_idx,
        guard_idx=guard_idx,
        first_start_idx=first_start_idx,
    )


def _collect_row_findings(
    table: DecisionTable,
    p1_results: Sequence[tuple[SmtVerdict, dict[str, str] | None]],
) -> tuple[list[TableFinding], set[int], set[int]]:
    row_findings: list[TableFinding] = []
    unsat_rows: set[int] = set()
    unknown_rows: set[int] = set()
    for i, row in enumerate(table.rows):
        verdict = p1_results[i][0]
        if verdict == "unsat":
            unsat_rows.add(i)
            row_findings.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row.line,
                    code="row_unsat",
                    message=f"row {row.row_num} premise is unsatisfiable",
                    witness=None,
                )
            )
        elif verdict == "unknown":
            unknown_rows.add(i)
            row_findings.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row.line,
                    code="unknown",
                    message=f"row {row.row_num} satisfiability returned unknown",
                    witness=None,
                )
            )
    return row_findings, unsat_rows, unknown_rows


def _collect_first_policy_slots(
    table: DecisionTable,
    p1_results: Sequence[tuple[SmtVerdict, dict[str, str] | None]],
    first_start_idx: int,
    unsat_rows: set[int],
    unknown_rows: set[int],
) -> list[TableFinding | _PendingWitnessFinding]:
    slots: list[TableFinding | _PendingWitnessFinding] = []
    for k in range(1, len(table.rows)):
        if k in unsat_rows or k in unknown_rows:
            continue
        verdict = p1_results[first_start_idx + (k - 1)][0]
        row_k = table.rows[k]
        if verdict == "unsat":
            slots.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row_k.line,
                    code="shadowed_row",
                    message=f"row {row_k.row_num} is unreachable (shadowed by earlier rows)",
                    witness=None,
                )
            )
        elif verdict == "unknown":
            slots.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row_k.line,
                    code="unknown",
                    message=f"reachability check for row {row_k.row_num} returned unknown",
                    witness=None,
                )
            )
    return slots


def _collect_overlap_policy_slots(
    ctx: _CompiledTable,
    table: DecisionTable,
    unsat_rows: set[int],
    *,
    timeout_ms: int,
) -> list[TableFinding | _PendingWitnessFinding]:
    is_unique = table.hit_policy == "unique"
    n_rows = len(table.rows)
    pairs = [
        (i, j)
        for i in range(n_rows)
        if i not in unsat_rows
        for j in range(i + 1, n_rows)
        if j not in unsat_rows
        and (is_unique or table.rows[i].outputs != table.rows[j].outputs)
    ]
    pair_checks = [
        _SmtCheck(
            kind="overlap" if is_unique else "conflicting_overlap",
            label=f"pair_{i}_{j}",
            line=table.rows[j].line,
            assertions=(f"(assert (and _row_{i} _row_{j}))",),
        )
        for i, j in pairs
    ]
    p2_results = _run_z3_batch(
        ctx, pair_checks, timeout_ms=timeout_ms, include_get_value=False
    )
    slots: list[TableFinding | _PendingWitnessFinding] = []
    code = "overlap" if is_unique else "conflicting_overlap"
    kind_label = "overlap" if is_unique else "conflicting overlap"
    for (i, j), check, (verdict, _) in zip(pairs, pair_checks, p2_results, strict=True):
        row_i = table.rows[i]
        row_j = table.rows[j]
        unk_msg = f"{kind_label} check for rows {row_i.row_num} and {row_j.row_num} returned unknown"
        if verdict == "sat":
            if is_unique and row_i.outputs == row_j.outputs:
                detail = f"matching outputs ({_format_outputs(row_i.outputs)})"
            else:
                detail = (
                    f"conflicting outputs ({_format_outputs(row_i.outputs)} "
                    f"vs {_format_outputs(row_j.outputs)})"
                )
            msg = (
                f"rows {row_i.row_num} (line {row_i.line}) and "
                f"{row_j.row_num} (line {row_j.line}) overlap with {detail}"
            )
            slots.append(
                _PendingWitnessFinding(
                    query=check,
                    line=row_j.line,
                    code=code,
                    message=msg,
                    unknown_message=unk_msg,
                )
            )
        elif verdict == "unknown":
            slots.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row_j.line,
                    code="unknown",
                    message=unk_msg,
                    witness=None,
                )
            )
    return slots


def _collect_gap_slots(
    table: DecisionTable,
    gap_check: _SmtCheck,
    comp_verdict: SmtVerdict,
) -> list[TableFinding | _PendingWitnessFinding]:
    if comp_verdict == "sat":
        return [
            _PendingWitnessFinding(
                query=gap_check,
                line=table.header_line,
                code="gap",
                message="table does not cover full input domain (completeness gap)",
                unknown_message="completeness check returned unknown",
            )
        ]
    if comp_verdict == "unknown":
        return [
            TableFinding(
                table_index=table.table_index,
                line=table.header_line,
                code="unknown",
                message="completeness check returned unknown",
                witness=None,
            )
        ]
    return []


def _resolve_pending_witnesses(
    ctx: _CompiledTable,
    table: DecisionTable,
    ordered_slots: Sequence[TableFinding | _PendingWitnessFinding],
    *,
    timeout_ms: int,
) -> list[TableFinding]:
    pending = [
        slot for slot in ordered_slots if isinstance(slot, _PendingWitnessFinding)
    ]
    resolved_pending: dict[int, TableFinding] = {}
    if pending:
        p3_results = _run_z3_batch(
            ctx,
            [slot.query for slot in pending],
            timeout_ms=timeout_ms,
            include_get_value=True,
        )
        for slot, (w_verdict, w_dict) in zip(pending, p3_results, strict=True):
            if w_verdict == "unknown":
                resolved_pending[id(slot)] = TableFinding(
                    table_index=table.table_index,
                    line=slot.line,
                    code="unknown",
                    message=slot.unknown_message,
                    witness=None,
                )
            elif w_verdict != "sat" or w_dict is None:
                raise SolverError(
                    f"z3 returned {w_verdict!r} while retrieving witness model"
                )
            else:
                resolved_pending[id(slot)] = TableFinding(
                    table_index=table.table_index,
                    line=slot.line,
                    code=slot.code,
                    message=slot.message,
                    witness=w_dict,
                )

    return [
        entry if isinstance(entry, TableFinding) else resolved_pending[id(entry)]
        for entry in ordered_slots
    ]


def verify_table(
    table: DecisionTable, *, timeout_ms: int = DEFAULT_TIMEOUT_MS
) -> list[TableFinding]:
    """Run Z3 satisfiability, policy, and completeness checks on one decision table."""
    if timeout_ms < 1:
        raise InputError(f"timeout_ms must be >= 1, got {timeout_ms}")

    ctx = _compile_table_context(table)
    plan = _build_phase1_plan(table)
    p1_results = _run_z3_batch(
        ctx,
        plan.checks,
        timeout_ms=timeout_ms,
        extra_defs=plan.extra_defs,
        include_get_value=False,
    )

    row_findings, unsat_rows, unknown_rows = _collect_row_findings(table, p1_results)

    policy_slots: list[TableFinding | _PendingWitnessFinding] = []
    if table.hit_policy == "first" and plan.first_start_idx is not None:
        policy_slots = _collect_first_policy_slots(
            table, p1_results, plan.first_start_idx, unsat_rows, unknown_rows
        )
    elif (
        table.hit_policy in ("unique", "all")
        and plan.guard_idx is not None
        and p1_results[plan.guard_idx][0] in ("sat", "unknown")
    ):
        policy_slots = _collect_overlap_policy_slots(
            ctx, table, unsat_rows, timeout_ms=timeout_ms
        )

    comp_slots = _collect_gap_slots(
        table, plan.checks[plan.gap_idx], p1_results[plan.gap_idx][0]
    )
    resolved_slots = _resolve_pending_witnesses(
        ctx, table, (*policy_slots, *comp_slots), timeout_ms=timeout_ms
    )
    return [*row_findings, *resolved_slots]


def _format_domain(domain: Domain) -> str:
    if isinstance(domain, BoolDomain):
        return "bool"
    if isinstance(domain, TriDomain):
        return "tri"
    if isinstance(domain, IntDomain):
        if domain.lo is None and domain.hi is None:
            return "int"
        lo_str = "" if domain.lo is None else str(domain.lo)
        hi_str = "" if domain.hi is None else str(domain.hi)
        return f"int({lo_str}..{hi_str})"
    return f"enum({', '.join(domain.values)})"


def _finding_to_dict(finding: TableFinding) -> dict[str, Any]:
    return {
        "table_index": finding.table_index,
        "line": finding.line,
        "code": finding.code,
        "message": finding.message,
        "witness": finding.witness,
    }


def _format_json_report(
    source: str,
    reports: Sequence[tuple[DecisionTable, list[TableFinding]]],
) -> str:
    all_findings = [f for _, findings in reports for f in findings]
    ok = not all_findings
    payload: dict[str, Any] = {
        "ok": ok,
        "status": "verified" if ok else "failed",
        "path": source,
        "tables": [
            {
                "table_index": table.table_index,
                "header_line": table.header_line,
                "hit_policy": table.hit_policy,
                "inputs": [
                    {"name": col.name, "domain": _format_domain(col.domain)}
                    for col in table.inputs
                ],
                "outputs": list(table.outputs),
                "row_count": len(table.rows),
                "findings": [_finding_to_dict(f) for f in findings],
            }
            for table, findings in reports
        ],
        "findings": [_finding_to_dict(f) for f in all_findings],
    }
    return json.dumps(payload, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        metavar="PATH",
        help="Markdown file path or '-' for standard input",
    )
    parser.add_argument(
        "--hit-policy",
        choices=("unique", "first", "all"),
        default=None,
        help="override table hit policy (default: comment metadata or 'unique')",
    )
    parser.add_argument(
        "--inputs",
        dest="inputs_spec",
        default=None,
        help="override input column domains (e.g. 'member:bool,age:int(0..120)')",
    )
    parser.add_argument(
        "--outputs",
        dest="outputs_spec",
        default=None,
        help="comma-separated output column names",
    )
    parser.add_argument(
        "--table-index",
        type=int,
        default=None,
        help="0-based index of a single Markdown table to verify",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit JSON verification report",
    )
    parser.add_argument(
        "--emit-smt2",
        action="store_true",
        help="emit deterministic SMT-LIB2 scripts to stdout without invoking z3",
    )
    parser.add_argument(
        "--timeout-ms",
        type=int,
        default=DEFAULT_TIMEOUT_MS,
        help=f"per-query Z3 timeout in milliseconds (default: {DEFAULT_TIMEOUT_MS})",
    )
    args = parser.parse_args(argv)

    try:
        if args.timeout_ms < 1:
            raise InputError(f"--timeout-ms must be >= 1, got {args.timeout_ms}")
        if args.table_index is not None and args.table_index < 0:
            raise InputError(f"--table-index must be >= 0, got {args.table_index}")
        text = _read_source_text(args.path)
        tables = parse_tables(
            text,
            hit_policy=args.hit_policy,
            inputs_spec=args.inputs_spec,
            outputs_spec=args.outputs_spec,
            table_index=args.table_index,
        )
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.emit_smt2:
        sys.stdout.write(emit_smt2(tables))
        return 0

    if shutil.which("z3") is None:
        if args.as_json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "status": "unavailable",
                        "error": "z3 executable not found on PATH",
                        "path": args.path,
                        "tables": [],
                        "findings": [],
                    },
                    indent=2,
                )
            )
        else:
            print("error: z3 executable not found on PATH", file=sys.stderr)
        return 2

    reports: list[tuple[DecisionTable, list[TableFinding]]] = []
    try:
        for table in tables:
            findings = verify_table(table, timeout_ms=args.timeout_ms)
            reports.append((table, findings))
    except (InputError, SolverError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.as_json:
        print(_format_json_report(args.path, reports))
    else:
        for table, findings in reports:
            if not findings:
                print(
                    f"PASS {args.path} (table {table.table_index}: "
                    f"{table.hit_policy}, {len(table.rows)} rows)"
                )
            else:
                for finding in findings:
                    loc = (
                        f"{args.path}:{finding.line}"
                        if finding.line is not None
                        else args.path
                    )
                    witness_suffix = (
                        f" witness={json.dumps(finding.witness, sort_keys=True)}"
                        if finding.witness is not None
                        else ""
                    )
                    print(
                        f"{loc}: [{finding.code}] (table {finding.table_index}) "
                        f"{finding.message}{witness_suffix}"
                    )

    return 0 if all(not findings for _, findings in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
