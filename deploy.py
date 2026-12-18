#!/usr/bin/env python3
"""Deploy Preflight skills as user symlinks or isolated physical snapshots."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tomllib
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

SOURCE_ROOT = Path(__file__).resolve().parent
FORMAT = 1
RECEIPT = ".preflight-owner.json"
SKILLS = ("define-change", "design-solution")
SEMVER_RE = re.compile(
    r"^(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    r"(?:-(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)

if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from skill_install import (  # noqa: E402
    check_private_directory as check_private_directory,
    ensure_private_directory as ensure_private_directory,
    install_links as install_links,
    is_user_private_group as is_user_private_group,
    real_directory_path as real_directory_path,
)


class DeploymentError(Exception):
    """Raised when deployment preflight or swap checks fail."""


@dataclass(frozen=True)
class SkillSpec:
    name: str
    source: Path


@dataclass(frozen=True)
class Target:
    root: Path
    staging: Path


def fail(message: str) -> NoReturn:
    raise DeploymentError(message)


def read_source_version(root: Path | None = None) -> str:
    pyproject = (root or SOURCE_ROOT) / "pyproject.toml"
    _check_ancestors(pyproject, label="project metadata")
    if not pyproject.is_file():
        fail(f"project metadata is missing: {pyproject}")
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        fail(f"project metadata is malformed: {exc}")
    project: object = data.get("project")
    version: object = project.get("version") if isinstance(project, dict) else None
    if not isinstance(version, str) or not SEMVER_RE.fullmatch(version):
        fail(f"project version must be valid SemVer: {version!r}")
    return version


def _check_ancestors(path: Path, *, label: str) -> None:
    try:
        real_directory_path(path if path.is_dir() else path.parent)
    except ValueError as exc:
        fail(f"{label}: {exc}")
    if path.is_symlink():
        fail(f"{label} must not be a symlink: {path}")


def _check_private(
    path: Path, *, label: str, allow_private_group: bool = False
) -> None:
    try:
        check_private_directory(
            path, label=label, allow_private_group=allow_private_group
        )
    except ValueError as exc:
        fail(str(exc))


def _ensure_private(path: Path, *, label: str) -> None:
    _check_ancestors(path, label=label)
    _check_private(path, label=label)
    path.mkdir(mode=0o700, exist_ok=True)
    _check_private(path, label=label)


def _check_tree(path: Path, *, label: str) -> None:
    if path.is_symlink():
        fail(f"{label} must not be a symlink: {path}")
    if not path.is_dir():
        fail(f"{label} must be a directory: {path}")
    for parent, dirs, files in os.walk(path, followlinks=False):
        for name in [*dirs, *files]:
            if (entry := Path(parent) / name).is_symlink():
                fail(f"{label} contains a symlink: {entry}")


def _contained(child: Path, parent: Path) -> bool:
    return child.is_relative_to(parent)


def _read_receipt(package: Path, skill: str) -> tuple[str, ...]:
    _check_tree(package, label=f"package {skill}")
    receipt = package / RECEIPT
    if receipt.is_symlink() or not receipt.is_file():
        fail(f"target for {skill} is unowned or has a malformed receipt")
    try:
        data: object = json.loads(receipt.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        fail(f"target for {skill} has a malformed receipt: {exc}")
    if (
        not isinstance(data, dict)
        or data.get("format") != FORMAT
        or data.get("skill") != skill
    ):
        fail(f"target for {skill} is unowned or has a malformed receipt")
    pkg_id, managed = data.get("package_id"), data.get("managed_files")
    if (
        not isinstance(pkg_id, str)
        or not pkg_id
        or not isinstance(managed, list)
        or (
            "version" in data
            and (
                not isinstance(data["version"], str)
                or not SEMVER_RE.fullmatch(data["version"])
            )
        )
    ):
        fail(f"target for {skill} has a malformed receipt")
    names: list[str] = []
    for item in managed:
        if (
            not isinstance(item, str)
            or not item
            or item.startswith(("/", "\\"))
            or Path(item).is_absolute()
            or ".." in Path(item).parts
            or Path(item).as_posix() != item
        ):
            fail(f"target for {skill} has a malformed receipt")
        if not (package / item).is_file() or (package / item).is_symlink():
            fail(f"target for {skill} has a malformed receipt")
        names.append(item)
    if len(names) != len(set(names)) or RECEIPT in names:
        fail(f"target for {skill} has a malformed receipt")
    return tuple(names)


def _source_paths(spec: SkillSpec) -> set[str]:
    paths = {
        e.relative_to(spec.source).as_posix()
        for e in spec.source.rglob("*")
        if e.is_file() and "__pycache__" not in e.parts and e.suffix != ".pyc"
    }
    paths.update(
        (
            Path("references") / "_shared" / e.relative_to(SOURCE_ROOT / "shared")
        ).as_posix()
        for e in (SOURCE_ROOT / "shared").rglob("*")
        if e.is_file() and "__pycache__" not in e.parts and e.suffix != ".pyc"
    )
    paths.add("references/_shared/model-roles.default.yaml")
    return paths


def _check_source_spec(spec: SkillSpec) -> None:
    read_source_version()
    _check_ancestors(spec.source, label=f"source {spec.name}")
    _check_tree(spec.source, label=f"source {spec.name}")
    _check_tree(SOURCE_ROOT / "shared", label="source shared guidance")
    cfg = SOURCE_ROOT / "config" / "model-roles.default.yaml"
    _check_ancestors(cfg, label="default model configuration")
    if not cfg.is_file():
        fail(f"default model configuration is missing: {cfg}")
    try:
        fm = (spec.source / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
    except (OSError, UnicodeDecodeError, IndexError):
        fail(f"source {spec.name} has malformed SKILL.md frontmatter")
    if f"name: {spec.name}" not in fm:
        fail(f"source {spec.name} has the wrong frontmatter name")


def _preflight_spec(operation: str, target: Target, spec: SkillSpec) -> None:
    if operation in {"install", "reinstall"}:
        _check_source_spec(spec)
    pkg = target.root / spec.name
    if not (pkg.exists() or pkg.is_symlink()):
        if operation in {"reinstall", "uninstall"}:
            fail(f"target for {spec.name} is absent or unowned")
        return
    if pkg.is_symlink():
        fail(f"target package is a symlink: {pkg}")
    if operation == "install":
        fail(f"target already exists for {spec.name}")
    managed = set(_read_receipt(pkg, spec.name))
    if operation != "reinstall":
        return
    incoming = _source_paths(spec)
    for entry in pkg.rglob("*"):
        rel = entry.relative_to(pkg).as_posix()
        if (
            rel in managed
            or rel == RECEIPT
            or (entry.is_dir() and any(n.startswith(rel + "/") for n in managed))
        ):
            continue
        if any(
            rel == p or rel.startswith(p + "/") or p.startswith(rel + "/")
            for p in incoming
        ):
            fail(f"reinstall of {spec.name} would overwrite unowned path: {rel}")


def _stage_package(spec: SkillSpec, target: Target, pkg_id: str) -> Path:
    _ensure_private(target.staging, label="staging directory")
    staged = target.staging / f".preflight-stage-{pkg_id}"
    if staged.exists():
        shutil.rmtree(staged)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(spec.source, staged, symlinks=False, ignore=ignore)
    shared_dst = staged / "references" / "_shared"
    shared_dst.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        SOURCE_ROOT / "shared",
        shared_dst,
        symlinks=False,
        ignore=ignore,
        dirs_exist_ok=True,
    )
    shutil.copy2(
        SOURCE_ROOT / "config" / "model-roles.default.yaml",
        shared_dst / "model-roles.default.yaml",
    )
    for md in staged.rglob("*.md"):
        text = (
            md.read_text(encoding="utf-8")
            .replace("](../../shared/", "](references/_shared/")
            .replace("](../../../shared/", "](_shared/")
            .replace(
                "](../config/model-roles.default.yaml)", "](model-roles.default.yaml)"
            )
        )
        md.write_text(text, encoding="utf-8")
    managed = sorted(
        e.relative_to(staged).as_posix()
        for e in staged.rglob("*")
        if e.is_file() and e.name != RECEIPT
    )
    (staged / RECEIPT).write_text(
        json.dumps(
            {
                "format": FORMAT,
                "skill": spec.name,
                "version": read_source_version(),
                "package_id": pkg_id,
                "managed_files": managed,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return staged


def _preserve_unknown(old: Path, staged: Path, managed: tuple[str, ...]) -> None:
    m_set = set(managed)
    for entry in old.rglob("*"):
        rel = entry.relative_to(old).as_posix()
        if rel in m_set or rel == RECEIPT or (dest := staged / rel).exists():
            continue
        if entry.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
        elif entry.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(entry, dest)


def _apply_skill_op(op: str, target: Target, spec: SkillSpec) -> None:
    pkg = target.root / spec.name
    if op == "uninstall":
        _read_receipt(pkg, spec.name)
        shutil.rmtree(pkg)
        print(f"uninstalled {spec.name} <- {pkg}")
        return
    pkg_id = uuid.uuid4().hex
    staged = _stage_package(spec, target, pkg_id)
    try:
        if op == "install":
            os.replace(staged, pkg)
            print(f"installed {spec.name} -> {pkg}")
            return
        _preserve_unknown(pkg, staged, _read_receipt(pkg, spec.name))
        displaced = target.staging / f".preflight-displaced-{pkg_id}"
        os.replace(pkg, displaced)
        try:
            os.replace(staged, pkg)
        except OSError as exc:
            if not pkg.exists() and displaced.exists():
                os.replace(displaced, pkg)
            fail(f"replacement failed for {spec.name}: {exc}")
        shutil.rmtree(displaced, ignore_errors=True)
        print(f"reinstalled {spec.name} -> {pkg}")
    finally:
        shutil.rmtree(staged, ignore_errors=True)


def _run_isolated(op: str, target: Target, specs: tuple[SkillSpec, ...]) -> int:
    _check_private(target.root.parent, label="target parent", allow_private_group=True)
    _check_ancestors(target.root, label="target root")
    if target.root.exists() or target.root.is_symlink():
        if target.root.is_symlink() or not target.root.is_dir():
            fail(f"target root must be a real directory: {target.root}")
        res_tgt, res_src = target.root.resolve(), SOURCE_ROOT.resolve()
        if _contained(res_tgt, res_src) or _contained(res_src, res_tgt):
            fail(f"target root {target.root} overlaps repository source")
    _check_private(target.staging, label="staging directory")
    for spec in specs:
        _preflight_spec(op, target, spec)
    if not specs:
        return 0
    target.root.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    _check_private(target.root.parent, label="target parent", allow_private_group=True)
    lock = target.root.parent / ".preflight.lock"
    try:
        lock_fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        fail(
            f"installer lock exists at {lock}; inspect the owning process before retrying"
        )
    try:
        os.close(lock_fd)
        for spec in specs:
            _preflight_spec(op, target, spec)
        target.root.mkdir(mode=0o755, exist_ok=True)
        for spec in specs:
            _apply_skill_op(op, target, spec)
        return 0
    finally:
        lock.unlink(missing_ok=True)


def _normalize_target_root(args: argparse.Namespace) -> Path:
    if args.user:
        raw = Path.home() / ".agents/skills"
    elif args.repo:
        repo = args.repo.expanduser().absolute()
        _check_ancestors(repo, label="repository root")
        repo = repo.resolve()
        if not (repo / ".git").exists():
            fail(f"--repo must name a git worktree root: {repo}")
        raw = repo / ".agents/skills"
    else:
        assert isinstance(args.target, Path)
        raw = args.target
    root = raw.expanduser().absolute()
    _check_ancestors(root, label="target root")
    root = root.resolve()
    if root.parent == root:
        fail(f"target root must have a parent directory: {root}")
    return root


def _resolve_target_and_specs(
    args: argparse.Namespace,
) -> tuple[Path, tuple[SkillSpec, ...]]:
    names = SKILLS if args.all else tuple(args.skills)
    if len(names) != len(set(names)):
        fail("duplicate skill selection")
    if bad := [s for s in names if s not in SKILLS]:
        fail(f"unknown skill(s): {', '.join(bad)}")
    root = _normalize_target_root(args)
    specs = tuple(SkillSpec(s, SOURCE_ROOT / "skills" / s) for s in names)
    if args.operation == "uninstall" and args.all:
        specs = tuple(
            s for s in specs if (root / s.name).exists() or (root / s.name).is_symlink()
        )
    return root, specs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("install", "reinstall", "uninstall"))
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument("--user", action="store_true")
    dest.add_argument("--repo", type=Path)
    dest.add_argument("--target", type=Path)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("skills", nargs="*")
    args = parser.parse_intermixed_args(argv)
    if args.all and args.skills:
        parser.error("--all cannot be combined with named skills")
    if not args.all and not args.skills:
        parser.error("choose --all or at least one skill")
    try:
        root, specs = _resolve_target_and_specs(args)
        home_skills = (Path.home() / ".agents/skills").expanduser().absolute().resolve()
        codex_skills = (
            (Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "skills")
            .expanduser()
            .absolute()
            .resolve()
        )
        if args.user or root in (home_skills, codex_skills):
            for line in install_links(
                args.operation, root, {s.name: s.source for s in specs}
            ):
                print(line)
            return 0
        return _run_isolated(
            args.operation, Target(root, root.parent / ".preflight-staging"), specs
        )
    except (DeploymentError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
