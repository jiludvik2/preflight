"""Cross-artifact consistency, requirement coverage, and repository grounding checks."""

from __future__ import annotations

import os
import posixpath
import stat
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

import _artifact_types as _at
from _artifact_types import CrossArtifactDoc, Finding, InputError

_GIT_TIMEOUT_SECONDS = 30


def _norm_posix(raw_path: str) -> str:
    return posixpath.normpath(raw_path.replace("\\", "/"))


def _label(doc: CrossArtifactDoc) -> str:
    return doc.doc_id if doc.doc_id is not None else doc.path


def _validate_repo_root(repo_root: Path) -> Path:
    try:
        st = os.stat(repo_root)
    except OSError as error:
        raise InputError(f"invalid --repo-root {repo_root}: {error}") from error
    if not stat.S_ISDIR(st.st_mode):
        raise InputError(f"invalid --repo-root {repo_root}: not a directory")
    return repo_root.resolve()


def _resolve_map(
    docs: Sequence[CrossArtifactDoc], root: Path | None
) -> tuple[dict[str, list[int]], dict[Path, list[int]]]:
    by_key: dict[str, list[int]] = {}
    by_resolved: dict[Path, list[int]] = {}
    for idx, doc in enumerate(docs):
        if doc.doc_id is not None:
            by_key.setdefault(doc.doc_id, []).append(idx)
        norm = _norm_posix(doc.path)
        by_key.setdefault(norm, []).append(idx)
        p_obj = Path(doc.path)
        fb = (root / norm) if root is not None and not p_obj.is_absolute() else p_obj
        resolved = doc.resolved_path or fb.resolve(strict=False)
        by_resolved.setdefault(resolved, []).append(idx)
        if root is not None and resolved.is_relative_to(root):
            by_key.setdefault(
                _norm_posix(resolved.relative_to(root).as_posix()), []
            ).append(idx)
    return by_key, by_resolved


def _resolve_ref(
    ref: str,
    root: Path | None,
    by_key: dict[str, list[int]],
    by_resolved: dict[Path, list[int]],
) -> tuple[int, ...]:
    norm = _norm_posix(ref)
    hits = list(dict.fromkeys([*by_key.get(ref, ()), *by_key.get(norm, ())]))
    if not hits and ("/" in ref or "\\" in ref or ref.endswith(".md")):
        is_abs = (
            Path(ref).is_absolute()
            or ref.startswith(("/", "\\"))
            or PureWindowsPath(ref).is_absolute()
        )
        base = root / norm if root is not None and not is_abs else Path(ref)
        hits = list(dict.fromkeys(by_resolved.get(base.resolve(strict=False), ())))
    return tuple(hits)


def _adjacent_draft_pair(
    first: CrossArtifactDoc, second: CrossArtifactDoc
) -> tuple[CrossArtifactDoc, CrossArtifactDoc] | None:
    """Return (baseline, draft) for an exact adjacent non-ADR revision draft pair."""
    if first.doc_type != second.doc_type or first.doc_type == "adr":
        return None
    for base, draft in ((first, second), (second, first)):
        base_p = base.resolved_path or Path(_norm_posix(base.path))
        draft_p = draft.resolved_path or Path(_norm_posix(draft.path))
        if (
            base.status == "accepted"
            and base.revision is not None
            and not base_p.name.endswith(".draft.md")
            and draft.status == "proposed"
            and draft.based_on_revision is not None
            and draft_p.parent == base_p.parent
            and draft_p.name == f"{base_p.stem}.draft.md"
        ):
            return base, draft
    return None


def _check_duplicate_doc_ids(docs: Sequence[CrossArtifactDoc]) -> list[Finding]:
    findings: list[Finding] = []
    groups: dict[str, list[CrossArtifactDoc]] = {}
    for doc in docs:
        if doc.doc_id is not None:
            groups.setdefault(doc.doc_id, []).append(doc)
    for doc_id, group in groups.items():
        if len(group) < 2:
            continue
        if (
            len(group) == 2
            and (pair := _adjacent_draft_pair(group[0], group[1])) is not None
        ):
            baseline, draft = pair
            if draft.based_on_revision != baseline.revision:
                findings.append(
                    Finding(
                        draft.path,
                        draft.field_lines.get("based_on_revision"),
                        f"stale revision draft {doc_id!r}: based_on_revision "
                        f"({draft.based_on_revision}) does not match accepted revision "
                        f"({baseline.revision})",
                    )
                )
            continue
        first = group[0]
        findings.extend(
            Finding(
                doc.path,
                doc.field_lines.get("id"),
                f"duplicate document ID {doc.doc_id!r} (first defined in {first.path})",
            )
            for doc in group[1:]
        )
    return findings


def _check_supersession_symmetry(
    docs: Sequence[CrossArtifactDoc],
    supersedes: Sequence[tuple[int, ...]],
    superseded_by: Sequence[tuple[int, ...]],
) -> list[Finding]:
    findings: list[Finding] = []
    for b_idx, doc_b in enumerate(docs):
        if doc_b.status == "proposed":
            continue
        b_lbl = _label(doc_b)
        for a_idx in supersedes[b_idx]:
            doc_a, a_lbl = docs[a_idx], _label(docs[a_idx])
            if doc_a.status != "superseded":
                findings.append(
                    Finding(
                        doc_a.path,
                        doc_a.field_lines.get("id"),
                        f"{a_lbl} is listed in {b_lbl}'s 'supersedes' but has status {doc_a.status!r} instead of 'superseded'",
                    )
                )
            if b_idx not in superseded_by[a_idx]:
                findings.append(
                    Finding(
                        doc_a.path,
                        doc_a.field_lines.get("superseded_by"),
                        f"{a_lbl} is listed in {b_lbl}'s 'supersedes' but does not list {b_lbl} in 'superseded_by'",
                    )
                )
    for a_idx, doc_a in enumerate(docs):
        a_lbl = _label(doc_a)
        for b_idx in superseded_by[a_idx]:
            if a_idx not in supersedes[b_idx]:
                doc_b, b_lbl = docs[b_idx], _label(docs[b_idx])
                findings.append(
                    Finding(
                        doc_b.path,
                        doc_b.field_lines.get("supersedes"),
                        f"{a_lbl} lists {b_lbl} in 'superseded_by' but {b_lbl} does not list {a_lbl} in 'supersedes'",
                    )
                )
    return findings


def _canon_cycle(
    docs: Sequence[CrossArtifactDoc],
    core: Sequence[int],
    labels: Sequence[str],
) -> tuple[int, ...]:
    pos = min(
        range(len(core)),
        key=lambda p: (labels[core[p]], docs[core[p]].path, core[p]),
    )
    return (*core[pos:], *core[:pos], core[pos])


def _prefer_non_draft(
    docs: Sequence[CrossArtifactDoc], indices: Sequence[int]
) -> tuple[int, ...]:
    non_draft = tuple(
        i
        for i in indices
        if not (docs[i].resolved_path or Path(docs[i].path)).name.endswith(".draft.md")
    )
    return non_draft if non_draft else tuple(indices)


@dataclass(frozen=True)
class _CycleCtx:
    stack: list[int]
    seen: set[tuple[str, ...]]
    findings: list[Finding]
    field_keys: tuple[str, ...]
    message_prefix: str
    labels: tuple[str, ...]


def _dfs_cycles(
    node: int,
    docs: Sequence[CrossArtifactDoc],
    graph: dict[int, list[int]],
    state: dict[int, int],
    ctx: _CycleCtx,
) -> None:
    state[node] = 1
    ctx.stack.append(node)
    for nxt in graph[node]:
        st = state.get(nxt, 0)
        if st == 1:
            canon = _canon_cycle(docs, ctx.stack[ctx.stack.index(nxt) :], ctx.labels)
            key = tuple(ctx.labels[i] for i in canon)
            if key not in ctx.seen:
                ctx.seen.add(key)
                sd = docs[canon[0]]
                ln = next(
                    (sd.field_lines[k] for k in ctx.field_keys if k in sd.field_lines),
                    None,
                )
                ctx.findings.append(
                    Finding(
                        sd.path,
                        ln,
                        f"{ctx.message_prefix}: {' -> '.join(key)}",
                    )
                )
        elif st == 0:
            _dfs_cycles(nxt, docs, graph, state, ctx)
    ctx.stack.pop()
    state[node] = 2


def _run_cycle_pass(
    docs: Sequence[CrossArtifactDoc],
    graph: dict[int, list[int]],
    ctx: _CycleCtx,
) -> list[Finding]:
    order = sorted(graph, key=lambda i: (ctx.labels[i], docs[i].path, i))
    rank = {idx: pos for pos, idx in enumerate(order)}
    sorted_graph = {u: sorted(nbrs, key=rank.__getitem__) for u, nbrs in graph.items()}
    state: dict[int, int] = {}
    ctx.stack.clear()
    start_len = len(ctx.findings)
    for node in order:
        if state.get(node, 0) == 0:
            _dfs_cycles(node, docs, sorted_graph, state, ctx)
    return ctx.findings[start_len:]


def _check_supersession_cycles(
    docs: Sequence[CrossArtifactDoc],
    supersedes: Sequence[tuple[int, ...]],
    superseded_by: Sequence[tuple[int, ...]],
) -> list[Finding]:
    graph: dict[int, list[int]] = {
        i: list(dict.fromkeys(t)) for i, t in enumerate(supersedes)
    }
    for a_idx, replacers in enumerate(superseded_by):
        for b_idx in replacers:
            if a_idx not in graph[b_idx]:
                graph[b_idx].append(a_idx)
    labels = tuple(_label(d) for d in docs)
    ctx = _CycleCtx(
        [],
        set(),
        [],
        ("supersedes", "superseded_by"),
        "supersession cycle detected",
        labels,
    )
    return _run_cycle_pass(docs, graph, ctx)


def _check_stale_superseded_refs(
    docs: Sequence[CrossArtifactDoc],
    root: Path | None,
    by_key: dict[str, list[int]],
    by_resolved: dict[Path, list[int]],
) -> list[Finding]:
    sup_ids = {
        d.doc_id for d in docs if d.doc_id is not None and d.status == "superseded"
    }
    if not sup_ids:
        return []
    findings: list[Finding] = []
    for doc in docs:
        if doc.status not in {"proposed", "accepted"}:
            continue
        excl = set(doc.supersedes)
        for ref in doc.supersedes:
            excl.update(
                did
                for i in _resolve_ref(ref, root, by_key, by_resolved)
                if (did := docs[i].doc_id) is not None
            )
        for ln, text in doc.body_lines:
            findings.extend(
                Finding(
                    doc.path, ln, f"stale reference to superseded artifact {ref_id!r}"
                )
                for ref_id in dict.fromkeys(
                    m.group(0) for m in _at.DOC_ID_REF_RE.finditer(text)
                )
                if ref_id in sup_ids and ref_id not in excl
            )
    return findings


def _draft_group_key(doc: CrossArtifactDoc) -> tuple[str, ...] | None:
    if doc.doc_id is not None:
        return ("id", doc.doc_id)
    if doc.doc_type in _at.NO_ID_TYPES:
        p = doc.resolved_path or Path(_norm_posix(doc.path))
        if p.name.endswith(".draft.md"):
            stem = p.name.removesuffix(".draft.md")
        elif p.suffix == ".md":
            stem = p.stem
        else:
            return None
        return ("path", str(doc.doc_type), str(p.parent), stem)
    return None


def _draft_to_base_map(docs: Sequence[CrossArtifactDoc]) -> dict[int, int]:
    groups: dict[tuple[str, ...], list[int]] = {}
    for idx, doc in enumerate(docs):
        if (key := _draft_group_key(doc)) is not None:
            groups.setdefault(key, []).append(idx)
    mapping: dict[int, int] = {}
    for idxs in groups.values():
        if len(idxs) != 2:
            continue
        pair = _adjacent_draft_pair(docs[idxs[0]], docs[idxs[1]])
        if pair is None:
            continue
        _, draft = pair
        if docs[idxs[0]] is draft:
            mapping[idxs[0]] = idxs[1]
        else:
            mapping[idxs[1]] = idxs[0]
    return mapping


def _check_requirement_coverage(
    docs: Sequence[CrossArtifactDoc],
    adjacent_peers: dict[int, int] | None = None,
) -> list[Finding]:
    local_refs: list[set[str]] = []
    for doc in docs:
        refs: set[str] = set()
        for ln, line in doc.body_lines:
            is_req = doc.doc_type == "requirements"
            dm = (
                (_at.REQ_HEADING_RE.match(line) or _at.REQ_BULLET_RE.match(line))
                if is_req
                else None
            )
            d_span = dm.span(1) if dm else None
            for rm in _at.REQ_ID_RE.finditer(line):
                rid = rm.group(1)
                if d_span != rm.span(1) and not (
                    is_req and doc.defined_reqs.get(rid) == ln
                ):
                    refs.add(rid)
        local_refs.append(refs)
    all_referenced = {r for refs in local_refs for r in refs}
    findings: list[Finding] = []
    for idx, doc in enumerate(docs):
        if doc.doc_type != "requirements" or not doc.defined_reqs:
            continue
        peer = adjacent_peers.get(idx) if adjacent_peers is not None else None
        referenced = (
            all_referenced
            if peer is None
            else {r for i, refs in enumerate(local_refs) if i != peer for r in refs}
        )
        has_acc = any(
            _at.REQ_HEADING_RE.match(line) is None
            and (hm := _at.HEADING_RE.match(line)) is not None
            and _at.ACCEPTANCE_HEADING_RE.search(hm.group(1))
            for _, line in doc.body_lines
        )
        if has_acc or local_refs[idx]:
            findings.extend(
                Finding(
                    doc.path,
                    ln,
                    f"requirement {rid!r} has no acceptance or verification reference",
                )
                for rid, ln in doc.defined_reqs.items()
                if rid not in referenced
            )
    return findings


def _run_git_cat_file(ref: str, resolved_root: Path) -> list[str] | str:
    cmd = ["git", "-C", str(resolved_root), "cat-file", "--batch-check=%(objecttype)"]
    try:
        proc = subprocess.run(
            cmd,
            input=f"refs/heads/{ref}\nrefs/remotes/{ref}\n{ref}^{{commit}}\n",
            capture_output=True,
            text=True,
            check=False,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return f"cannot verify 'based_on_ref' {ref!r}: git timed out after {_GIT_TIMEOUT_SECONDS}s"
    except OSError as error:
        return f"cannot verify 'based_on_ref' {ref!r}: {error}"
    lines = proc.stdout.splitlines() if proc.returncode == 0 else []
    if len(lines) < 3:
        detail = f" ({proc.stderr.strip()})" if proc.stderr.strip() else ""
        return f"cannot verify 'based_on_ref' {ref!r} in {resolved_root}{detail}"
    return lines


def _validate_git_commit_ref(ref: str, resolved_root: Path) -> str | None:
    if not ref or "\0" in ref or ref.startswith("-") or any(ch.isspace() for ch in ref):
        return f"invalid 'based_on_ref' {ref!r}: must be a non-empty Git commit ref without leading '-' or whitespace"
    if ref == "HEAD" or ref.startswith(("refs/heads/", "refs/remotes/")):
        return f"field 'based_on_ref' ({ref!r}) must be an immutable commit reference, not a moving ref"
    lines = _run_git_cat_file(ref, resolved_root)
    if isinstance(lines, str):
        return lines
    if not lines[0].endswith(" missing") or not lines[1].endswith(" missing"):
        return f"field 'based_on_ref' ({ref!r}) must be an immutable commit reference, not a moving branch"
    if lines[2].strip() != "commit":
        return f"field 'based_on_ref' {ref!r} does not resolve to a Git commit in {resolved_root}"
    return None


def _walk_no_symlink(raw_path: str, resolved_root: Path) -> Path | str:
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
            return f"contract_paths entry {raw_path!r} cannot be accessed: {error.strerror or error}"
        if stat.S_ISLNK(st.st_mode):
            return f"contract_paths entry {raw_path!r} must not traverse or point to a symlink"
    return cur


def _validate_contract_path(raw_path: str, resolved_root: Path) -> str | None:
    if not raw_path or not raw_path.strip() or "\0" in raw_path:
        return (
            "contract_paths entry must be a non-empty relative path without NUL bytes"
        )
    if (
        Path(raw_path).is_absolute()
        or raw_path.startswith(("/", "\\"))
        or PureWindowsPath(raw_path).is_absolute()
    ):
        return f"contract_paths entry {raw_path!r} must be a relative path inside repository root"
    walked = _walk_no_symlink(raw_path, resolved_root)
    if isinstance(walked, str):
        return walked
    if walked == resolved_root or not walked.resolve().is_relative_to(resolved_root):
        return f"contract_paths entry {raw_path!r} escapes or equals repository root"
    if not stat.S_ISREG(os.lstat(walked).st_mode):
        return f"contract_paths entry {raw_path!r} does not resolve to a regular file"
    return None


def _check_repo_grounding(
    docs: Sequence[CrossArtifactDoc],
    root: Path,
    validate_ref: Callable[[str, Path], str | None],
    validate_path: Callable[[str, Path], str | None],
) -> list[Finding]:
    findings: list[Finding] = []
    ref_cache: dict[str, str | None] = {}
    path_cache: dict[str, str | None] = {}
    for doc in docs:
        if (ref := doc.based_on_ref) is not None:
            if ref not in ref_cache:
                ref_cache[ref] = validate_ref(ref, root)
            if (err := ref_cache[ref]) is not None:
                findings.append(
                    Finding(doc.path, doc.field_lines.get("based_on_ref"), err)
                )
        if doc.doc_type == "api-contract":
            for raw in doc.contract_paths:
                if raw not in path_cache:
                    path_cache[raw] = validate_path(raw, root)
                if (err := path_cache[raw]) is not None:
                    findings.append(
                        Finding(doc.path, doc.field_lines.get("contract_paths"), err)
                    )
    return findings


def _check_design_amendment_target_status(
    doc: CrossArtifactDoc,
    target: CrossArtifactDoc,
    line: int | None,
) -> Finding | None:
    t_lbl = _label(target)
    if target.doc_type != "design":
        return Finding(
            doc.path,
            line,
            f"design_id {doc.design_id!r} resolves to {t_lbl} with type "
            f"{target.doc_type!r} instead of 'design'",
        )
    target_rev = (
        target.revision if target.revision is not None else target.based_on_revision
    )
    finding: Finding | None = None
    if doc.status == "proposed":
        if target.status == "superseded":
            finding = Finding(
                doc.path, line, f"proposed amendment targets superseded design {t_lbl}"
            )
        elif target.status == "proposed" and target.based_on_revision is None:
            finding = Finding(
                doc.path,
                line,
                f"proposed amendment targets unaccepted initial design {t_lbl}; "
                "edit the proposed design in place instead",
            )
        elif (
            target_rev is not None
            and doc.based_on_revision is not None
            and doc.based_on_revision != target_rev
        ):
            finding = Finding(
                doc.path,
                doc.field_lines.get("based_on_revision", line),
                f"proposed amendment based_on_revision ({doc.based_on_revision}) "
                f"does not match {t_lbl}'s current revision ({target_rev})",
            )
    elif doc.status == "incorporated":
        if target.status == "proposed" and target.based_on_revision is None:
            finding = Finding(
                doc.path,
                line,
                f"incorporated amendment targets unaccepted initial design {t_lbl}",
            )
        elif (
            target_rev is not None
            and doc.incorporated_revision is not None
            and target_rev < doc.incorporated_revision
        ):
            finding = Finding(
                doc.path,
                doc.field_lines.get("incorporated_revision", line),
                f"incorporated amendment claims incorporated_revision "
                f"({doc.incorporated_revision}) exceeding {t_lbl}'s revision "
                f"({target_rev})",
            )
    return finding


def _check_design_amendment_targets(
    docs: Sequence[CrossArtifactDoc],
    root: Path | None,
    by_key: dict[str, list[int]],
    by_resolved: dict[Path, list[int]],
) -> list[Finding]:
    findings: list[Finding] = []
    for doc in docs:
        if doc.doc_type != "design-amendment" or doc.design_id is None:
            continue
        line = doc.field_lines.get("design_id")
        target_indices = _resolve_ref(doc.design_id, root, by_key, by_resolved)
        selected = _prefer_non_draft(docs, target_indices)
        for target_idx in selected:
            finding = _check_design_amendment_target_status(doc, docs[target_idx], line)
            if finding is not None:
                findings.append(finding)
    return findings


def _evaluate_premise_target(
    doc_idx: int,
    target_idx: int,
    ref: str,
    docs: Sequence[CrossArtifactDoc],
    adjacent_peers: dict[int, int],
) -> tuple[Finding | None, bool]:
    doc, target = docs[doc_idx], docs[target_idx]
    line = doc.field_lines.get("premises")
    if target_idx == doc_idx or adjacent_peers.get(doc_idx) == target_idx:
        return (
            Finding(
                doc.path,
                line,
                f"self-premise detected: {_label(doc)} lists itself ({ref!r}) in 'premises'",
            ),
            False,
        )
    if target.doc_type == "design-amendment":
        return (
            Finding(
                doc.path,
                line,
                f"non-governing premise {_label(target)!r}: design-amendment cannot be listed in 'premises'",
            ),
            False,
        )
    if doc.status == "accepted" and target.status == "proposed":
        return (
            Finding(
                doc.path,
                line,
                f"unconfirmed premise {_label(target)!r}: accepted {_label(doc)} cannot depend on proposed {_label(target)}",
            ),
            True,
        )
    if target.status == "superseded":
        return (
            Finding(
                doc.path,
                line,
                f"stale premise {_label(target)!r}: {doc.status} {_label(doc)} lists superseded {_label(target)} in 'premises'",
            ),
            False,
        )
    return None, target.status in {"proposed", "accepted"}


def _check_premise_cycles(
    docs: Sequence[CrossArtifactDoc],
    edges: dict[int, list[int]],
    draft_to_base: dict[int, int],
) -> list[Finding]:
    active = {
        i
        for i, d in enumerate(docs)
        if d.doc_type != "design-amendment" and d.status in {"proposed", "accepted"}
    }
    base_nodes = {i for i in active if i not in draft_to_base}
    base_graph = {
        u: [v for v in edges.get(u, ()) if v in base_nodes and v != u]
        for u in base_nodes
    }
    labels = tuple(_label(docs[draft_to_base.get(i, i)]) for i in range(len(docs)))
    ctx = _CycleCtx([], set(), [], ("premises",), "premise cycle detected", labels)
    findings = _run_cycle_pass(docs, base_graph, ctx)
    if draft_to_base:
        base_to_draft = {b: d for d, b in draft_to_base.items()}
        overlay_nodes = {i for i in active if i not in base_to_draft}
        overlay_graph = {
            u: list(
                dict.fromkeys(
                    v_eff
                    for v in edges.get(u, ())
                    if (v_eff := base_to_draft.get(v, v)) in overlay_nodes
                    and v_eff != u
                )
            )
            for u in overlay_nodes
        }
        findings.extend(_run_cycle_pass(docs, overlay_graph, ctx))
    return findings


def _check_premises(
    docs: Sequence[CrossArtifactDoc],
    root: Path | None,
    by_key: dict[str, list[int]],
    by_resolved: dict[Path, list[int]],
    draft_to_base: dict[int, int],
) -> list[Finding]:
    adjacent_peers = {
        idx: peer
        for draft_idx, base_idx in draft_to_base.items()
        for idx, peer in ((draft_idx, base_idx), (base_idx, draft_idx))
    }
    findings: list[Finding] = []
    edges: dict[int, list[int]] = {}
    for doc_idx, doc in enumerate(docs):
        if (
            doc.doc_type == "design-amendment"
            or doc.status not in {"proposed", "accepted"}
            or not doc.premises
        ):
            continue
        seen_targets: set[int] = set()
        doc_edges: list[int] = []
        for ref in doc.premises:
            selected = _prefer_non_draft(
                docs, _resolve_ref(ref, root, by_key, by_resolved)
            )
            for target_idx in selected:
                if target_idx in seen_targets:
                    continue
                seen_targets.add(target_idx)
                finding, add_edge = _evaluate_premise_target(
                    doc_idx, target_idx, ref, docs, adjacent_peers
                )
                if finding is not None:
                    findings.append(finding)
                if add_edge:
                    doc_edges.append(target_idx)
        edges[doc_idx] = doc_edges
    findings.extend(_check_premise_cycles(docs, edges, draft_to_base))
    return findings


def _resolve_edges(
    refs_list: Sequence[tuple[str, ...]],
    root: Path | None,
    by_key: dict[str, list[int]],
    by_resolved: dict[Path, list[int]],
) -> list[tuple[int, ...]]:
    return [
        tuple(
            dict.fromkeys(
                i for r in refs for i in _resolve_ref(r, root, by_key, by_resolved)
            )
        )
        for refs in refs_list
    ]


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
    root = _validate_repo_root(repo_root) if repo_root is not None else None
    by_key, by_resolved = _resolve_map(docs, root)
    supersedes = _resolve_edges([d.supersedes for d in docs], root, by_key, by_resolved)
    superseded_by = _resolve_edges(
        [d.superseded_by for d in docs], root, by_key, by_resolved
    )
    draft_to_base = _draft_to_base_map(docs)
    adjacent_peers = {
        idx: peer
        for draft_idx, base_idx in draft_to_base.items()
        for idx, peer in ((draft_idx, base_idx), (base_idx, draft_idx))
    }
    findings = [
        *_check_duplicate_doc_ids(docs),
        *_check_supersession_symmetry(docs, supersedes, superseded_by),
        *_check_supersession_cycles(docs, supersedes, superseded_by),
        *_check_design_amendment_targets(docs, root, by_key, by_resolved),
        *_check_premises(docs, root, by_key, by_resolved, draft_to_base),
        *_check_stale_superseded_refs(docs, root, by_key, by_resolved),
        *_check_requirement_coverage(docs, adjacent_peers),
    ]
    if root is not None:
        findings.extend(
            _check_repo_grounding(
                docs, root, validate_git_commit_ref, validate_contract_path
            )
        )
    return findings
