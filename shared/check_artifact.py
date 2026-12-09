#!/usr/bin/env python3
"""Mechanically validate Preflight artifact frontmatter, ADR headings, and requirement IDs."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any

_SHARED_DIR = Path(__file__).resolve().parent
if str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from _artifact_cross import (  # noqa: E402
    _validate_contract_path as _validate_contract_path,
    _validate_git_commit_ref as _validate_git_commit_ref,
    _validate_repo_root,
    check_cross_artifacts as _check_cross_artifacts_impl,
)
from _artifact_frontmatter import (  # noqa: E402
    _forbid_keys,
    _parse_frontmatter,
    _require_list,
    _require_scalar,
    _require_string_or_list,
    _validate_positive_int,
    _validate_quoted_iso_date,
)
from _artifact_types import (  # noqa: E402
    ADR_H2_RE,
    ALLOWED_TYPES,
    AMENDMENT_STATUSES,
    DESIGN_ID_PATTERN,
    FENCE_CLOSE_RE,
    FENCE_OPEN_RE,
    ID_PATTERNS,
    KNOWN_KEYS,
    NO_ID_TYPES,
    REQ_BULLET_RE,
    REQ_HEADING_RE,
    REQUIRED_ADR_HEADINGS,
    STANDARD_STATUSES,
    _SKIP_SCAN_DIRS,
    CrossArtifactDoc as CrossArtifactDoc,
    FileReport as FileReport,
    Finding as Finding,
    InputError as InputError,
    _ParsedField,
    read_regular_text,
)


def check_cross_artifacts(
    docs: Sequence[CrossArtifactDoc], *, repo_root: Path | None = None
) -> list[Finding]:
    """Validate cross-artifact links, requirement coverage, and repository grounding."""
    return _check_cross_artifacts_impl(
        docs,
        repo_root=repo_root,
        validate_git_commit_ref=_validate_git_commit_ref,
        validate_contract_path=_validate_contract_path,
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
