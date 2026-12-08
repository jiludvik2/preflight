#!/usr/bin/env python3
"""Mechanically validate Preflight artifact frontmatter, ADR headings, and requirement IDs."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date
import errno
import json
import os
from pathlib import Path
import re
import stat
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


def _parse_frontmatter(
    lines: list[str], path_str: str
) -> tuple[dict[str, _ParsedField], dict[str, int], int, list[Finding], bool]:
    findings: list[Finding] = []
    if not lines or lines[0] != "---":
        findings.append(
            Finding(
                path=path_str,
                line=1,
                message="missing opening frontmatter delimiter '---' on line 1",
            )
        )
        return {}, {}, 0, findings, False

    close_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx] == "---":
            close_idx = idx
            break
    if close_idx is None:
        findings.append(
            Finding(
                path=path_str,
                line=1,
                message="unclosed YAML frontmatter (missing closing '---')",
            )
        )
        return {}, {}, 0, findings, False

    fields: dict[str, _ParsedField] = {}
    invalid_keys: dict[str, int] = {}
    active_key: str | None = None
    active_line = 0
    active_indent: int | None = None
    active_items: list[_ParsedScalar] = []
    active_error = False

    def flush_active_list() -> None:
        nonlocal active_key, active_line, active_indent, active_items, active_error
        if active_key is None:
            return
        if not active_items:
            if not active_error:
                findings.append(
                    Finding(
                        path=path_str,
                        line=active_line,
                        message=f"empty value or list for key {active_key!r}",
                    )
                )
            invalid_keys[active_key] = active_line
        elif active_error:
            invalid_keys[active_key] = active_line
        else:
            fields[active_key] = _ParsedField(
                key=active_key, line=active_line, items=tuple(active_items)
            )
        active_key = None
        active_line = 0
        active_indent = None
        active_items = []
        active_error = False

    for idx in range(1, close_idx):
        line_no = idx + 1
        line = lines[idx]
        if not line.strip() or re.match(r"^[ \t]*#", line):
            continue
        if line.startswith("\t"):
            findings.append(
                Finding(
                    path=path_str,
                    line=line_no,
                    message="tab indentation is not allowed in YAML frontmatter",
                )
            )
            if active_key is not None:
                active_error = True
            continue

        if active_key is not None:
            list_match = re.match(r"^( *)-(?:[ \t]+(.*)|[ \t]*)$", line)
            if list_match is not None:
                indent = len(list_match.group(1))
                if active_indent is None:
                    active_indent = indent
                elif indent != active_indent:
                    findings.append(
                        Finding(
                            path=path_str,
                            line=line_no,
                            message=f"inconsistent list indentation for key {active_key!r}",
                        )
                    )
                    active_error = True
                    continue
                raw_item = (list_match.group(2) or "").strip()
                scalar, err = _parse_scalar(
                    raw_item, line_no, context=f"list item in key {active_key!r}"
                )
                if err is not None or scalar is None:
                    findings.append(
                        Finding(
                            path=path_str,
                            line=line_no,
                            message=err or f"invalid list item in key {active_key!r}",
                        )
                    )
                    active_error = True
                    continue
                active_items.append(scalar)
                continue

        if line.startswith(" "):
            if active_key is not None:
                findings.append(
                    Finding(
                        path=path_str,
                        line=line_no,
                        message=f"nested mapping or invalid indented line under key {active_key!r}",
                    )
                )
                active_error = True
            else:
                findings.append(
                    Finding(
                        path=path_str,
                        line=line_no,
                        message="nested mapping or unexpected indentation in frontmatter",
                    )
                )
            continue

        flush_active_list()

        if re.match(r"^-(?:[ \t]|$)", line):
            findings.append(
                Finding(
                    path=path_str,
                    line=line_no,
                    message="unexpected list item at top level of frontmatter",
                )
            )
            continue

        parsed_mapping = _parse_mapping_line(line)
        if parsed_mapping is None:
            findings.append(
                Finding(
                    path=path_str,
                    line=line_no,
                    message="unparseable frontmatter line",
                )
            )
            continue
        key, rest = parsed_mapping
        if key in fields or key in invalid_keys:
            findings.append(
                Finding(
                    path=path_str,
                    line=line_no,
                    message=f"duplicate frontmatter key {key!r}",
                )
            )
            continue
        if rest.startswith("#"):
            rest = ""
        if not rest:
            active_key = key
            active_line = line_no
            continue
        if rest.startswith("["):
            items, list_errors = _parse_inline_list(rest, line_no, key)
            if list_errors or items is None:
                for err in list_errors:
                    findings.append(Finding(path=path_str, line=line_no, message=err))
                invalid_keys[key] = line_no
            else:
                fields[key] = _ParsedField(key=key, line=line_no, items=items)
            continue

        scalar, err = _parse_scalar(rest, line_no, context=f"key {key!r}")
        if err is not None or scalar is None:
            findings.append(
                Finding(
                    path=path_str,
                    line=line_no,
                    message=err or f"invalid scalar value for key {key!r}",
                )
            )
            invalid_keys[key] = line_no
            continue
        fields[key] = _ParsedField(key=key, line=line_no, scalar=scalar)

    flush_active_list()
    return fields, invalid_keys, close_idx + 1, findings, True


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

    doc_type: str | None = None
    type_valid = False
    if "type" in fields:
        scalar = _require_scalar(fields["type"], path_str, findings)
        if scalar is not None:
            doc_type = scalar.value
            if doc_type in ALLOWED_TYPES:
                type_valid = True
            else:
                findings.append(
                    Finding(
                        path=path_str,
                        line=scalar.line,
                        message=f"invalid document type {doc_type!r}",
                    )
                )
    elif "type" not in invalid_keys:
        findings.append(
            Finding(path=path_str, line=None, message="missing required field 'type'")
        )

    status: str | None = None
    status_valid = False
    if "status" in fields:
        scalar = _require_scalar(fields["status"], path_str, findings)
        if scalar is not None:
            status = scalar.value
            allowed_statuses = (
                AMENDMENT_STATUSES
                if doc_type == "design-amendment"
                else STANDARD_STATUSES
                if type_valid
                else STANDARD_STATUSES | AMENDMENT_STATUSES
            )
            if status in allowed_statuses:
                status_valid = True
            else:
                allowed_list = ", ".join(sorted(allowed_statuses))
                scope_label = f"type {doc_type!r}" if type_valid else "document"
                findings.append(
                    Finding(
                        path=path_str,
                        line=scalar.line,
                        message=f"invalid status {status!r} for {scope_label} (expected one of: {allowed_list})",
                    )
                )
    elif "status" not in invalid_keys:
        findings.append(
            Finding(path=path_str, line=None, message="missing required field 'status'")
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

    if doc_type in NO_ID_TYPES:
        _forbid_keys(
            ("id",),
            fields,
            invalid_keys,
            path_str,
            findings,
            f"for type {doc_type!r}",
        )
    else:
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
                    and ID_PATTERNS["design-amendment"].fullmatch(
                        fields["id"].scalar.value
                    )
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

    if not status_valid or status is None:
        return doc_type, status, findings

    if doc_type == "design-amendment":
        _validate_amendment_lifecycle(status, fields, invalid_keys, path_str, findings)
    else:
        _validate_standard_lifecycle(
            doc_type, status, fields, invalid_keys, path_str, findings
        )

    return doc_type, status, findings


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
        has_rev = "based_on_revision" in fields or "based_on_revision" in invalid_keys
        has_ref = "based_on_ref" in fields or "based_on_ref" in invalid_keys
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


def _check_requirement_ids(
    body_lines: list[tuple[int, str]], path_str: str
) -> list[Finding]:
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
    return findings


def check_text(
    text: str, path: str | Path = "<string>", *, allow_extra_keys: bool = False
) -> FileReport:
    """Validate Preflight artifact Markdown content and return a FileReport."""
    path_str = str(path)
    lines = [line.rstrip("\r") for line in text.split("\n")]
    fields, invalid_keys, body_start_idx, parse_findings, fm_ok = _parse_frontmatter(
        lines, path_str
    )
    if not fm_ok:
        return FileReport(
            path=path_str,
            doc_type=None,
            status=None,
            findings=tuple(parse_findings),
        )

    doc_type, status, meta_findings = _validate_metadata(
        fields, invalid_keys, path_str, allow_extra_keys=allow_extra_keys
    )
    findings: list[Finding] = [*parse_findings, *meta_findings]

    if doc_type in ("adr", "requirements"):
        body_lines = _iter_body_lines_outside_fences(lines, body_start_idx)
        if doc_type == "adr":
            findings.extend(_check_adr_headings(body_lines, path_str))
        elif doc_type == "requirements":
            findings.extend(_check_requirement_ids(body_lines, path_str))

    return FileReport(
        path=path_str,
        doc_type=doc_type,
        status=status,
        findings=tuple(findings),
    )


def check_file(path: Path, *, allow_extra_keys: bool = False) -> FileReport:
    """Read and validate one regular UTF-8 artifact file."""
    text = read_regular_text(path)
    return check_text(text, path=str(path), allow_extra_keys=allow_extra_keys)


def _format_json(reports: list[FileReport]) -> str:
    payload: dict[str, Any] = {
        "ok": all(not report.findings for report in reports),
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
        "paths",
        metavar="PATH",
        nargs="+",
        type=Path,
        help="artifact Markdown files to validate",
    )
    args = parser.parse_args(argv)

    reports: list[FileReport] = []
    try:
        for path in args.paths:
            reports.append(check_file(path, allow_extra_keys=args.allow_extra_keys))
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.as_json:
        print(_format_json(reports))
    else:
        for report in reports:
            if not report.findings:
                print(f"PASS {report.path}")
            else:
                for finding in report.findings:
                    if finding.line is not None:
                        print(f"{finding.path}:{finding.line}: {finding.message}")
                    else:
                        print(f"{finding.path}: {finding.message}")

    return 0 if all(not report.findings for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
