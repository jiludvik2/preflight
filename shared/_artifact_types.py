"""Shared constants, types, and PyYAML frontmatter node parser for artifact checks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from _preflight_io import (
    MAX_BYTES as MAX_BYTES,
    IoError,
    read_regular_text as _io_read_regular_text,
    yaml_error_summary,
)

try:
    import yaml as _yaml
except ImportError:  # pragma: no cover
    _yaml_present = False
else:
    _yaml_present = True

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
PLACEHOLDER_PATTERN = re.compile(r"<[A-Za-z0-9_](?:[^<>\n]*[A-Za-z0-9_?.])?>")
_STRICT_INT_RE = re.compile(r"^(?:0|-?[1-9]\d*)$")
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
        "open_questions",
        "premises",
        "recommended_by",
    }
)
REQUIRED_ADR_HEADINGS = (
    "Context",
    "Requirements",
    "Alternatives",
    "Decision",
    "Justification",
    "Consequences",
    "Verification",
    "References",
)
_NULL_LITERALS = frozenset({"null", "Null", "NULL", "~", "None"})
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
SKIP_SCAN_DIRS = frozenset({".git", ".venv", "node_modules", "__pycache__"})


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
    design_id: str | None = None
    revision: int | None = None
    based_on_revision: int | None = None
    incorporated_revision: int | None = None
    premises: tuple[str, ...] = ()


@dataclass(frozen=True)
class ParsedScalar:
    value: str
    quoted: bool
    is_null: bool
    is_int: bool
    line: int


@dataclass(frozen=True)
class ParsedField:
    key: str
    line: int
    scalar: ParsedScalar | None = None
    items: tuple[ParsedScalar, ...] | None = None


@dataclass(frozen=True)
class FrontmatterResult:
    fields: dict[str, ParsedField]
    invalid_keys: dict[str, int]
    body_text: str
    body_start_line: int
    findings: tuple[Finding, ...]
    ok: bool


def read_regular_text(path: Path) -> str:
    """Read UTF-8 text from a regular, non-symlink file within MAX_BYTES."""
    try:
        return _io_read_regular_text(path, max_bytes=MAX_BYTES)
    except IoError as error:
        raise InputError(str(error)) from error


def _node_line(node: object) -> int:
    return int(getattr(getattr(node, "start_mark", None), "line", 0)) + 2


def _scalar(node: object) -> ParsedScalar | None:
    if not _yaml_present or not isinstance(node, _yaml.ScalarNode):
        return None
    line = int(node.start_mark.line) + 2
    quoted = getattr(node, "style", None) in ('"', "'")
    raw, tag = str(node.value), str(node.tag)
    is_null = not quoted and (
        tag == "tag:yaml.org,2002:null" or raw in _NULL_LITERALS or raw == ""
    )
    is_int = (
        not quoted
        and tag == "tag:yaml.org,2002:int"
        and _STRICT_INT_RE.fullmatch(raw) is not None
    )
    return ParsedScalar(raw, quoted, is_null, is_int, line)


def _record_entry(
    pair: tuple[object, object],
    path: str,
    fields: dict[str, ParsedField],
    invalid: dict[str, int],
    findings: list[Finding],
) -> None:
    k_node, v_node = pair
    if (
        not isinstance(k_node, _yaml.ScalarNode)
        or k_node.tag != "tag:yaml.org,2002:str"
    ):
        findings.append(
            Finding(
                path,
                _node_line(k_node),
                "frontmatter mapping keys must be strings (unsupported YAML syntax)",
            )
        )
        return
    key, line = str(k_node.value), _node_line(k_node)
    if key in fields or key in invalid:
        invalid.setdefault(key, line)
        findings.append(Finding(path, line, f"duplicate frontmatter key {key!r}"))
        return
    if isinstance(v_node, _yaml.MappingNode):
        invalid[key] = line
        findings.append(
            Finding(
                path,
                line,
                f"frontmatter key {key!r} uses a nested mapping (unsupported YAML syntax)",
            )
        )
    elif isinstance(v_node, _yaml.SequenceNode):
        items = [_scalar(el) for el in list(v_node.value)]
        if any(item is None for item in items):
            invalid[key] = line
            findings.append(
                Finding(
                    path,
                    _node_line(v_node),
                    f"frontmatter list key {key!r} contains non-scalar item (unsupported YAML syntax; quote strings containing ': ')",
                )
            )
            return
        fields[key] = ParsedField(
            key, line, items=tuple(i for i in items if i is not None)
        )
    elif (sc := _scalar(v_node)) is None:
        invalid[key] = line
        findings.append(
            Finding(path, line, f"frontmatter key {key!r} uses unsupported YAML syntax")
        )
    else:
        fields[key] = ParsedField(key, line, scalar=sc)


def parse_frontmatter(text: str, path_str: str) -> FrontmatterResult:
    """Parse YAML frontmatter boundaries and extract shallow node-annotated fields."""
    if not _yaml_present:
        raise InputError("PyYAML is required to parse artifact YAML frontmatter")
    lines = [ln.rstrip("\r") for ln in text.split("\n")]
    if not lines or lines[0] != "---":
        err = Finding(
            path_str, 1, "missing opening frontmatter delimiter '---' on line 1"
        )
        return FrontmatterResult({}, {}, "", 1, (err,), ok=False)
    end_idx = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
    if end_idx is None:
        err = Finding(path_str, 1, "unclosed YAML frontmatter (missing closing '---')")
        return FrontmatterResult({}, {}, "", 1, (err,), ok=False)
    fm_text = "\n".join(lines[1:end_idx])
    body_text, body_start = "\n".join(lines[end_idx + 1 :]), end_idx + 2
    root: object | None = None
    if fm_text.strip():
        try:
            root = _yaml.compose(fm_text)
        except _yaml.YAMLError as error:
            mark = getattr(error, "problem_mark", None)
            ln = int(getattr(mark, "line", 0)) + 2 if mark is not None else 2
            err = Finding(
                path_str,
                ln,
                f"unsupported YAML syntax in frontmatter ({yaml_error_summary(error)})",
            )
            return FrontmatterResult({}, {}, body_text, body_start, (err,), ok=False)
        if root is not None and not isinstance(root, _yaml.MappingNode):
            err = Finding(path_str, 2, "frontmatter root must be a YAML mapping")
            return FrontmatterResult({}, {}, body_text, body_start, (err,), ok=False)
    fields: dict[str, ParsedField] = {}
    invalid: dict[str, int] = {}
    findings: list[Finding] = []
    if isinstance(root, _yaml.MappingNode):
        for pair in list(root.value):
            _record_entry(pair, path_str, fields, invalid, findings)
    return FrontmatterResult(
        fields, invalid, body_text, body_start, tuple(findings), ok=True
    )
