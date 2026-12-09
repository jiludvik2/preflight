#!/usr/bin/env python3
"""Mechanically validate Preflight artifact frontmatter, ADR headings, and requirement IDs."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
import errno
import json
import os
from pathlib import Path, PureWindowsPath
import posixpath
import re
import stat
import subprocess
import sys
from typing import Any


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


def _valid_comment_tail(tail: str) -> bool:
    if not tail:
        return True
    if not tail[0].isspace():
        return False
    stripped = tail.strip()
    return not stripped or stripped.startswith("#")


def _scan_single_quoted(raw: str, start: int) -> tuple[str, int] | str:
    chars: list[str] = []
    idx = start + 1
    while idx < len(raw):
        ch = raw[idx]
        if ch == "'":
            if idx + 1 < len(raw) and raw[idx + 1] == "'":
                chars.append("'")
                idx += 2
                continue
            return "".join(chars), idx + 1
        chars.append(ch)
        idx += 1
    return "unclosed single-quoted string"


def _scan_double_quoted(raw: str, start: int) -> tuple[str, int] | str:
    chars: list[str] = []
    idx = start + 1
    while idx < len(raw):
        ch = raw[idx]
        if ch == "\\":
            if idx + 1 >= len(raw):
                return "unterminated escape sequence in double-quoted string"
            esc = raw[idx + 1]
            decoded = DOUBLE_QUOTE_ESCAPES.get(esc)
            if decoded is None:
                return f"unsupported escape sequence '\\{esc}' in double-quoted string"
            chars.append(decoded)
            idx += 2
            continue
        if ch == '"':
            return "".join(chars), idx + 1
        chars.append(ch)
        idx += 1
    return "unclosed double-quoted string"


def _parse_scalar(
    raw: str, line_no: int, *, context: str
) -> tuple[_ParsedScalar | None, str | None]:
    text = raw.strip()
    if not text:
        return None, f"empty value for {context}"
    if text[0] in ("'", '"'):
        scanned = (
            _scan_single_quoted(text, 0)
            if text[0] == "'"
            else _scan_double_quoted(text, 0)
        )
        if isinstance(scanned, str):
            return None, f"{scanned} in {context}"
        value, end_idx = scanned
        if not _valid_comment_tail(text[end_idx:]):
            return (
                None,
                f"unexpected trailing characters after quoted value in {context}",
            )
        if not value.strip():
            return None, f"empty value for {context}"
        placeholder = PLACEHOLDER_PATTERN.search(value)
        if placeholder is not None:
            return None, f"unresolved placeholder {placeholder.group(0)!r} in {context}"
        return _ParsedScalar(value=value, quoted=True, line=line_no), None

    uncommented = re.sub(r"[ \t]+#.*$", "", text).strip()
    if not uncommented or uncommented.startswith("#"):
        return None, f"empty or null value for {context}"
    if uncommented in NULL_LITERALS:
        return (
            None,
            f"null value {uncommented!r} is not allowed for {context}; omit inapplicable fields",
        )
    if uncommented in BOOL_LITERALS:
        return None, f"boolean value {uncommented!r} is not allowed for {context}"
    if uncommented[0] in UNQUOTED_SPECIAL_STARTS:
        return None, f"unsupported YAML syntax {uncommented!r} in {context}"
    if ": " in uncommented or ":\t" in uncommented or uncommented.endswith(":"):
        return None, f"nested mapping or unquoted colon-space in {context}"
    placeholder = PLACEHOLDER_PATTERN.search(uncommented)
    if placeholder is not None:
        return None, f"unresolved placeholder {placeholder.group(0)!r} in {context}"
    return _ParsedScalar(value=uncommented, quoted=False, line=line_no), None


def _parse_inline_list(
    raw: str, line_no: int, key: str
) -> tuple[tuple[_ParsedScalar, ...] | None, list[str]]:
    text = raw.strip()
    tokens: list[str] = []
    current: list[str] = []
    idx = 1
    closed = False
    while idx < len(text):
        ch = text[idx]
        if ch in ("'", '"'):
            scanned = (
                _scan_single_quoted(text, idx)
                if ch == "'"
                else _scan_double_quoted(text, idx)
            )
            if isinstance(scanned, str):
                return None, [f"{scanned} in key {key!r}"]
            _, end_idx = scanned
            current.append(text[idx:end_idx])
            idx = end_idx
            continue
        if ch in ("[", "{", "}"):
            return None, [f"nested YAML flow collection is not allowed in key {key!r}"]
        if ch == "]":
            tokens.append("".join(current))
            if not _valid_comment_tail(text[idx + 1 :]):
                return None, [
                    f"unexpected trailing characters after inline list in key {key!r}"
                ]
            closed = True
            break
        if ch == ",":
            tokens.append("".join(current))
            current = []
            idx += 1
            continue
        current.append(ch)
        idx += 1

    if not closed:
        return None, [f"unclosed inline list in key {key!r}"]
    if len(tokens) == 1 and not tokens[0].strip():
        return None, [f"empty list is not allowed for key {key!r}"]
    items: list[_ParsedScalar] = []
    errors: list[str] = []
    for token in tokens:
        if not token.strip():
            errors.append(f"empty list item in key {key!r}")
            continue
        scalar, err = _parse_scalar(token, line_no, context=f"list item in key {key!r}")
        if err is not None or scalar is None:
            errors.append(err or f"invalid list item in key {key!r}")
            continue
        items.append(scalar)
    if errors:
        return None, errors
    return tuple(items), []


def _parse_mapping_line(line: str) -> tuple[str, str] | None:
    if line[0] in ("'", '"'):
        scanned = (
            _scan_single_quoted(line, 0)
            if line[0] == "'"
            else _scan_double_quoted(line, 0)
        )
        if isinstance(scanned, str):
            return None
        key, end_idx = scanned
        if not key or not key.strip():
            return None
        match = re.fullmatch(r"[ \t]*:(?:[ \t]+(.*)|[ \t]*)", line[end_idx:])
        if match is None:
            return None
        return key, (match.group(1) or "").strip()

    match = re.match(r"^([^\s:#][^:#]*?)[ \t]*:(?:[ \t]+(.*)|[ \t]*)$", line)
    if match is None:
        return None
    key = match.group(1).rstrip()
    rest = (match.group(2) or "").strip()
    return key, rest


@dataclass
class _FrontmatterState:
    path_str: str
    fields: dict[str, _ParsedField] = field(default_factory=dict)
    invalid_keys: dict[str, int] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    active_key: str | None = None
    active_line: int = 0
    active_indent: int | None = None
    active_items: list[_ParsedScalar] = field(default_factory=list)
    active_error: bool = False


def _find_frontmatter_close(
    lines: list[str], path_str: str, findings: list[Finding]
) -> int | None:
    if not lines or lines[0] != "---":
        findings.append(
            Finding(
                path=path_str,
                line=1,
                message="missing opening frontmatter delimiter '---' on line 1",
            )
        )
        return None
    for idx in range(1, len(lines)):
        if lines[idx] == "---":
            return idx
    findings.append(
        Finding(
            path=path_str,
            line=1,
            message="unclosed YAML frontmatter (missing closing '---')",
        )
    )
    return None


def _flush_active_list(state: _FrontmatterState) -> None:
    if state.active_key is None:
        return
    if not state.active_items:
        if not state.active_error:
            state.findings.append(
                Finding(
                    path=state.path_str,
                    line=state.active_line,
                    message=f"empty value or list for key {state.active_key!r}",
                )
            )
        state.invalid_keys[state.active_key] = state.active_line
    elif state.active_error:
        state.invalid_keys[state.active_key] = state.active_line
    else:
        state.fields[state.active_key] = _ParsedField(
            key=state.active_key,
            line=state.active_line,
            items=tuple(state.active_items),
        )
    state.active_key = None
    state.active_line = 0
    state.active_indent = None
    state.active_items = []
    state.active_error = False


def _consume_active_list_line(
    state: _FrontmatterState, line: str, line_no: int
) -> bool:
    if state.active_key is None:
        return False
    list_match = re.match(r"^( *)-(?:[ \t]+(.*)|[ \t]*)$", line)
    if list_match is None:
        return False
    indent = len(list_match.group(1))
    if state.active_indent is None:
        state.active_indent = indent
    elif indent != state.active_indent:
        state.findings.append(
            Finding(
                path=state.path_str,
                line=line_no,
                message=f"inconsistent list indentation for key {state.active_key!r}",
            )
        )
        state.active_error = True
        return True
    raw_item = (list_match.group(2) or "").strip()
    scalar, err = _parse_scalar(
        raw_item, line_no, context=f"list item in key {state.active_key!r}"
    )
    if err is not None or scalar is None:
        state.findings.append(
            Finding(
                path=state.path_str,
                line=line_no,
                message=err or f"invalid list item in key {state.active_key!r}",
            )
        )
        state.active_error = True
        return True
    state.active_items.append(scalar)
    return True


def _record_frontmatter_mapping(
    state: _FrontmatterState, line: str, line_no: int
) -> None:
    if re.match(r"^-(?:[ \t]|$)", line):
        state.findings.append(
            Finding(
                path=state.path_str,
                line=line_no,
                message="unexpected list item at top level of frontmatter",
            )
        )
        return
    parsed_mapping = _parse_mapping_line(line)
    if parsed_mapping is None:
        state.findings.append(
            Finding(
                path=state.path_str,
                line=line_no,
                message="unparseable frontmatter line",
            )
        )
        return
    key, rest = parsed_mapping
    if key in state.fields or key in state.invalid_keys:
        state.findings.append(
            Finding(
                path=state.path_str,
                line=line_no,
                message=f"duplicate frontmatter key {key!r}",
            )
        )
        return
    if rest.startswith("#"):
        rest = ""
    if not rest:
        state.active_key = key
        state.active_line = line_no
        return
    if rest.startswith("["):
        items, list_errors = _parse_inline_list(rest, line_no, key)
        if list_errors or items is None:
            for list_err in list_errors:
                state.findings.append(
                    Finding(path=state.path_str, line=line_no, message=list_err)
                )
            state.invalid_keys[key] = line_no
        else:
            state.fields[key] = _ParsedField(key=key, line=line_no, items=items)
        return
    scalar, err = _parse_scalar(rest, line_no, context=f"key {key!r}")
    if err is not None or scalar is None:
        state.findings.append(
            Finding(
                path=state.path_str,
                line=line_no,
                message=err or f"invalid scalar value for key {key!r}",
            )
        )
        state.invalid_keys[key] = line_no
        return
    state.fields[key] = _ParsedField(key=key, line=line_no, scalar=scalar)


def _parse_frontmatter(
    lines: list[str], path_str: str
) -> tuple[dict[str, _ParsedField], dict[str, int], int, list[Finding], bool]:
    state = _FrontmatterState(path_str=path_str)
    close_idx = _find_frontmatter_close(lines, path_str, state.findings)
    if close_idx is None:
        return {}, {}, 0, state.findings, False

    for idx in range(1, close_idx):
        line_no = idx + 1
        line = lines[idx]
        if not line.strip() or re.match(r"^[ \t]*#", line):
            continue
        if line.startswith("\t"):
            state.findings.append(
                Finding(
                    path=path_str,
                    line=line_no,
                    message="tab indentation is not allowed in YAML frontmatter",
                )
            )
            if state.active_key is not None:
                state.active_error = True
            continue
        if _consume_active_list_line(state, line, line_no):
            continue
        if line.startswith(" "):
            if state.active_key is not None:
                msg = (
                    f"nested mapping or invalid indented line under key "
                    f"{state.active_key!r}"
                )
                state.active_error = True
            else:
                msg = "nested mapping or unexpected indentation in frontmatter"
            state.findings.append(Finding(path=path_str, line=line_no, message=msg))
            continue
        _flush_active_list(state)
        _record_frontmatter_mapping(state, line, line_no)

    _flush_active_list(state)
    return state.fields, state.invalid_keys, close_idx + 1, state.findings, True


def _require_scalar(
    field: _ParsedField, path_str: str, findings: list[Finding]
) -> _ParsedScalar | None:
    if field.scalar is None:
        findings.append(
            Finding(
                path=path_str,
                line=field.line,
                message=f"field {field.key!r} must be a scalar value, not a list",
            )
        )
        return None
    return field.scalar


def _require_list(
    field: _ParsedField, path_str: str, findings: list[Finding]
) -> tuple[_ParsedScalar, ...] | None:
    if field.items is None or not field.items:
        findings.append(
            Finding(
                path=path_str,
                line=field.line,
                message=f"field {field.key!r} must be a nonempty list of nonempty strings",
            )
        )
        return None
    return field.items


def _require_string_or_list(
    field: _ParsedField, path_str: str, findings: list[Finding]
) -> None:
    if field.scalar is not None:
        return
    if field.items is not None and len(field.items) > 0:
        return
    findings.append(
        Finding(
            path=path_str,
            line=field.line,
            message=f"field {field.key!r} must be a nonempty string or nonempty list",
        )
    )


def _validate_positive_int(
    field: _ParsedField, path_str: str, findings: list[Finding]
) -> int | None:
    scalar = _require_scalar(field, path_str, findings)
    if scalar is None:
        return None
    if scalar.quoted:
        findings.append(
            Finding(
                path=path_str,
                line=scalar.line,
                message=f"field {field.key!r} must be an unquoted positive integer >= 1",
            )
        )
        return None
    if re.fullmatch(r"[+-]?\d+", scalar.value) is None:
        findings.append(
            Finding(
                path=path_str,
                line=scalar.line,
                message=f"field {field.key!r} must be an unquoted positive integer >= 1",
            )
        )
        return None
    digits = scalar.value.lstrip("+-")
    if len(digits) > 1 and digits.startswith("0"):
        findings.append(
            Finding(
                path=path_str,
                line=scalar.line,
                message=f"field {field.key!r} must not have leading zeros",
            )
        )
        return None
    parsed = int(scalar.value)
    if parsed < 1:
        findings.append(
            Finding(
                path=path_str,
                line=scalar.line,
                message=f"field {field.key!r} must be a positive integer >= 1, got {parsed}",
            )
        )
        return None
    return parsed


def _validate_quoted_iso_date(
    field: _ParsedField, path_str: str, findings: list[Finding]
) -> None:
    scalar = _require_scalar(field, path_str, findings)
    if scalar is None:
        return
    if not scalar.quoted:
        findings.append(
            Finding(
                path=path_str,
                line=scalar.line,
                message=f'field {field.key!r} must be a quoted ISO date ("YYYY-MM-DD")',
            )
        )
        return
    if ISO_DATE_PATTERN.fullmatch(scalar.value) is None:
        findings.append(
            Finding(
                path=path_str,
                line=scalar.line,
                message=f'field {field.key!r} must use "YYYY-MM-DD" format, got {scalar.value!r}',
            )
        )
        return
    try:
        date.fromisoformat(scalar.value)
    except ValueError:
        findings.append(
            Finding(
                path=path_str,
                line=scalar.line,
                message=f"field {field.key!r} is not a valid calendar date: {scalar.value!r}",
            )
        )


def _forbid_keys(
    keys: tuple[str, ...],
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    path_str: str,
    findings: list[Finding],
    reason: str,
) -> None:
    for key in keys:
        if key in fields:
            findings.append(
                Finding(
                    path=path_str,
                    line=fields[key].line,
                    message=f"field {key!r} is forbidden {reason}",
                )
            )
        elif key in invalid_keys:
            findings.append(
                Finding(
                    path=path_str,
                    line=invalid_keys[key],
                    message=f"field {key!r} is forbidden {reason}",
                )
            )


def _validate_doc_type(
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    path_str: str,
    findings: list[Finding],
) -> tuple[str | None, bool]:
    if "type" not in fields:
        if "type" not in invalid_keys:
            findings.append(
                Finding(
                    path=path_str, line=None, message="missing required field 'type'"
                )
            )
        return None, False
    scalar = _require_scalar(fields["type"], path_str, findings)
    if scalar is None:
        return None, False
    doc_type = scalar.value
    if doc_type in ALLOWED_TYPES:
        return doc_type, True
    findings.append(
        Finding(
            path=path_str,
            line=scalar.line,
            message=f"invalid document type {doc_type!r}",
        )
    )
    return doc_type, False


def _validate_doc_status(
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    doc_type: str | None,
    type_valid: bool,
    path_str: str,
    findings: list[Finding],
) -> tuple[str | None, bool]:
    if "status" not in fields:
        if "status" not in invalid_keys:
            findings.append(
                Finding(
                    path=path_str, line=None, message="missing required field 'status'"
                )
            )
        return None, False
    scalar = _require_scalar(fields["status"], path_str, findings)
    if scalar is None:
        return None, False
    status = scalar.value
    allowed_statuses = (
        AMENDMENT_STATUSES
        if doc_type == "design-amendment"
        else STANDARD_STATUSES
        if type_valid
        else STANDARD_STATUSES | AMENDMENT_STATUSES
    )
    if status in allowed_statuses:
        return status, True
    allowed_list = ", ".join(sorted(allowed_statuses))
    scope_label = f"type {doc_type!r}" if type_valid else "document"
    findings.append(
        Finding(
            path=path_str,
            line=scalar.line,
            message=f"invalid status {status!r} for {scope_label} (expected one of: {allowed_list})",
        )
    )
    return status, False


def _validate_type_id(
    doc_type: str,
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    path_str: str,
    findings: list[Finding],
) -> None:
    if doc_type in NO_ID_TYPES:
        _forbid_keys(
            ("id",),
            fields,
            invalid_keys,
            path_str,
            findings,
            f"for type {doc_type!r}",
        )
        return
    pattern = ID_PATTERNS[doc_type]
    if "id" in fields:
        id_scalar = _require_scalar(fields["id"], path_str, findings)
        if id_scalar is not None and pattern.fullmatch(id_scalar.value) is None:
            findings.append(
                Finding(
                    path=path_str,
                    line=id_scalar.line,
                    message=f"field 'id' {id_scalar.value!r} does not match {pattern.pattern} for type {doc_type!r}",
                )
            )
    elif "id" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message=f"missing required field 'id' for type {doc_type!r}",
            )
        )


def _validate_design_amendment_fields(
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    path_str: str,
    findings: list[Finding],
) -> None:
    if "design_id" in fields:
        design_scalar = _require_scalar(fields["design_id"], path_str, findings)
        if design_scalar is not None:
            if DESIGN_ID_PATTERN.fullmatch(design_scalar.value) is None:
                findings.append(
                    Finding(
                        path=path_str,
                        line=design_scalar.line,
                        message=f"field 'design_id' {design_scalar.value!r} does not match {DESIGN_ID_PATTERN.pattern}",
                    )
                )
            elif (
                "id" in fields
                and fields["id"].scalar is not None
                and ID_PATTERNS["design-amendment"].fullmatch(fields["id"].scalar.value)
                is not None
                and not fields["id"].scalar.value.startswith(
                    design_scalar.value + "-AMENDMENT-"
                )
            ):
                findings.append(
                    Finding(
                        path=path_str,
                        line=fields["id"].scalar.line,
                        message=f"amendment id {fields['id'].scalar.value!r} does not match design_id {design_scalar.value!r}",
                    )
                )
    elif "design_id" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message="missing required field 'design_id' for type 'design-amendment'",
            )
        )

    if "affected_scopes" in fields:
        _require_list(fields["affected_scopes"], path_str, findings)
    elif "affected_scopes" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message="missing required field 'affected_scopes' for type 'design-amendment'",
            )
        )


def _validate_metadata(
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    path_str: str,
    *,
    allow_extra_keys: bool,
) -> tuple[str | None, str | None, list[Finding]]:
    findings: list[Finding] = []
    all_present = set(fields) | set(invalid_keys)

    if not allow_extra_keys:
        for key in sorted(all_present - KNOWN_KEYS):
            line = fields[key].line if key in fields else invalid_keys.get(key)
            findings.append(
                Finding(
                    path=path_str,
                    line=line,
                    message=f"unknown frontmatter key {key!r}",
                )
            )

    doc_type, type_valid = _validate_doc_type(fields, invalid_keys, path_str, findings)
    status, status_valid = _validate_doc_status(
        fields, invalid_keys, doc_type, type_valid, path_str, findings
    )

    if not type_valid or doc_type is None:
        return doc_type, status, findings

    if doc_type != "api-contract":
        _forbid_keys(
            ("contract_paths",),
            fields,
            invalid_keys,
            path_str,
            findings,
            f"for type {doc_type!r}",
        )
    if doc_type != "design-amendment":
        _forbid_keys(
            ("design_id", "affected_scopes"),
            fields,
            invalid_keys,
            path_str,
            findings,
            f"for type {doc_type!r}",
        )

    _validate_type_id(doc_type, fields, invalid_keys, path_str, findings)

    if doc_type == "api-contract":
        if "contract_paths" in fields:
            _require_list(fields["contract_paths"], path_str, findings)
        elif "contract_paths" not in invalid_keys:
            findings.append(
                Finding(
                    path=path_str,
                    line=None,
                    message="missing required field 'contract_paths' for type 'api-contract'",
                )
            )

    if doc_type == "design-amendment":
        _validate_design_amendment_fields(fields, invalid_keys, path_str, findings)

    if not status_valid or status is None:
        return doc_type, status, findings

    if doc_type == "design-amendment":
        _validate_amendment_lifecycle(status, fields, invalid_keys, path_str, findings)
    else:
        _validate_standard_lifecycle(
            doc_type, status, fields, invalid_keys, path_str, findings
        )

    return doc_type, status, findings


def _validate_proposed_standard_lifecycle(
    doc_type: str,
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    path_str: str,
    findings: list[Finding],
) -> None:
    _forbid_keys(
        (
            "revision",
            "accepted_on",
            "acceptance_ref",
            "superseded_by",
            "supersession_reason",
            "incorporated_revision",
        ),
        fields,
        invalid_keys,
        path_str,
        findings,
        "when status is 'proposed'",
    )
    if doc_type == "adr":
        _forbid_keys(
            ("based_on_revision", "based_on_ref"),
            fields,
            invalid_keys,
            path_str,
            findings,
            "for type 'adr' (create a new ADR with 'supersedes' instead)",
        )
        return
    has_rev = "based_on_revision" in fields or "based_on_revision" in invalid_keys
    has_ref = "based_on_ref" in fields or "based_on_ref" in invalid_keys
    if has_rev and not has_ref:
        line = (
            fields["based_on_revision"].line
            if "based_on_revision" in fields
            else invalid_keys.get("based_on_revision")
        )
        findings.append(
            Finding(
                path=path_str,
                line=line,
                message="proposed revision with 'based_on_revision' requires 'based_on_ref'",
            )
        )
    elif has_ref and not has_rev:
        line = (
            fields["based_on_ref"].line
            if "based_on_ref" in fields
            else invalid_keys.get("based_on_ref")
        )
        findings.append(
            Finding(
                path=path_str,
                line=line,
                message="proposed revision with 'based_on_ref' requires 'based_on_revision'",
            )
        )
    if "based_on_revision" in fields:
        _validate_positive_int(fields["based_on_revision"], path_str, findings)
    if "based_on_ref" in fields:
        _require_scalar(fields["based_on_ref"], path_str, findings)


def _validate_superseded_fields(
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    path_str: str,
    findings: list[Finding],
) -> None:
    has_sup_by = "superseded_by" in fields or "superseded_by" in invalid_keys
    has_reason = (
        "supersession_reason" in fields or "supersession_reason" in invalid_keys
    )
    if "superseded_by" in fields:
        _require_string_or_list(fields["superseded_by"], path_str, findings)
    if "supersession_reason" in fields:
        _require_scalar(fields["supersession_reason"], path_str, findings)
    if not has_sup_by and not has_reason:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message="superseded document requires 'superseded_by' or 'supersession_reason'",
            )
        )


def _validate_standard_lifecycle(
    doc_type: str,
    status: str,
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    path_str: str,
    findings: list[Finding],
) -> None:
    if "supersedes" in fields:
        _require_string_or_list(fields["supersedes"], path_str, findings)

    if status == "proposed":
        _validate_proposed_standard_lifecycle(
            doc_type, fields, invalid_keys, path_str, findings
        )
        return

    _forbid_keys(
        ("based_on_revision", "based_on_ref", "incorporated_revision"),
        fields,
        invalid_keys,
        path_str,
        findings,
        f"when status is {status!r}",
    )
    if doc_type == "adr":
        _forbid_keys(
            ("revision",),
            fields,
            invalid_keys,
            path_str,
            findings,
            "for type 'adr'",
        )
    elif "revision" in fields:
        _validate_positive_int(fields["revision"], path_str, findings)
    elif "revision" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message=f"missing required field 'revision' when status is {status!r}",
            )
        )

    if "accepted_on" in fields:
        _validate_quoted_iso_date(fields["accepted_on"], path_str, findings)
    elif "accepted_on" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message=f"missing required field 'accepted_on' when status is {status!r}",
            )
        )

    if "acceptance_ref" in fields:
        _require_scalar(fields["acceptance_ref"], path_str, findings)
    elif "acceptance_ref" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message=f"missing required field 'acceptance_ref' when status is {status!r}",
            )
        )

    if status == "accepted":
        _forbid_keys(
            ("superseded_by", "supersession_reason"),
            fields,
            invalid_keys,
            path_str,
            findings,
            "when status is 'accepted'",
        )
        return

    _validate_superseded_fields(fields, invalid_keys, path_str, findings)


def _validate_amendment_lifecycle(
    status: str,
    fields: dict[str, _ParsedField],
    invalid_keys: dict[str, int],
    path_str: str,
    findings: list[Finding],
) -> None:
    _forbid_keys(
        ("revision", "superseded_by", "supersession_reason", "supersedes"),
        fields,
        invalid_keys,
        path_str,
        findings,
        "for type 'design-amendment'",
    )

    base_rev: int | None = None
    if "based_on_revision" in fields:
        base_rev = _validate_positive_int(
            fields["based_on_revision"], path_str, findings
        )
    elif "based_on_revision" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message="missing required field 'based_on_revision' for type 'design-amendment'",
            )
        )

    if "based_on_ref" in fields:
        _require_scalar(fields["based_on_ref"], path_str, findings)
    elif "based_on_ref" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message="missing required field 'based_on_ref' for type 'design-amendment'",
            )
        )

    if status in ("proposed", "rejected"):
        _forbid_keys(
            ("accepted_on", "acceptance_ref", "incorporated_revision"),
            fields,
            invalid_keys,
            path_str,
            findings,
            f"for design-amendment with status {status!r}",
        )
        return

    if "incorporated_revision" in fields:
        inc_rev = _validate_positive_int(
            fields["incorporated_revision"], path_str, findings
        )
        if inc_rev is not None and base_rev is not None and inc_rev <= base_rev:
            findings.append(
                Finding(
                    path=path_str,
                    line=fields["incorporated_revision"].line,
                    message=f"field 'incorporated_revision' ({inc_rev}) must exceed 'based_on_revision' ({base_rev})",
                )
            )
    elif "incorporated_revision" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message="missing required field 'incorporated_revision' when amendment status is 'incorporated'",
            )
        )

    if "accepted_on" in fields:
        _validate_quoted_iso_date(fields["accepted_on"], path_str, findings)
    elif "accepted_on" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message="missing required field 'accepted_on' when amendment status is 'incorporated'",
            )
        )

    if "acceptance_ref" in fields:
        _require_scalar(fields["acceptance_ref"], path_str, findings)
    elif "acceptance_ref" not in invalid_keys:
        findings.append(
            Finding(
                path=path_str,
                line=None,
                message="missing required field 'acceptance_ref' when amendment status is 'incorporated'",
            )
        )


def _iter_body_lines_outside_fences(
    lines: list[str], body_start_idx: int
) -> list[tuple[int, str]]:
    result: list[tuple[int, str]] = []
    fence_char: str | None = None
    fence_len = 0
    for idx in range(body_start_idx, len(lines)):
        line_no = idx + 1
        line = lines[idx]
        if fence_char is None:
            open_match = FENCE_OPEN_RE.match(line)
            if open_match is not None:
                run, rest = open_match.groups()
                if not (run[0] == "`" and "`" in rest):
                    fence_char = run[0]
                    fence_len = len(run)
                    continue
            result.append((line_no, line))
        else:
            close_match = FENCE_CLOSE_RE.match(line)
            if (
                close_match is not None
                and close_match.group(1)[0] == fence_char
                and len(close_match.group(1)) >= fence_len
            ):
                fence_char = None
                fence_len = 0
    return result


def _longest_increasing_indices(seq: list[int]) -> set[int]:
    """Return positions in `seq` belonging to one longest strictly increasing subsequence."""
    if not seq:
        return set()
    n = len(seq)
    lengths = [1] * n
    prev = [-1] * n
    best_end = 0
    for i in range(n):
        for j in range(i):
            if seq[j] < seq[i] and lengths[j] + 1 > lengths[i]:
                lengths[i] = lengths[j] + 1
                prev[i] = j
        if lengths[i] > lengths[best_end]:
            best_end = i
    keep: set[int] = set()
    cur = best_end
    while cur != -1:
        keep.add(cur)
        cur = prev[cur]
    return keep


def _check_adr_headings(
    body_lines: list[tuple[int, str]], path_str: str
) -> list[Finding]:
    findings: list[Finding] = []
    headings: list[tuple[int, str]] = []
    for line_no, line in body_lines:
        stripped = line.lstrip()
        if stripped.startswith("###"):
            continue
        match = ADR_H2_RE.match(line)
        if match is None:
            continue
        raw_title = (match.group(1) or "").strip()
        title = re.sub(r"(?:^|\s+)#+$", "", raw_title).strip()
        headings.append((line_no, title))

    expected_index = {name: idx for idx, name in enumerate(REQUIRED_ADR_HEADINGS)}
    first_seen: dict[str, int] = {}
    ordered_known: list[tuple[int, str, int]] = []

    for line_no, title in headings:
        if title not in expected_index:
            findings.append(
                Finding(
                    path=path_str,
                    line=line_no,
                    message=f"unexpected ADR level-two heading {title!r}",
                )
            )
            continue
        if title in first_seen:
            findings.append(
                Finding(
                    path=path_str,
                    line=line_no,
                    message=f"duplicate ADR level-two heading {title!r} (first defined at line {first_seen[title]})",
                )
            )
            continue
        first_seen[title] = line_no
        ordered_known.append((line_no, title, expected_index[title]))

    for required in REQUIRED_ADR_HEADINGS:
        if required not in first_seen:
            findings.append(
                Finding(
                    path=path_str,
                    line=None,
                    message=f"missing required ADR level-two heading {required!r}",
                )
            )

    if ordered_known:
        rank_seq = [item[2] for item in ordered_known]
        in_order_positions = _longest_increasing_indices(rank_seq)
        for pos, (line_no, title, _) in enumerate(ordered_known):
            if pos not in in_order_positions:
                findings.append(
                    Finding(
                        path=path_str,
                        line=line_no,
                        message=f"out-of-order ADR level-two heading {title!r}",
                    )
                )

    return findings


def _scan_requirement_ids(
    body_lines: Sequence[tuple[int, str]], path_str: str
) -> tuple[dict[str, int], list[Finding]]:
    findings: list[Finding] = []
    seen: dict[str, int] = {}
    for line_no, line in body_lines:
        match = REQ_HEADING_RE.match(line) or REQ_BULLET_RE.match(line)
        if match is None:
            continue
        req_id = match.group(1)
        if req_id in seen:
            findings.append(
                Finding(
                    path=path_str,
                    line=line_no,
                    message=f"duplicate requirement ID {req_id!r} (first defined at line {seen[req_id]})",
                )
            )
        else:
            seen[req_id] = line_no
    return seen, findings


def _check_requirement_ids(
    body_lines: list[tuple[int, str]], path_str: str
) -> list[Finding]:
    _, findings = _scan_requirement_ids(body_lines, path_str)
    return findings


def _field_scalar_str(
    fields: dict[str, _ParsedField], key: str
) -> tuple[str | None, int | None]:
    field_obj = fields.get(key)
    if field_obj is None or field_obj.scalar is None:
        return None, None
    return field_obj.scalar.value, field_obj.scalar.line


def _field_str_list(
    fields: dict[str, _ParsedField], key: str, *, allow_scalar: bool = True
) -> tuple[tuple[str, ...], int | None]:
    field_obj = fields.get(key)
    if field_obj is None:
        return (), None
    if field_obj.items is not None:
        return tuple(item.value for item in field_obj.items), field_obj.line
    if allow_scalar and field_obj.scalar is not None:
        return (field_obj.scalar.value,), field_obj.line
    return (), field_obj.line


def _extract_cross_doc(
    *,
    path_str: str,
    doc_type: str | None,
    status: str | None,
    fields: dict[str, _ParsedField],
    defined_reqs: dict[str, int],
    body_lines: Sequence[tuple[int, str]],
    resolved_path: Path | None = None,
) -> CrossArtifactDoc:
    doc_id, id_line = _field_scalar_str(fields, "id")
    supersedes, supersedes_line = _field_str_list(fields, "supersedes")
    superseded_by, superseded_by_line = _field_str_list(fields, "superseded_by")
    based_on_ref, based_on_ref_line = _field_scalar_str(fields, "based_on_ref")
    contract_paths, contract_paths_line = _field_str_list(
        fields, "contract_paths", allow_scalar=False
    )
    field_lines: dict[str, int] = {}
    for key, line_no in (
        ("id", id_line),
        ("supersedes", supersedes_line),
        ("superseded_by", superseded_by_line),
        ("based_on_ref", based_on_ref_line),
        ("contract_paths", contract_paths_line),
    ):
        if line_no is not None:
            field_lines[key] = line_no
    return CrossArtifactDoc(
        path=path_str,
        doc_type=doc_type,
        doc_id=doc_id,
        status=status,
        supersedes=supersedes,
        superseded_by=superseded_by,
        based_on_ref=based_on_ref,
        contract_paths=contract_paths,
        defined_reqs=defined_reqs,
        body_lines=tuple(body_lines),
        field_lines=field_lines,
        resolved_path=resolved_path,
    )


def _analyze_text(
    text: str,
    path: str | Path = "<string>",
    *,
    allow_extra_keys: bool = False,
    include_cross_doc: bool = False,
    resolved_path: Path | None = None,
) -> tuple[FileReport, CrossArtifactDoc | None]:
    path_str = str(path)
    lines = [line.rstrip("\r") for line in text.split("\n")]
    fields, invalid_keys, body_start_idx, parse_findings, fm_ok = _parse_frontmatter(
        lines, path_str
    )
    if not fm_ok:
        return (
            FileReport(
                path=path_str,
                doc_type=None,
                status=None,
                findings=tuple(parse_findings),
            ),
            None,
        )

    doc_type, status, meta_findings = _validate_metadata(
        fields, invalid_keys, path_str, allow_extra_keys=allow_extra_keys
    )
    findings: list[Finding] = [*parse_findings, *meta_findings]

    body_lines: list[tuple[int, str]] = []
    defined_reqs: dict[str, int] = {}
    if include_cross_doc or doc_type in ("adr", "requirements"):
        body_lines = _iter_body_lines_outside_fences(lines, body_start_idx)
        if doc_type == "adr":
            findings.extend(_check_adr_headings(body_lines, path_str))
        elif doc_type == "requirements":
            defined_reqs, req_findings = _scan_requirement_ids(body_lines, path_str)
            findings.extend(req_findings)

    report = FileReport(
        path=path_str,
        doc_type=doc_type,
        status=status,
        findings=tuple(findings),
    )
    cross_doc = (
        _extract_cross_doc(
            path_str=path_str,
            doc_type=doc_type,
            status=status,
            fields=fields,
            defined_reqs=defined_reqs,
            body_lines=body_lines,
            resolved_path=resolved_path,
        )
        if include_cross_doc
        else None
    )
    return report, cross_doc


def check_text(
    text: str, path: str | Path = "<string>", *, allow_extra_keys: bool = False
) -> FileReport:
    """Validate Preflight artifact Markdown content and return a FileReport."""
    report, _ = _analyze_text(
        text, path=path, allow_extra_keys=allow_extra_keys, include_cross_doc=False
    )
    return report


def check_file(path: Path, *, allow_extra_keys: bool = False) -> FileReport:
    """Read and validate one regular UTF-8 artifact file."""
    text = read_regular_text(path)
    return check_text(text, path=str(path), allow_extra_keys=allow_extra_keys)


def _norm_posix(raw_path: str) -> str:
    return posixpath.normpath(raw_path.replace("\\", "/"))


def _is_absolute_ref(raw_ref: str) -> bool:
    return (
        Path(raw_ref).is_absolute()
        or raw_ref.startswith(("/", "\\"))
        or PureWindowsPath(raw_ref).is_absolute()
    )


def _doc_label(doc: CrossArtifactDoc) -> str:
    return doc.doc_id if doc.doc_id is not None else doc.path


def _validate_repo_root(repo_root: Path) -> Path:
    try:
        st = os.stat(repo_root)
    except OSError as error:
        raise InputError(f"invalid --repo-root {repo_root}: {error}") from error
    if not stat.S_ISDIR(st.st_mode):
        raise InputError(f"invalid --repo-root {repo_root}: not a directory")
    return repo_root.resolve()


class _DocResolver:
    """Resolve document IDs and repo-relative/normalized paths to scanned doc indices."""

    def __init__(
        self,
        docs: Sequence[CrossArtifactDoc],
        resolved_repo_root: Path | None,
    ) -> None:
        self._docs = docs
        self._resolved_repo_root = resolved_repo_root
        self._by_id: dict[str, list[int]] = {}
        self._by_path: dict[str, list[int]] = {}
        self._by_resolved: dict[Path, list[int]] = {}

        for idx, doc in enumerate(docs):
            if doc.doc_id is not None:
                self._append_unique(self._by_id, doc.doc_id, idx)
            norm_path = _norm_posix(doc.path)
            self._append_unique(self._by_path, norm_path, idx)

            doc_path_obj = Path(doc.path)
            if doc.resolved_path is not None:
                resolved_doc = doc.resolved_path
            elif resolved_repo_root is not None and not doc_path_obj.is_absolute():
                resolved_doc = (resolved_repo_root / norm_path).resolve(strict=False)
            else:
                resolved_doc = doc_path_obj.resolve(strict=False)
            self._append_unique(self._by_resolved, resolved_doc, idx)
            if resolved_repo_root is not None and resolved_doc.is_relative_to(
                resolved_repo_root
            ):
                rel = resolved_doc.relative_to(resolved_repo_root).as_posix()
                self._append_unique(self._by_path, _norm_posix(rel), idx)

    @staticmethod
    def _append_unique(mapping: dict[Any, list[int]], key: Any, idx: int) -> None:
        bucket = mapping.setdefault(key, [])
        if idx not in bucket:
            bucket.append(idx)

    def resolve(self, ref: str) -> tuple[int, ...]:
        matches: list[int] = []
        for idx in self._by_id.get(ref, ()):
            if idx not in matches:
                matches.append(idx)
        norm_ref = _norm_posix(ref)
        for idx in self._by_path.get(norm_ref, ()):
            if idx not in matches:
                matches.append(idx)
        if not matches and ("/" in ref or "\\" in ref or ref.endswith(".md")):
            if self._resolved_repo_root is not None and not _is_absolute_ref(ref):
                candidate = (self._resolved_repo_root / norm_ref).resolve(strict=False)
            else:
                candidate = Path(ref).resolve(strict=False)
            for idx in self._by_resolved.get(candidate, ()):
                if idx not in matches:
                    matches.append(idx)
        return tuple(matches)


def _check_duplicate_doc_ids(docs: Sequence[CrossArtifactDoc]) -> list[Finding]:
    findings: list[Finding] = []
    first_seen: dict[str, CrossArtifactDoc] = {}
    for doc in docs:
        if doc.doc_id is None:
            continue
        if doc.doc_id in first_seen:
            findings.append(
                Finding(
                    path=doc.path,
                    line=doc.field_lines.get("id"),
                    message=(
                        f"duplicate document ID {doc.doc_id!r} "
                        f"(first defined in {first_seen[doc.doc_id].path})"
                    ),
                )
            )
        else:
            first_seen[doc.doc_id] = doc
    return findings


def _resolved_target_map(
    docs: Sequence[CrossArtifactDoc], resolver: _DocResolver
) -> tuple[list[tuple[int, ...]], list[tuple[int, ...]]]:
    supersedes_targets: list[tuple[int, ...]] = []
    superseded_by_targets: list[tuple[int, ...]] = []
    for doc in docs:
        sup_list: list[int] = []
        for ref in doc.supersedes:
            for target_idx in resolver.resolve(ref):
                if target_idx not in sup_list:
                    sup_list.append(target_idx)
        supersedes_targets.append(tuple(sup_list))

        by_list: list[int] = []
        for ref in doc.superseded_by:
            for target_idx in resolver.resolve(ref):
                if target_idx not in by_list:
                    by_list.append(target_idx)
        superseded_by_targets.append(tuple(by_list))
    return supersedes_targets, superseded_by_targets


def _check_supersession_symmetry(
    docs: Sequence[CrossArtifactDoc],
    supersedes_targets: Sequence[tuple[int, ...]],
    superseded_by_targets: Sequence[tuple[int, ...]],
) -> list[Finding]:
    findings: list[Finding] = []
    for b_idx, doc_b in enumerate(docs):
        if doc_b.status == "proposed":
            continue
        b_label = _doc_label(doc_b)
        for a_idx in supersedes_targets[b_idx]:
            doc_a = docs[a_idx]
            a_label = _doc_label(doc_a)
            if doc_a.status != "superseded":
                findings.append(
                    Finding(
                        path=doc_a.path,
                        line=doc_a.field_lines.get("id"),
                        message=(
                            f"{a_label} is listed in {b_label}'s 'supersedes' "
                            f"but has status {doc_a.status!r} instead of 'superseded'"
                        ),
                    )
                )
            if b_idx not in superseded_by_targets[a_idx]:
                findings.append(
                    Finding(
                        path=doc_a.path,
                        line=doc_a.field_lines.get("superseded_by"),
                        message=(
                            f"{a_label} is listed in {b_label}'s 'supersedes' "
                            f"but does not list {b_label} in 'superseded_by'"
                        ),
                    )
                )

    for a_idx, doc_a in enumerate(docs):
        a_label = _doc_label(doc_a)
        for b_idx in superseded_by_targets[a_idx]:
            doc_b = docs[b_idx]
            b_label = _doc_label(doc_b)
            if a_idx not in supersedes_targets[b_idx]:
                findings.append(
                    Finding(
                        path=doc_b.path,
                        line=doc_b.field_lines.get("supersedes"),
                        message=(
                            f"{a_label} lists {b_label} in 'superseded_by' "
                            f"but {b_label} does not list {a_label} in 'supersedes'"
                        ),
                    )
                )
    return findings


def _canonical_cycle(
    cycle_indices: list[int], docs: Sequence[CrossArtifactDoc]
) -> tuple[int, ...]:
    core = cycle_indices[:-1]
    min_pos = min(
        range(len(core)),
        key=lambda pos: (_doc_label(docs[core[pos]]), docs[core[pos]].path, core[pos]),
    )
    rotated = [*core[min_pos:], *core[:min_pos]]
    return (*rotated, rotated[0])


def _check_supersession_cycles(
    docs: Sequence[CrossArtifactDoc],
    supersedes_targets: Sequence[tuple[int, ...]],
    superseded_by_targets: Sequence[tuple[int, ...]],
) -> list[Finding]:
    replacement_to_replaced: dict[int, list[int]] = {
        idx: [] for idx in range(len(docs))
    }
    for b_idx, targets in enumerate(supersedes_targets):
        for a_idx in targets:
            if a_idx not in replacement_to_replaced[b_idx]:
                replacement_to_replaced[b_idx].append(a_idx)
    for a_idx, replacers in enumerate(superseded_by_targets):
        for b_idx in replacers:
            if a_idx not in replacement_to_replaced[b_idx]:
                replacement_to_replaced[b_idx].append(a_idx)

    for nbrs in replacement_to_replaced.values():
        nbrs.sort(key=lambda idx: (_doc_label(docs[idx]), docs[idx].path, idx))

    state: dict[int, int] = {}
    stack: list[int] = []
    seen_cycles: set[tuple[int, ...]] = set()
    findings: list[Finding] = []

    def dfs(node: int) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in replacement_to_replaced[node]:
            nxt_state = state.get(nxt, 0)
            if nxt_state == 1:
                start = stack.index(nxt)
                canon = _canonical_cycle([*stack[start:], nxt], docs)
                if canon not in seen_cycles:
                    seen_cycles.add(canon)
                    start_doc = docs[canon[0]]
                    cycle_text = " -> ".join(_doc_label(docs[idx]) for idx in canon)
                    line = start_doc.field_lines.get(
                        "supersedes"
                    ) or start_doc.field_lines.get("superseded_by")
                    findings.append(
                        Finding(
                            path=start_doc.path,
                            line=line,
                            message=f"supersession cycle detected: {cycle_text}",
                        )
                    )
            elif nxt_state == 0:
                dfs(nxt)
        stack.pop()
        state[node] = 2

    ordered_nodes = sorted(
        range(len(docs)), key=lambda idx: (_doc_label(docs[idx]), docs[idx].path, idx)
    )
    for node in ordered_nodes:
        if state.get(node, 0) == 0:
            dfs(node)
    return findings


def _check_stale_superseded_refs(
    docs: Sequence[CrossArtifactDoc], resolver: _DocResolver
) -> list[Finding]:
    superseded_ids: set[str] = {
        doc.doc_id
        for doc in docs
        if doc.doc_id is not None and doc.status == "superseded"
    }
    if not superseded_ids:
        return []

    findings: list[Finding] = []
    for doc in docs:
        if doc.status not in {"proposed", "accepted"}:
            continue
        excluded_ids: set[str] = set()
        for ref in doc.supersedes:
            excluded_ids.add(ref)
            for target_idx in resolver.resolve(ref):
                target_id = docs[target_idx].doc_id
                if target_id is not None:
                    excluded_ids.add(target_id)

        for line_no, line in doc.body_lines:
            seen_on_line: set[str] = set()
            for match in DOC_ID_REF_RE.finditer(line):
                ref_id = match.group(0)
                if ref_id in excluded_ids or ref_id not in superseded_ids:
                    continue
                if ref_id in seen_on_line:
                    continue
                seen_on_line.add(ref_id)
                findings.append(
                    Finding(
                        path=doc.path,
                        line=line_no,
                        message=f"stale reference to superseded artifact {ref_id!r}",
                    )
                )
    return findings


def _has_acceptance_or_verification_heading(
    body_lines: Sequence[tuple[int, str]],
) -> bool:
    for _, line in body_lines:
        if REQ_HEADING_RE.match(line) is not None:
            continue
        match = HEADING_RE.match(line)
        if match is None:
            continue
        if ACCEPTANCE_HEADING_RE.search(match.group(1)) is not None:
            return True
    return False


def _check_requirement_coverage(docs: Sequence[CrossArtifactDoc]) -> list[Finding]:
    referenced_anywhere: set[str] = set()
    local_references: dict[int, set[str]] = {}

    for idx, doc in enumerate(docs):
        local_refs = local_references.setdefault(idx, set())
        for line_no, line in doc.body_lines:
            def_span: tuple[int, int] | None = None
            if doc.doc_type == "requirements":
                def_match = REQ_HEADING_RE.match(line) or REQ_BULLET_RE.match(line)
                if def_match is not None:
                    def_span = def_match.span(1)
            for match in REQ_ID_RE.finditer(line):
                if def_span is not None and match.span(1) == def_span:
                    continue
                req_id = match.group(1)
                if (
                    doc.doc_type == "requirements"
                    and doc.defined_reqs.get(req_id) == line_no
                ):
                    continue
                referenced_anywhere.add(req_id)
                local_refs.add(req_id)

    findings: list[Finding] = []
    for idx, doc in enumerate(docs):
        if doc.doc_type != "requirements" or not doc.defined_reqs:
            continue
        has_heading = _has_acceptance_or_verification_heading(doc.body_lines)
        has_local_ref = bool(local_references.get(idx))
        if not (has_heading or has_local_ref):
            continue
        for req_id, def_line in doc.defined_reqs.items():
            if req_id not in referenced_anywhere:
                findings.append(
                    Finding(
                        path=doc.path,
                        line=def_line,
                        message=(
                            f"requirement {req_id!r} has no acceptance or "
                            "verification reference"
                        ),
                    )
                )
    return findings


_GIT_TIMEOUT_SECONDS = 30


def _validate_git_commit_ref(ref: str, resolved_root: Path) -> str | None:
    if not ref or "\0" in ref or ref.startswith("-") or any(ch.isspace() for ch in ref):
        return f"invalid 'based_on_ref' {ref!r}: must be a non-empty Git commit ref without leading '-' or whitespace"
    if ref == "HEAD" or ref.startswith(("refs/heads/", "refs/remotes/")):
        return f"field 'based_on_ref' ({ref!r}) must be an immutable commit reference, not a moving ref"

    for ref_prefix in ("refs/heads", "refs/remotes"):
        try:
            branch_check = subprocess.run(
                [
                    "git",
                    "-C",
                    str(resolved_root),
                    "show-ref",
                    "--verify",
                    "--quiet",
                    "--end-of-options",
                    f"{ref_prefix}/{ref}",
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=_GIT_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return f"cannot verify 'based_on_ref' {ref!r}: git timed out after {_GIT_TIMEOUT_SECONDS}s"
        except OSError as error:
            return f"cannot verify 'based_on_ref' {ref!r}: {error}"
        if branch_check.returncode == 0:
            return (
                f"field 'based_on_ref' ({ref!r}) must be an immutable commit reference, "
                f"not moving branch '{ref_prefix}/{ref}'"
            )
        if branch_check.returncode != 1:
            detail = (branch_check.stderr or "").strip()
            suffix = f" ({detail})" if detail else ""
            return f"cannot verify 'based_on_ref' {ref!r} in {resolved_root}{suffix}"

    try:
        cat_check = subprocess.run(
            [
                "git",
                "-C",
                str(resolved_root),
                "cat-file",
                "-t",
                "--end-of-options",
                f"{ref}^{{commit}}",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return f"cannot verify 'based_on_ref' {ref!r}: git timed out after {_GIT_TIMEOUT_SECONDS}s"
    except OSError as error:
        return f"cannot verify 'based_on_ref' {ref!r}: {error}"
    if cat_check.returncode != 0 or cat_check.stdout.strip() != "commit":
        detail = (cat_check.stderr or cat_check.stdout or "").strip()
        suffix = f" ({detail})" if detail else ""
        return f"field 'based_on_ref' {ref!r} does not resolve to a Git commit in {resolved_root}{suffix}"
    return None


def _validate_contract_path(raw_path: str, resolved_root: Path) -> str | None:
    if not raw_path or not raw_path.strip() or "\0" in raw_path:
        return (
            "contract_paths entry must be a non-empty relative path without NUL bytes"
        )
    if _is_absolute_ref(raw_path):
        return f"contract_paths entry {raw_path!r} must be a relative path inside repository root"

    cur = resolved_root
    for part in Path(raw_path).parts:
        if part in ("", "."):
            continue
        if part == "..":
            if cur == resolved_root:
                return f"contract_paths entry {raw_path!r} escapes repository root"
            cur = cur.parent
            continue
        cur = cur / part
        try:
            st = os.lstat(cur)
        except OSError as error:
            return f"contract_paths entry {raw_path!r} does not exist or cannot be accessed: {error.strerror or error}"
        if stat.S_ISLNK(st.st_mode):
            return f"contract_paths entry {raw_path!r} must not traverse or point to a symlink"

    if cur == resolved_root:
        return f"contract_paths entry {raw_path!r} must resolve to a regular file, not repository root"
    try:
        final_st = os.lstat(cur)
    except OSError as error:
        return f"contract_paths entry {raw_path!r} cannot be accessed: {error.strerror or error}"
    if stat.S_ISLNK(final_st.st_mode):
        return f"contract_paths entry {raw_path!r} must not be a symlink"
    if not stat.S_ISREG(final_st.st_mode):
        return f"contract_paths entry {raw_path!r} does not resolve to a regular file"
    if not cur.resolve().is_relative_to(resolved_root):
        return f"contract_paths entry {raw_path!r} escapes repository root"
    return None


def _check_repo_grounding(
    docs: Sequence[CrossArtifactDoc], resolved_root: Path
) -> list[Finding]:
    findings: list[Finding] = []
    ref_cache: dict[str, str | None] = {}
    contract_cache: dict[str, str | None] = {}
    for doc in docs:
        if doc.based_on_ref is not None:
            ref = doc.based_on_ref
            if ref not in ref_cache:
                ref_cache[ref] = _validate_git_commit_ref(ref, resolved_root)
            err = ref_cache[ref]
            if err is not None:
                findings.append(
                    Finding(
                        path=doc.path,
                        line=doc.field_lines.get("based_on_ref"),
                        message=err,
                    )
                )
        if doc.doc_type == "api-contract":
            for raw_path in doc.contract_paths:
                if raw_path not in contract_cache:
                    contract_cache[raw_path] = _validate_contract_path(
                        raw_path, resolved_root
                    )
                err = contract_cache[raw_path]
                if err is not None:
                    findings.append(
                        Finding(
                            path=doc.path,
                            line=doc.field_lines.get("contract_paths"),
                            message=err,
                        )
                    )
    return findings


def check_cross_artifacts(
    docs: Sequence[CrossArtifactDoc], *, repo_root: Path | None = None
) -> list[Finding]:
    """Validate cross-artifact links, requirement coverage, and repository grounding."""
    resolved_root = _validate_repo_root(repo_root) if repo_root is not None else None
    resolver = _DocResolver(docs, resolved_root)
    supersedes_targets, superseded_by_targets = _resolved_target_map(docs, resolver)

    findings: list[Finding] = []
    findings.extend(_check_duplicate_doc_ids(docs))
    findings.extend(
        _check_supersession_symmetry(docs, supersedes_targets, superseded_by_targets)
    )
    findings.extend(
        _check_supersession_cycles(docs, supersedes_targets, superseded_by_targets)
    )
    findings.extend(_check_stale_superseded_refs(docs, resolver))
    findings.extend(_check_requirement_coverage(docs))
    if resolved_root is not None:
        findings.extend(_check_repo_grounding(docs, resolved_root))
    return findings


def _collect_cross_check_inputs(
    paths: Sequence[Path], *, allow_extra_keys: bool
) -> tuple[list[FileReport], list[CrossArtifactDoc]]:
    reports: list[FileReport] = []
    cross_docs: list[CrossArtifactDoc] = []
    seen_resolved: set[Path] = set()

    def process_file(path: Path, *, skip_without_frontmatter: bool) -> None:
        text = read_regular_text(path)
        if skip_without_frontmatter:
            first_line = text.split("\n", 1)[0].rstrip("\r")
            if first_line != "---":
                return
        resolved = path.resolve()
        if resolved in seen_resolved:
            return
        seen_resolved.add(resolved)
        report, cross_doc = _analyze_text(
            text,
            str(path),
            allow_extra_keys=allow_extra_keys,
            include_cross_doc=True,
            resolved_path=resolved,
        )
        reports.append(report)
        if cross_doc is not None:
            cross_docs.append(cross_doc)

    for path in paths:
        try:
            st = os.lstat(path)
        except OSError as error:
            raise InputError(f"cannot read {path}: {error}") from error
        if stat.S_ISLNK(st.st_mode):
            raise InputError(f"cannot read {path}: symlinks are not supported")
        if stat.S_ISDIR(st.st_mode):
            for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
                dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_SCAN_DIRS)
                for filename in sorted(filenames):
                    candidate = Path(dirpath) / filename
                    if candidate.suffix != ".md":
                        continue
                    process_file(candidate, skip_without_frontmatter=True)
        else:
            process_file(path, skip_without_frontmatter=False)

    return reports, cross_docs


def _format_finding_line(finding: Finding) -> str:
    if finding.line is not None:
        return f"{finding.path}:{finding.line}: {finding.message}"
    return f"{finding.path}: {finding.message}"


def _format_json(
    reports: list[FileReport], cross_findings: list[Finding] | None = None
) -> str:
    ok = all(not report.findings for report in reports) and not cross_findings
    payload: dict[str, Any] = {
        "ok": ok,
        "files": [
            {
                "path": report.path,
                "type": report.doc_type,
                "status": report.status,
                "findings": [
                    {"line": finding.line, "message": finding.message}
                    for finding in report.findings
                ],
            }
            for report in reports
        ],
    }
    if cross_findings is not None:
        payload["cross_findings"] = [
            {
                "path": finding.path,
                "line": finding.line,
                "message": finding.message,
            }
            for finding in cross_findings
        ]
    return json.dumps(payload, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit JSON validation report",
    )
    parser.add_argument(
        "--allow-extra-keys",
        action="store_true",
        help="allow frontmatter keys outside the default Preflight metadata schema",
    )
    parser.add_argument(
        "--cross-check",
        action="store_true",
        help="run cross-artifact graph, coverage, and optional repository-grounding checks",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="repository root used by --cross-check to validate based_on_ref and contract_paths",
    )
    parser.add_argument(
        "paths",
        metavar="PATH",
        nargs="+",
        type=Path,
        help="artifact Markdown files (or directories with --cross-check) to validate",
    )
    args = parser.parse_args(argv)

    reports: list[FileReport] = []
    cross_findings: list[Finding] | None = None
    try:
        if args.repo_root is not None:
            _validate_repo_root(args.repo_root)
        if args.cross_check:
            reports, cross_docs = _collect_cross_check_inputs(
                args.paths, allow_extra_keys=args.allow_extra_keys
            )
            cross_findings = check_cross_artifacts(cross_docs, repo_root=args.repo_root)
        else:
            for path in args.paths:
                reports.append(check_file(path, allow_extra_keys=args.allow_extra_keys))
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.as_json:
        print(_format_json(reports, cross_findings))
    else:
        for report in reports:
            if not report.findings:
                print(f"PASS {report.path}")
            else:
                for finding in report.findings:
                    print(_format_finding_line(finding))
        if cross_findings:
            for finding in cross_findings:
                print(_format_finding_line(finding))

    has_cross = bool(cross_findings)
    return 0 if all(not report.findings for report in reports) and not has_cross else 1


if __name__ == "__main__":
    raise SystemExit(main())
