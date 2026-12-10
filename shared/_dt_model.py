"""Shared immutable AST, domain types, and result models for Markdown decision tables."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from _preflight_io import (
    MAX_BYTES as MAX_BYTES,
    IoError,
    read_source_text as _io_read_source_text,
)

HitPolicy = Literal["unique", "first", "all"]
IntCmpOp = Literal["<", "<=", ">", ">=", "=", "!="]
FindingCode = Literal[
    "overlap",
    "conflicting_overlap",
    "gap",
    "shadowed_row",
    "row_unsat",
    "unknown",
]

DEFAULT_TIMEOUT_MS = 5000
DEFAULT_MAX_STEPS = 200_000

_INT_LITERAL_RE = re.compile(r"^-?(?:0|[1-9]\d*|0\d+)$")
_INT_RANGE_RE = re.compile(r"^(-?(?:0|[1-9]\d*|0\d+))\.\.(-?(?:0|[1-9]\d*|0\d+))$")
_DOMAIN_INT_BOUNDS_RE = re.compile(r"^int\((-?\d+)?\.\.(-?\d+)?\)$", re.IGNORECASE)
_DOMAIN_ENUM_RE = re.compile(r"^enum\((.*)\)$", re.IGNORECASE)
_ENUM_LITERAL_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_META_START_RE = re.compile(
    r"^<!--\s*decision-table\s*:(.*)$", re.DOTALL | re.IGNORECASE
)
_KEY_START_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=")
_SEPARATOR_CELL_RE = re.compile(r"^:?-{1,}:?$")

_VALID_DIRECTIVE_KEYS = frozenset({"hit_policy", "inputs", "outputs"})
_BOOL_LITERALS = frozenset({"true", "false"})
_TRI_LITERALS = frozenset({"true", "false", "unknown"})
_DISALLOWED_BARE_WORDS = frozenset({"and", "or", "not", "xor", "null", "none"})


class InputError(Exception):
    """Raised when an input file, Markdown table, metadata, or predicate is invalid."""


def read_source_text(source: str) -> str:
    """Read UTF-8 text from a regular file path or '-' stdin within MAX_BYTES."""
    try:
        return _io_read_source_text(source, max_bytes=MAX_BYTES)
    except IoError as error:
        raise InputError(str(error)) from error


@dataclass(frozen=True)
class BoolDomain:
    kind: Literal["bool"] = "bool"


@dataclass(frozen=True)
class TriDomain:
    kind: Literal["tri"] = "tri"


@dataclass(frozen=True)
class IntDomain:
    lo: int | None = None
    hi: int | None = None
    kind: Literal["int"] = "int"

    def __post_init__(self) -> None:
        if self.lo is not None and self.hi is not None and self.lo > self.hi:
            raise InputError(
                f"int domain lower bound exceeds upper bound: {self.lo} > {self.hi}"
            )


@dataclass(frozen=True)
class EnumDomain:
    values: tuple[str, ...]
    kind: Literal["enum"] = "enum"

    def __post_init__(self) -> None:
        if not self.values:
            raise InputError("enum domain must contain at least one value")
        if len(set(self.values)) != len(self.values):
            raise InputError(f"duplicate enum domain values: {self.values!r}")


Domain = BoolDomain | TriDomain | IntDomain | EnumDomain


@dataclass(frozen=True)
class Wildcard:
    kind: Literal["wildcard"] = "wildcard"


@dataclass(frozen=True)
class Eq:
    value: str
    kind: Literal["eq"] = "eq"


@dataclass(frozen=True)
class Neq:
    value: str
    kind: Literal["neq"] = "neq"


@dataclass(frozen=True)
class OneOf:
    values: tuple[str, ...]
    kind: Literal["one_of"] = "one_of"


@dataclass(frozen=True)
class IntCmp:
    op: IntCmpOp
    value: int
    kind: Literal["int_cmp"] = "int_cmp"


@dataclass(frozen=True)
class IntRange:
    lo: int
    hi: int
    kind: Literal["int_range"] = "int_range"

    def __post_init__(self) -> None:
        if self.lo > self.hi:
            raise InputError(
                f"int range lower bound exceeds upper bound: {self.lo} > {self.hi}"
            )


@dataclass(frozen=True)
class AllOf:
    predicates: tuple[CellPred, ...]
    kind: Literal["all_of"] = "all_of"


CellPred = Wildcard | Eq | Neq | OneOf | IntCmp | IntRange | AllOf


@dataclass(frozen=True)
class ColumnSpec:
    name: str
    domain: Domain


@dataclass(frozen=True)
class DecisionRow:
    line: int
    row_num: int
    inputs: tuple[CellPred, ...]
    outputs: tuple[str, ...]


@dataclass(frozen=True)
class DecisionTable:
    table_index: int
    header_line: int
    hit_policy: HitPolicy
    inputs: tuple[ColumnSpec, ...]
    outputs: tuple[str, ...]
    rows: tuple[DecisionRow, ...]


@dataclass(frozen=True)
class TableFinding:
    table_index: int
    line: int | None
    code: FindingCode
    message: str
    witness: dict[str, str] | None = None


@dataclass(frozen=True)
class TableResult:
    table: DecisionTable
    findings: tuple[TableFinding, ...]


@dataclass(frozen=True)
class RawTable:
    table_index: int
    header_line: int
    headers: tuple[str, ...]
    double_pipe_split: int | None
    rows: tuple[tuple[int, tuple[str, ...]], ...]
    comment_meta: tuple[int, str] | None


@dataclass(frozen=True)
class CommentMeta:
    line: int
    hit_policy: HitPolicy | None
    inputs: dict[str, Domain] | None
    outputs: tuple[str, ...] | None


def read_regular_text(path: Path) -> str:
    """Convenience wrapper reading a Path safely as UTF-8."""
    return read_source_text(str(path))
