"""Cross-artifact consistency, requirement coverage, and repository grounding checks."""

from __future__ import annotations

from collections.abc import Callable, Sequence
import os
from pathlib import Path, PureWindowsPath
import posixpath
import stat
import subprocess
from typing import Any

from _artifact_types import (
    ACCEPTANCE_HEADING_RE,
    CrossArtifactDoc,
    DOC_ID_REF_RE,
    Finding,
    HEADING_RE,
    InputError,
    REQ_BULLET_RE,
    REQ_HEADING_RE,
    REQ_ID_RE,
)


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
    docs: Sequence[CrossArtifactDoc],
    resolved_root: Path,
    *,
    validate_git_commit_ref: Callable[
        [str, Path], str | None
    ] = _validate_git_commit_ref,
    validate_contract_path: Callable[[str, Path], str | None] = _validate_contract_path,
) -> list[Finding]:
    findings: list[Finding] = []
    ref_cache: dict[str, str | None] = {}
    contract_cache: dict[str, str | None] = {}
    for doc in docs:
        if doc.based_on_ref is not None:
            ref = doc.based_on_ref
            if ref not in ref_cache:
                ref_cache[ref] = validate_git_commit_ref(ref, resolved_root)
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
                    contract_cache[raw_path] = validate_contract_path(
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
    docs: Sequence[CrossArtifactDoc],
    *,
    repo_root: Path | None = None,
    validate_git_commit_ref: Callable[
        [str, Path], str | None
    ] = _validate_git_commit_ref,
    validate_contract_path: Callable[[str, Path], str | None] = _validate_contract_path,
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
        findings.extend(
            _check_repo_grounding(
                docs,
                resolved_root,
                validate_git_commit_ref=validate_git_commit_ref,
                validate_contract_path=validate_contract_path,
            )
        )
    return findings
