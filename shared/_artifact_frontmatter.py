"""Frontmatter YAML subset parser and typed scalar/list validators."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import re

from _artifact_types import (
    BOOL_LITERALS,
    DOUBLE_QUOTE_ESCAPES,
    Finding,
    ISO_DATE_PATTERN,
    NULL_LITERALS,
    PLACEHOLDER_PATTERN,
    UNQUOTED_SPECIAL_STARTS,
    _ParsedField,
    _ParsedScalar,
)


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
