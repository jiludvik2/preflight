"""Shared domain/predicate dataclasses, regexes, and bounded text readers."""

from __future__ import annotations

from dataclasses import dataclass
import errno
import os
from pathlib import Path
import re
import stat
import sys
from typing import Literal, TypeAlias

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


def read_regular_text(path: Path, *, max_bytes: int = MAX_BYTES) -> str:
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
        if st.st_size > max_bytes:
            raise InputError(f"cannot read {path}: file exceeds {max_bytes} bytes")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            data = stream.read(max_bytes + 1)
    except OSError as error:
        raise InputError(f"cannot read {path}: {error}") from error
    finally:
        if fd >= 0:
            os.close(fd)
    if len(data) > max_bytes:
        raise InputError(f"cannot read {path}: file exceeds {max_bytes} bytes")
    try:
        return data.decode("utf-8")
    except UnicodeError as error:
        raise InputError(f"cannot decode UTF-8 in {path}: {error}") from error


def read_stdin_text(*, max_bytes: int = MAX_BYTES) -> str:
    """Read UTF-8 text from standard input within MAX_BYTES."""
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is not None:
        data = buffer.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise InputError(f"cannot read stdin: input exceeds {max_bytes} bytes")
        try:
            return bytes(data).decode("utf-8")
        except UnicodeError as error:
            raise InputError(f"cannot decode UTF-8 from stdin: {error}") from error
    text = sys.stdin.read(max_bytes + 1)
    if len(text.encode("utf-8")) > max_bytes:
        raise InputError(f"cannot read stdin: input exceeds {max_bytes} bytes")
    return text


def _read_source_text(source: str, *, max_bytes: int = MAX_BYTES) -> str:
    if source == "-":
        return read_stdin_text(max_bytes=max_bytes)
    return read_regular_text(Path(source), max_bytes=max_bytes)
