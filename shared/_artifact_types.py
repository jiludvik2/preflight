"""Shared constants, data types, and safe file reader for Preflight artifact checks."""

from __future__ import annotations

from dataclasses import dataclass, field
import errno
import os
from pathlib import Path
import re
import stat

MAX_BYTES = 2 * 1024 * 1024

ALLOWED_TYPES = frozenset(
    {
        "requirements",
        "domain-model",
        "domain-workflow",
        "architecture",
        "adr",
        "design",
        "api-contract",
        "roadmap",
        "design-amendment",
    }
)
STANDARD_STATUSES = frozenset({"proposed", "accepted", "superseded"})
AMENDMENT_STATUSES = frozenset({"proposed", "rejected", "incorporated"})

ID_PATTERNS: dict[str, re.Pattern[str]] = {
    "requirements": re.compile(r"^REQUIREMENTS-\d{3,}$"),
    "architecture": re.compile(r"^ARCH-\d{3,}$"),
    "adr": re.compile(r"^ADR-\d{3,}$"),
    "design": re.compile(r"^DESIGN-\d{3,}$"),
    "api-contract": re.compile(r"^API-\d{3,}$"),
    "roadmap": re.compile(r"^ROADMAP-\d{3,}$"),
    "design-amendment": re.compile(r"^DESIGN-\d{3,}-AMENDMENT-\d{3,}$"),
}
NO_ID_TYPES = frozenset({"domain-model", "domain-workflow"})
DESIGN_ID_PATTERN = re.compile(r"^DESIGN-\d{3,}$")
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PLACEHOLDER_PATTERN = re.compile(r"<[^<>\n]+>")

KNOWN_KEYS = frozenset(
    {
        "type",
        "status",
        "id",
        "design_id",
        "affected_scopes",
        "contract_paths",
        "revision",
        "based_on_revision",
        "based_on_ref",
        "incorporated_revision",
        "accepted_on",
        "acceptance_ref",
        "supersedes",
        "superseded_by",
        "supersession_reason",
    }
)

REQUIRED_ADR_HEADINGS: tuple[str, ...] = (
    "Context",
    "Requirements",
    "Alternatives",
    "Decision",
    "Justification",
    "Consequences",
    "Verification",
    "References",
)

NULL_LITERALS = frozenset({"null", "Null", "NULL", "~", "None"})
BOOL_LITERALS = frozenset({"true", "false", "True", "False", "TRUE", "FALSE"})
UNQUOTED_SPECIAL_STARTS = frozenset(
    {"{", "}", "[", "]", "|", ">", "&", "*", "!", "%", "@", "`"}
)
DOUBLE_QUOTE_ESCAPES: dict[str, str] = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "0": "\0",
}

FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
ADR_H2_RE = re.compile(r"^ {0,3}##(?:\s+(.*?))?\s*$")
REQ_HEADING_RE = re.compile(r"^ {0,3}#{2,6}\s+(?:\*\*)?(REQ-\d+-\d+)\b")
REQ_BULLET_RE = re.compile(
    r"^\s*[-*]\s+(?:\*\*)?(REQ-\d+-\d+)(?:\*\*)?\s*[:.-](?:\*\*)?(?:\s|$)"
)
REQ_ID_RE = re.compile(r"\b(REQ-\d+-\d+)\b")
HEADING_RE = re.compile(r"^ {0,3}#{1,6}\s+(.*?)\s*(?:#+\s*)?$")
ACCEPTANCE_HEADING_RE = re.compile(r"\b(?:acceptance|verification)\b", re.IGNORECASE)
DOC_ID_REF_RE = re.compile(
    r"\b(?:ADR|ARCH|DESIGN|REQUIREMENTS|API|ROADMAP)-\d{3,}\b(?!-AMENDMENT-)"
)
_SKIP_SCAN_DIRS = frozenset({".git", ".venv", "node_modules", "__pycache__"})


class InputError(Exception):
    """Raised when an input path cannot be safely opened or decoded as UTF-8."""


@dataclass(frozen=True)
class Finding:
    path: str
    line: int | None
    message: str


@dataclass(frozen=True)
class FileReport:
    path: str
    doc_type: str | None
    status: str | None
    findings: tuple[Finding, ...]


@dataclass(frozen=True)
class CrossArtifactDoc:
    path: str
    doc_type: str | None
    doc_id: str | None
    status: str | None
    supersedes: tuple[str, ...] = ()
    superseded_by: tuple[str, ...] = ()
    based_on_ref: str | None = None
    contract_paths: tuple[str, ...] = ()
    defined_reqs: dict[str, int] = field(default_factory=dict)
    body_lines: tuple[tuple[int, str], ...] = ()
    field_lines: dict[str, int] = field(default_factory=dict)
    resolved_path: Path | None = None


@dataclass(frozen=True)
class _ParsedScalar:
    value: str
    quoted: bool
    line: int


@dataclass(frozen=True)
class _ParsedField:
    key: str
    line: int
    scalar: _ParsedScalar | None = None
    items: tuple[_ParsedScalar, ...] | None = None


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
