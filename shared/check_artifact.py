#!/usr/bin/env python3
"""Validate Preflight artifact frontmatter, ADR headings, and requirement IDs."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import stat
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

_SHARED_DIR = Path(__file__).resolve().parent
if str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

import _artifact_body as _ab  # noqa: E402
import _artifact_types as _at  # noqa: E402
from _artifact_cross import (  # noqa: E402
    _validate_contract_path as _validate_contract_path,
    _validate_git_commit_ref as _validate_git_commit_ref,
    _validate_repo_root,
    check_cross_artifacts as _check_cross_artifacts_impl,
)
from _artifact_types import (  # noqa: E402
    CrossArtifactDoc as CrossArtifactDoc,
    FileReport as FileReport,
    Finding as Finding,
    FrontmatterResult,
    InputError as InputError,
    ParsedField,
    ParsedScalar,
    parse_frontmatter,
    read_regular_text,
)
from _preflight_io import (  # noqa: E402
    IoError,
    extract_glossary_terms,
    iter_markdown_outside_fences,
    read_stdin_text,
)

_COMMON = frozenset({"type", "status"})
_SUPERSEDED_OPT = frozenset({"superseded_by", "supersession_reason"})
_REV_PAIR = frozenset({"based_on_revision", "based_on_ref"})
_ACC_REQ = frozenset({"accepted_on", "acceptance_ref"})
_AMEND_REQ = frozenset({"id", "design_id", "affected_scopes", *_REV_PAIR})
_LIST_ONLY = frozenset({"contract_paths", "affected_scopes"})
_STR_OR_LIST = frozenset({"supersedes", "superseded_by"})
_POS_INTS = frozenset({"revision", "based_on_revision", "incorporated_revision"})
_DURABLE_BODY_TYPES = _at.ALLOWED_TYPES - {"roadmap"}


def _policy_for(
    doc_type: str, status: str | None
) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    if doc_type == "design-amendment":
        base = _at.KNOWN_KEYS - {
            "contract_paths",
            "revision",
            "supersedes",
            *_SUPERSEDED_OPT,
        }
        if status in ("proposed", "rejected"):
            return _COMMON | _AMEND_REQ, _COMMON | _AMEND_REQ, base
        if status == "incorporated":
            req = _COMMON | _AMEND_REQ | {"incorporated_revision"} | _ACC_REQ
            return req, req, base
        return _COMMON | {"id", "design_id", "affected_scopes"}, base, base
    no_id = doc_type in _at.NO_ID_TYPES
    is_api, is_adr = doc_type == "api-contract", doc_type == "adr"
    base_req = (
        _COMMON
        | (frozenset() if no_id else {"id"})
        | ({"contract_paths"} if is_api else set())
    )
    disallowed = (
        {"design_id", "affected_scopes"}
        | (frozenset() if is_api else {"contract_paths"})
        | ({"id"} if no_id else set())
        | ({"revision", *_REV_PAIR} if is_adr else set())
    )
    allowed = _at.KNOWN_KEYS - disallowed
    if status == "proposed":
        opt = {"supersedes"} if is_adr else _REV_PAIR | {"supersedes"}
        return base_req, base_req | opt, allowed
    if status in ("accepted", "superseded"):
        req = base_req | _ACC_REQ | (frozenset() if is_adr else {"revision"})
        opt = {"supersedes"} | (_SUPERSEDED_OPT if status == "superseded" else set())
        return req, req | opt, allowed
    return base_req, allowed, allowed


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


@dataclass
class _Validator:
    path: str
    fm: FrontmatterResult
    findings: list[Finding] = field(default_factory=list)

    def err(self, line: int | None, msg: str) -> None:
        self.findings.append(Finding(self.path, line, msg))

    def _line(self, key: str) -> int | None:
        return (
            self.fm.fields[key].line
            if key in self.fm.fields
            else self.fm.invalid_keys.get(key)
        )

    def _check_sc(self, sc: ParsedScalar, key: str) -> bool:
        if sc.is_null or not sc.value.strip():
            self.err(sc.line, f"frontmatter field {key!r} must not be empty")
            return False
        if _at.PLACEHOLDER_PATTERN.search(sc.value):
            self.err(
                sc.line,
                f"frontmatter field {key!r} contains unresolved placeholder {sc.value!r}",
            )
            return False
        return True

    def _req_sc(self, fo: ParsedField) -> ParsedScalar | None:
        if fo.scalar is None:
            self.err(
                fo.line,
                f"frontmatter field {fo.key!r} must be a non-empty scalar string",
            )
            return None
        return fo.scalar if self._check_sc(fo.scalar, fo.key) else None

    def _check_date(self, fo: ParsedField) -> None:
        if (sc := self._req_sc(fo)) is None:
            return
        if not sc.quoted:
            self.err(
                sc.line,
                f"frontmatter field {fo.key!r} must be a quoted ISO date YYYY-MM-DD",
            )
        elif _at.ISO_DATE_PATTERN.fullmatch(sc.value) is None:
            self.err(
                sc.line,
                f"frontmatter field {fo.key!r} {sc.value!r} is not a YYYY-MM-DD date",
            )
        else:
            try:
                datetime.date.fromisoformat(sc.value)
            except ValueError:
                self.err(
                    sc.line,
                    f"frontmatter field {fo.key!r} {sc.value!r} is not a valid calendar date",
                )

    def _check_type_status(self) -> tuple[str | None, bool, str | None, bool]:
        fields, inv = self.fm.fields, self.fm.invalid_keys
        doc_type, type_ok = None, False
        if "type" not in fields:
            if "type" not in inv:
                self.err(None, "missing required field 'type'")
        elif (ts := self._req_sc(fields["type"])) is not None:
            doc_type, type_ok = ts.value, ts.value in _at.ALLOWED_TYPES
            if not type_ok:
                self.err(ts.line, f"invalid document type {doc_type!r}")
        if "status" not in fields:
            if "status" not in inv:
                self.err(None, "missing required field 'status'")
            return doc_type, type_ok, None, False
        if (ss := self._req_sc(fields["status"])) is None:
            return doc_type, type_ok, None, False
        allowed = (
            _at.AMENDMENT_STATUSES
            if doc_type == "design-amendment"
            else (
                _at.STANDARD_STATUSES
                if type_ok
                else _at.STANDARD_STATUSES | _at.AMENDMENT_STATUSES
            )
        )
        if ss.value in allowed:
            return doc_type, type_ok, ss.value, True
        scope = f"type {doc_type!r}" if type_ok else "document"
        self.err(
            ss.line,
            f"invalid status {ss.value!r} for {scope} (expected one of: {', '.join(sorted(allowed))})",
        )
        return doc_type, type_ok, ss.value, False

    def _check_design_id(self, fo: ParsedField) -> None:
        if (s := self._req_sc(fo)) is None:
            return
        if _at.DESIGN_ID_PATTERN.fullmatch(s.value) is None:
            self.err(
                s.line,
                f"field 'design_id' {s.value!r} does not match {_at.DESIGN_ID_PATTERN.pattern}",
            )
        elif (
            "id" in self.fm.fields
            and (id_s := self.fm.fields["id"].scalar)
            and _at.ID_PATTERNS["design-amendment"].fullmatch(id_s.value)
            and not id_s.value.startswith(s.value + "-AMENDMENT-")
        ):
            self.err(
                id_s.line,
                f"amendment id {id_s.value!r} does not match design_id {s.value!r}",
            )

    def _check_list(self, field_obj: ParsedField) -> None:
        if not field_obj.items:
            self.err(
                field_obj.line,
                f"frontmatter field {field_obj.key!r} must be a nonempty list",
            )
            return
        for item in field_obj.items:
            self._check_sc(item, field_obj.key)

    def _check_field(self, key: str, doc_type: str) -> None:
        field_obj = self.fm.fields[key]
        if key == "id":
            pat = _at.ID_PATTERNS.get(doc_type)
            if (
                pat
                and (scalar := self._req_sc(field_obj))
                and not pat.fullmatch(scalar.value)
            ):
                self.err(
                    scalar.line,
                    f"field 'id' {scalar.value!r} does not match {pat.pattern} for type {doc_type!r}",
                )
        elif key == "design_id":
            self._check_design_id(field_obj)
        elif key == "accepted_on":
            self._check_date(field_obj)
        elif key in _POS_INTS:
            if (scalar := self._req_sc(field_obj)) is not None and (
                not scalar.is_int or int(scalar.value) < 1
            ):
                self.err(
                    scalar.line,
                    f"frontmatter field {key!r} must be an unquoted positive integer",
                )
        elif key in _LIST_ONLY or (key in _STR_OR_LIST and field_obj.items is not None):
            self._check_list(field_obj)
        elif key not in _COMMON:
            self._req_sc(field_obj)

    def _check_cross_rules(self, doc_type: str, status: str, present: set[str]) -> None:
        if (
            doc_type not in {"adr", "design-amendment"}
            and status == "proposed"
            and ("based_on_revision" in present) != ("based_on_ref" in present)
        ):
            k, o = (
                ("based_on_revision", "based_on_ref")
                if "based_on_revision" in present
                else ("based_on_ref", "based_on_revision")
            )
            self.err(self._line(k), f"proposed revision with {k!r} requires {o!r}")
        if (
            doc_type != "design-amendment"
            and status == "superseded"
            and not present.intersection(_SUPERSEDED_OPT)
        ):
            self.err(
                None,
                "superseded document requires 'superseded_by' or 'supersession_reason'",
            )
        if doc_type == "design-amendment" and status == "incorporated":
            b, i = (
                self.fm.fields.get("based_on_revision"),
                self.fm.fields.get("incorporated_revision"),
            )
            if (
                b
                and b.scalar
                and b.scalar.is_int
                and i
                and i.scalar
                and i.scalar.is_int
                and int(i.scalar.value) <= int(b.scalar.value)
            ):
                self.err(
                    i.line,
                    f"field 'incorporated_revision' ({i.scalar.value}) must exceed 'based_on_revision' ({b.scalar.value})",
                )

    def validate(self, *, allow_extra_keys: bool) -> tuple[str | None, str | None]:
        present = set(self.fm.fields) | set(self.fm.invalid_keys)
        if not allow_extra_keys:
            for k in sorted(present - _at.KNOWN_KEYS):
                self.err(self._line(k), f"unknown frontmatter key {k!r}")
        doc_type, type_ok, status, status_ok = self._check_type_status()
        if not type_ok or doc_type is None:
            return doc_type, status
        req, allowed, base_allowed = _policy_for(
            doc_type, status if status_ok else None
        )
        for k in sorted(req - present):
            self.err(None, f"missing required field {k!r} for type {doc_type!r}")
        for k in sorted((present & _at.KNOWN_KEYS) - allowed):
            if k not in base_allowed or not status_ok or not status:
                reason = f"for type {doc_type!r}"
            elif doc_type == "design-amendment":
                reason = f"for {doc_type} with status {status!r}"
            else:
                reason = f"when status is {status!r}"
            self.err(self._line(k), f"field {k!r} is forbidden {reason}")
        for k in sorted(set(self.fm.fields) & allowed):
            self._check_field(k, doc_type)
        if status_ok and status:
            self._check_cross_rules(doc_type, status, present)
        return doc_type, status


def _check_adr_headings(
    body_lines: Sequence[tuple[int, str]], path: str
) -> list[Finding]:
    expected = {name: idx for idx, name in enumerate(_at.REQUIRED_ADR_HEADINGS)}
    first_seen: dict[str, int] = {}
    max_rank = -1
    findings: list[Finding] = []
    for line_no, line in body_lines:
        if line.lstrip().startswith("###") or (m := _at.ADR_H2_RE.match(line)) is None:
            continue
        title = re.sub(r"(?:^|\s+)#+$", "", (m.group(1) or "").strip()).strip()
        if (rank := expected.get(title)) is None:
            findings.append(
                Finding(path, line_no, f"unexpected ADR level-two heading {title!r}")
            )
        elif title in first_seen:
            findings.append(
                Finding(
                    path,
                    line_no,
                    f"duplicate ADR level-two heading {title!r} (first defined at line {first_seen[title]})",
                )
            )
        else:
            first_seen[title] = line_no
            if rank < max_rank:
                findings.append(
                    Finding(
                        path, line_no, f"out-of-order ADR level-two heading {title!r}"
                    )
                )
            else:
                max_rank = rank
    findings.extend(
        Finding(path, None, f"missing required ADR level-two heading {req!r}")
        for req in _at.REQUIRED_ADR_HEADINGS
        if req not in first_seen
    )
    return findings


def _scan_reqs(
    body_lines: Sequence[tuple[int, str]], path: str
) -> tuple[dict[str, int], list[Finding]]:
    findings: list[Finding] = []
    seen: dict[str, int] = {}
    for line_no, line in body_lines:
        if (
            match := _at.REQ_HEADING_RE.match(line) or _at.REQ_BULLET_RE.match(line)
        ) is None:
            continue
        rid = match.group(1)
        if rid in seen:
            findings.append(
                Finding(
                    path,
                    line_no,
                    f"duplicate requirement ID {rid!r} (first defined at line {seen[rid]})",
                )
            )
        else:
            seen[rid] = line_no
    return seen, findings


def _parse_pos_int_field(fields: dict[str, ParsedField], key: str) -> int | None:
    fo = fields.get(key)
    if fo is None or fo.scalar is None or not fo.scalar.is_int:
        return None
    try:
        val = int(fo.scalar.value)
    except ValueError:
        return None
    return val if val >= 1 else None


def _extract_cross_doc(
    report: FileReport,
    fields: dict[str, ParsedField],
    defined_reqs: dict[str, int],
    body_lines: Sequence[tuple[int, str]],
    resolved_path: Path | None,
) -> CrossArtifactDoc:
    sc = {
        k: (fo.scalar.value, fo.scalar.line)
        for k in (
            "id",
            "based_on_ref",
            "design_id",
            "revision",
            "based_on_revision",
            "incorporated_revision",
        )
        if (fo := fields.get(k)) and fo.scalar
    }
    ls: dict[str, tuple[tuple[str, ...], int]] = {}
    for k, allow_sc in (
        ("supersedes", True),
        ("superseded_by", True),
        ("contract_paths", False),
    ):
        if (fo := fields.get(k)) is not None:
            if fo.items is not None:
                ls[k] = (tuple(i.value for i in fo.items), fo.line)
            elif allow_sc and fo.scalar:
                ls[k] = ((fo.scalar.value,), fo.line)
    field_lines = {k: v[1] for k, v in (*sc.items(), *ls.items())}
    return CrossArtifactDoc(
        report.path,
        report.doc_type,
        sc["id"][0] if "id" in sc else None,
        report.status,
        ls["supersedes"][0] if "supersedes" in ls else (),
        ls["superseded_by"][0] if "superseded_by" in ls else (),
        sc["based_on_ref"][0] if "based_on_ref" in sc else None,
        ls["contract_paths"][0] if "contract_paths" in ls else (),
        defined_reqs,
        tuple(body_lines),
        field_lines,
        resolved_path,
        design_id=sc["design_id"][0] if "design_id" in sc else None,
        revision=_parse_pos_int_field(fields, "revision"),
        based_on_revision=_parse_pos_int_field(fields, "based_on_revision"),
        incorporated_revision=_parse_pos_int_field(fields, "incorporated_revision"),
    )


@dataclass(frozen=True)
class _AnalyzeOpts:
    allow_extra_keys: bool = False
    include_cross_doc: bool = False
    allow_untyped_markdown: bool = False
    strict_historical: bool = False
    approved_terms: frozenset[str] = frozenset()
    defer_placeholder_check: bool = False


@dataclass(frozen=True)
class _BodyContext:
    path: str
    doc_type: str | None
    doc_id: str | None
    status: str | None
    strict_historical: bool
    approved_terms: frozenset[str] = frozenset()
    defer_placeholder_check: bool = False


def _run_body_checks(
    body_lines: Sequence[tuple[int, str]],
    ctx: _BodyContext,
) -> tuple[dict[str, int], list[Finding]]:
    findings: list[Finding] = []
    defined_reqs: dict[str, int] = {}
    if ctx.doc_type == "adr":
        findings.extend(_check_adr_headings(body_lines, ctx.path))
        findings.extend(
            _ab.check_adr_body(
                body_lines,
                ctx.path,
                doc_id=ctx.doc_id,
                status=ctx.status,
                strict_historical=ctx.strict_historical,
            )
        )
    elif ctx.doc_type == "requirements":
        defined_reqs, req_findings = _scan_reqs(body_lines, ctx.path)
        findings.extend(req_findings)
    if ctx.doc_type in _DURABLE_BODY_TYPES:
        findings.extend(
            _ab.check_transient_execution_headings(
                body_lines,
                ctx.path,
                status=ctx.status,
                strict_historical=ctx.strict_historical,
            )
        )
    if not ctx.defer_placeholder_check:
        findings.extend(
            _ab.check_unapproved_placeholder_labels(
                body_lines,
                ctx.path,
                status=ctx.status,
                strict_historical=ctx.strict_historical,
                approved_terms=ctx.approved_terms,
            )
        )
        if ctx.doc_type in _DURABLE_BODY_TYPES:
            findings.extend(
                _ab.check_transient_delivery_ids(
                    body_lines,
                    ctx.path,
                    status=ctx.status,
                    strict_historical=ctx.strict_historical,
                    approved_terms=ctx.approved_terms,
                )
            )
    findings.extend(_ab.check_decision_tables(body_lines, ctx.path))
    return defined_reqs, findings


def _analyze_text(
    text: str,
    path: str | Path = "<string>",
    *,
    opts: _AnalyzeOpts | None = None,
    resolved_path: Path | None = None,
) -> tuple[FileReport, CrossArtifactDoc | None]:
    cfg = opts or _AnalyzeOpts()
    path_str = str(path)
    if cfg.allow_untyped_markdown and text.split("\n", 1)[0].rstrip("\r") != "---":
        body_lines = list(iter_markdown_outside_fences(text))
        findings = _ab.check_decision_tables(body_lines, path_str)
        return FileReport(path_str, None, None, tuple(findings)), None
    fm = parse_frontmatter(text, path_str)
    if not fm.ok:
        return FileReport(path_str, None, None, fm.findings), None
    v = _Validator(path_str, fm)
    doc_type, status = v.validate(allow_extra_keys=cfg.allow_extra_keys)
    findings = [*fm.findings, *v.findings]
    offset = fm.body_start_line - 1
    body_lines = [
        (r + offset, ln) for r, ln in iter_markdown_outside_fences(fm.body_text)
    ]
    id_field = fm.fields.get("id")
    doc_id = id_field.scalar.value if id_field and id_field.scalar else None
    ctx = _BodyContext(
        path_str,
        doc_type,
        doc_id,
        status,
        cfg.strict_historical,
        cfg.approved_terms,
        cfg.defer_placeholder_check,
    )
    defined_reqs, body_findings = _run_body_checks(body_lines, ctx)
    findings.extend(body_findings)
    report = FileReport(path_str, doc_type, status, tuple(findings))
    cross = (
        _extract_cross_doc(report, fm.fields, defined_reqs, body_lines, resolved_path)
        if cfg.include_cross_doc
        else None
    )
    return report, cross


def check_text(
    text: str,
    path: str | Path = "<string>",
    *,
    allow_extra_keys: bool = False,
    allow_untyped_markdown: bool = False,
    strict_historical: bool = False,
) -> FileReport:
    """Validate Preflight artifact Markdown content and return a FileReport."""
    opts = _AnalyzeOpts(
        allow_extra_keys=allow_extra_keys,
        allow_untyped_markdown=allow_untyped_markdown,
        strict_historical=strict_historical,
    )
    return _analyze_text(text, path=path, opts=opts)[0]


def check_file(
    path: Path,
    *,
    allow_extra_keys: bool = False,
    allow_untyped_markdown: bool = False,
    strict_historical: bool = False,
    approved_terms: frozenset[str] = frozenset(),
) -> FileReport:
    """Read and validate one regular UTF-8 artifact file."""
    opts = _AnalyzeOpts(
        allow_extra_keys=allow_extra_keys,
        allow_untyped_markdown=allow_untyped_markdown,
        strict_historical=strict_historical,
        approved_terms=approved_terms,
    )
    return _analyze_text(read_regular_text(path), path=str(path), opts=opts)[0]


def _load_glossary_terms(paths: Sequence[Path]) -> frozenset[str]:
    terms: set[str] = set()
    for path in paths:
        terms.update(extract_glossary_terms(read_regular_text(path)))
    return frozenset(terms)


@dataclass
class _ScanCollector:
    opts: _AnalyzeOpts
    reports: list[FileReport] = field(default_factory=list)
    cross_docs: list[CrossArtifactDoc] = field(default_factory=list)
    seen: set[Path] = field(default_factory=set)
    body_records: list[tuple[int, str | None, tuple[tuple[int, str], ...]]] = field(
        default_factory=list
    )
    accepted_terms: set[str] = field(default_factory=set)

    def add(self, path: Path, *, skip_without_frontmatter: bool) -> None:
        text = read_regular_text(path)
        if (
            skip_without_frontmatter
            and not self.opts.allow_untyped_markdown
            and text.split("\n", 1)[0].rstrip("\r") != "---"
        ):
            return
        if (resolved := path.resolve()) in self.seen:
            return
        self.seen.add(resolved)
        report, cross = _analyze_text(
            text,
            str(path),
            opts=self.opts,
            resolved_path=resolved,
        )
        idx = len(self.reports)
        self.reports.append(report)
        if cross is not None:
            self.cross_docs.append(cross)
            if self.opts.defer_placeholder_check and report.doc_type is not None:
                self.body_records.append((idx, report.status, cross.body_lines))
                if report.status == "accepted":
                    self.accepted_terms.update(
                        _ab.extract_accepted_doc_terms(cross.body_lines)
                    )

    def finalize_deferred_placeholders(self) -> None:
        if not self.opts.defer_placeholder_check:
            return
        merged = self.opts.approved_terms | frozenset(self.accepted_terms)
        for idx, status, body_lines in self.body_records:
            rep = self.reports[idx]
            extra = _ab.check_unapproved_placeholder_labels(
                body_lines,
                rep.path,
                status=status,
                strict_historical=self.opts.strict_historical,
                approved_terms=merged,
            )
            if rep.doc_type in _DURABLE_BODY_TYPES:
                extra.extend(
                    _ab.check_transient_delivery_ids(
                        body_lines,
                        rep.path,
                        status=status,
                        strict_historical=self.opts.strict_historical,
                        approved_terms=merged,
                    )
                )
            if extra:
                self.reports[idx] = FileReport(
                    rep.path,
                    rep.doc_type,
                    rep.status,
                    (*rep.findings, *extra),
                )

    def walk_dir(self, root_dir: Path) -> None:
        for dirpath, dirnames, filenames in os.walk(root_dir, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in _at.SKIP_SCAN_DIRS)
            for filename in sorted(filenames):
                if filename.endswith(".md"):
                    self.add(Path(dirpath) / filename, skip_without_frontmatter=True)


def _collect_cross_check_inputs(
    paths: Sequence[Path], *, opts: _AnalyzeOpts
) -> tuple[list[FileReport], list[CrossArtifactDoc]]:
    if any(str(p) == "-" for p in paths):
        raise InputError("stdin ('-') is not supported with --cross-check")
    collector = _ScanCollector(opts=opts)
    for path in paths:
        try:
            st = os.lstat(path)
        except OSError as error:
            raise InputError(f"cannot read {path}: {error}") from error
        if stat.S_ISLNK(st.st_mode):
            raise InputError(f"cannot read {path}: symlinks are not supported")
        if stat.S_ISDIR(st.st_mode):
            collector.walk_dir(path)
        else:
            collector.add(path, skip_without_frontmatter=False)
    collector.finalize_deferred_placeholders()
    return collector.reports, collector.cross_docs


def _fmt(f: Finding) -> str:
    return (
        f"{f.path}:{f.line}: {f.message}"
        if f.line is not None
        else f"{f.path}: {f.message}"
    )


def _emit_output(
    reports: list[FileReport], cross_findings: list[Finding] | None, *, as_json: bool
) -> int:
    ok = all(not r.findings for r in reports) and not cross_findings
    if as_json:
        files_json = [
            {
                "path": r.path,
                "type": r.doc_type,
                "status": r.status,
                "findings": [
                    {"line": f.line, "message": f.message} for f in r.findings
                ],
            }
            for r in reports
        ]
        payload: dict[str, object] = {"ok": ok, "files": files_json}
        if cross_findings is not None:
            payload["cross_findings"] = [
                {"path": f.path, "line": f.line, "message": f.message}
                for f in cross_findings
            ]
        print(json.dumps(payload, indent=2))
    else:
        for report in reports:
            print(
                f"PASS {report.path}"
                if not report.findings
                else "\n".join(_fmt(f) for f in report.findings)
            )
        for f in cross_findings or ():
            print(_fmt(f))
    return 0 if ok else 1


def _check_single_cli_inputs(
    paths: Sequence[Path], *, opts: _AnalyzeOpts
) -> list[FileReport]:
    stdin_count = sum(1 for p in paths if str(p) == "-")
    if stdin_count > 1:
        raise InputError("stdin ('-') may only be passed once")
    reports: list[FileReport] = []
    for p in paths:
        if str(p) == "-":
            try:
                text = read_stdin_text()
            except IoError as error:
                raise InputError(str(error)) from error
            reports.append(_analyze_text(text, path="<stdin>", opts=opts)[0])
        else:
            reports.append(
                check_file(
                    p,
                    allow_extra_keys=opts.allow_extra_keys,
                    allow_untyped_markdown=opts.allow_untyped_markdown,
                    strict_historical=opts.strict_historical,
                    approved_terms=opts.approved_terms,
                )
            )
    return reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit JSON validation report",
    )
    parser.add_argument(
        "--allow-extra-keys", action="store_true", help="allow unknown frontmatter keys"
    )
    parser.add_argument(
        "--allow-untyped-markdown",
        action="store_true",
        help="allow Markdown files without YAML frontmatter (validating only typed decision-table blocks)",
    )
    parser.add_argument(
        "--strict-historical",
        action="store_true",
        help="enforce ADR body purity, placeholder-label, and durable-scope lints on accepted, incorporated, and superseded docs as well",
    )
    parser.add_argument(
        "--cross-check",
        action="store_true",
        help="run cross-artifact and repo-grounding checks",
    )
    parser.add_argument(
        "--glossary",
        action="append",
        type=Path,
        default=[],
        help="governing glossary or dictionary file supplying approved domain terms",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="repo root for --cross-check grounding",
    )
    parser.add_argument(
        "paths",
        metavar="PATH",
        nargs="+",
        type=Path,
        help="artifact files, directories (with --cross-check), or '-' for stdin",
    )
    args = parser.parse_args(argv)
    try:
        if args.repo_root is not None:
            _validate_repo_root(args.repo_root)
        approved_terms = _load_glossary_terms(args.glossary)
        if args.cross_check:
            opts = _AnalyzeOpts(
                allow_extra_keys=args.allow_extra_keys,
                include_cross_doc=True,
                allow_untyped_markdown=args.allow_untyped_markdown,
                strict_historical=args.strict_historical,
                approved_terms=approved_terms,
                defer_placeholder_check=True,
            )
            reports, cross_docs = _collect_cross_check_inputs(args.paths, opts=opts)
            cross_findings: list[Finding] | None = check_cross_artifacts(
                cross_docs, repo_root=args.repo_root
            )
        else:
            opts = _AnalyzeOpts(
                allow_extra_keys=args.allow_extra_keys,
                allow_untyped_markdown=args.allow_untyped_markdown,
                strict_historical=args.strict_historical,
                approved_terms=approved_terms,
            )
            reports = _check_single_cli_inputs(args.paths, opts=opts)
            cross_findings = None
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return _emit_output(reports, cross_findings, as_json=args.as_json)


if __name__ == "__main__":
    raise SystemExit(main())
