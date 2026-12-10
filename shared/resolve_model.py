#!/usr/bin/env python3
"""Resolve pinned Preflight role assignments from project, user, or default YAML."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, TypedDict

_SHARED_DIR = Path(__file__).resolve().parent
if str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from _preflight_io import (  # noqa: E402
    MAX_BYTES as MAX_BYTES,
    IoError,
    load_unique_yaml,
    read_regular_text,
    yaml_mod,
)

yaml = yaml_mod

COMPLEXITIES = ("routine", "complex", "high-risk")
Complexity = Literal["routine", "complex", "high-risk"]


class Assignment(TypedDict):
    model: str
    alias: str
    reasoning_effort: str
    workflow: str
    role: str
    complexity: str | None
    config_path: str
    source: str


class ConfigError(Exception):
    """Raised when model configuration files or CLI arguments are invalid."""


@dataclass(frozen=True)
class ConfigPaths:
    user_config: Path | None = None
    defaults: Path | None = None


@dataclass(frozen=True)
class LeafOverride:
    model: str | None = None
    reasoning_effort: str | None = None


@dataclass(frozen=True)
class RoleSpec:
    model: str | None = None
    reasoning_effort: str | None = None
    complexity: dict[str, LeafOverride] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelConfig:
    models: dict[str, str]
    default_model: str
    default_effort: str
    workflows: dict[str, dict[str, RoleSpec]]


def _as_dict(value: object, context: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ConfigError(f"{context} must be a mapping")
    out: dict[str, object] = {}
    for k, v in value.items():
        if not isinstance(k, str):
            raise ConfigError(f"{context} keys must be strings")
        out[k] = v
    return out


def _check_keys(
    mapping_obj: dict[str, object], allowed: set[str], context: str
) -> None:
    if unknown := set(mapping_obj) - allowed:
        raise ConfigError(
            f"{context} has unsupported keys: {', '.join(sorted(unknown))}"
        )


def _nonempty(value: object, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{context} must be a non-empty string")
    return value.strip()


def read_raw_yaml(path: Path) -> dict[str, object]:
    """Read and parse a regular UTF-8 YAML mapping with duplicate-key rejection."""
    if yaml is None:
        raise ConfigError("PyYAML is required to read model configuration")
    try:
        text = read_regular_text(path, max_bytes=MAX_BYTES, label="model configuration")
        return load_unique_yaml(text, path=path, context="model configuration")
    except IoError as error:
        raise ConfigError(str(error)) from error


read_yaml = read_raw_yaml


def _parse_leaf(raw: object, context: str, *, allow_complexity: bool) -> RoleSpec:
    data = _as_dict(raw, context)
    allowed = {"model", "reasoning_effort"} | (
        {"complexity"} if allow_complexity else set()
    )
    _check_keys(data, allowed, context)
    model = _nonempty(data["model"], f"{context}.model") if "model" in data else None
    effort = (
        _nonempty(data["reasoning_effort"], f"{context}.reasoning_effort")
        if "reasoning_effort" in data
        else None
    )
    comp_map: dict[str, LeafOverride] = {}
    if allow_complexity and "complexity" in data:
        comp_raw = _as_dict(data["complexity"], f"{context}.complexity")
        _check_keys(comp_raw, set(COMPLEXITIES), f"{context}.complexity")
        for lvl, val in comp_raw.items():
            sub = _parse_leaf(
                val, f"{context}.complexity.{lvl}", allow_complexity=False
            )
            comp_map[lvl] = LeafOverride(
                model=sub.model, reasoning_effort=sub.reasoning_effort
            )
    return RoleSpec(model=model, reasoning_effort=effort, complexity=comp_map)


def _parse_workflows(
    raw: dict[str, object], context: str, base: ModelConfig | None
) -> dict[str, dict[str, RoleSpec]]:
    wfs_raw = _as_dict(raw.get("workflows", {}), f"{context}.workflows")
    if base is None and not wfs_raw:
        raise ConfigError(f"{context}.workflows must contain at least one workflow")
    if base is not None:
        _check_keys(wfs_raw, set(base.workflows), f"{context}.workflows")
    out: dict[str, dict[str, RoleSpec]] = {}
    for wf, wf_val in wfs_raw.items():
        wf_map = _as_dict(wf_val, f"{context}.workflows.{wf}")
        _check_keys(wf_map, {"roles"}, f"{context}.workflows.{wf}")
        if base is None and "roles" not in wf_map:
            raise ConfigError(f"{context}.workflows.{wf}.roles is required")
        roles_raw = _as_dict(wf_map.get("roles", {}), f"{context}.workflows.{wf}.roles")
        if base is not None:
            _check_keys(
                roles_raw, set(base.workflows[wf]), f"{context}.workflows.{wf}.roles"
            )
        out[wf] = {
            r: _parse_leaf(
                rv, f"{context}.workflows.{wf}.roles.{r}", allow_complexity=True
            )
            for r, rv in roles_raw.items()
        }
    return out


def parse_config(
    raw: dict[str, object], context: str, base: ModelConfig | None = None
) -> ModelConfig:
    """Validate a raw v2 config dict against shipped defaults when provided."""
    _check_keys(raw, {"version", "models", "defaults", "workflows"}, context)
    if type(raw.get("version")) is not int or raw["version"] != 2:
        raise ConfigError(f"{context}.version must be 2")
    if base is None:
        for req in ("models", "defaults", "workflows"):
            if req not in raw:
                raise ConfigError(f"{context}.{req} is required")
    models = {
        _nonempty(alias, f"{context}.models alias"): _nonempty(
            mid, f"{context}.models.{alias}"
        )
        for alias, mid in _as_dict(raw.get("models", {}), f"{context}.models").items()
    }
    if base is None and not models:
        raise ConfigError(f"{context}.models must contain at least one alias")
    defs = _as_dict(raw.get("defaults", {}), f"{context}.defaults")
    _check_keys(defs, {"model", "reasoning_effort"}, f"{context}.defaults")
    if base is None and set(defs) != {"model", "reasoning_effort"}:
        raise ConfigError(f"{context}.defaults must contain model and reasoning_effort")
    def_m = (
        _nonempty(defs["model"], f"{context}.defaults.model") if "model" in defs else ""
    )
    def_e = (
        _nonempty(defs["reasoning_effort"], f"{context}.defaults.reasoning_effort")
        if "reasoning_effort" in defs
        else ""
    )
    return ModelConfig(models, def_m, def_e, _parse_workflows(raw, context, base))


def merge_configs(base: ModelConfig, ovr: ModelConfig | None) -> ModelConfig:
    """Merge shipped defaults and an optional validated override, checking aliases."""
    models = {**base.models, **(ovr.models if ovr else {})}
    def_m = (ovr.default_model or base.default_model) if ovr else base.default_model
    def_e = (ovr.default_effort or base.default_effort) if ovr else base.default_effort
    for alias, target in models.items():
        if target in models:
            raise ConfigError(
                f"model alias {alias!r} must name a concrete model ID, not alias {target!r}"
            )
    if def_m not in models:
        raise ConfigError(f"unknown model alias {def_m!r} in defaults")
    merged_wfs: dict[str, dict[str, RoleSpec]] = {}
    for wf, roles in base.workflows.items():
        ovr_roles = ovr.workflows.get(wf, {}) if ovr else {}
        merged_roles: dict[str, RoleSpec] = {}
        for role, br in roles.items():
            ov = ovr_roles.get(role, RoleSpec())
            merged_comp = {
                lvl: LeafOverride(
                    model=ov.complexity.get(lvl, LeafOverride()).model
                    or br.complexity.get(lvl, LeafOverride()).model,
                    reasoning_effort=ov.complexity.get(
                        lvl, LeafOverride()
                    ).reasoning_effort
                    or br.complexity.get(lvl, LeafOverride()).reasoning_effort,
                )
                for lvl in set(br.complexity) | set(ov.complexity)
            }
            spec = RoleSpec(
                ov.model or br.model,
                ov.reasoning_effort or br.reasoning_effort,
                merged_comp,
            )
            for leaf_alias in (
                spec.model,
                *(c.model for c in spec.complexity.values()),
            ):
                if leaf_alias is not None and leaf_alias not in models:
                    raise ConfigError(
                        f"unknown model alias {leaf_alias!r} in {wf}.{role}"
                    )
            merged_roles[role] = spec
        merged_wfs[wf] = merged_roles
    return ModelConfig(models, def_m, def_e, merged_wfs)


def assignment_values(
    config: ModelConfig, workflow: str, role: str, complexity: str | None
) -> tuple[str, str, str]:
    """Resolve (model_id, alias, reasoning_effort) for one validated config."""
    if workflow not in config.workflows:
        raise ConfigError(f"unknown workflow {workflow!r}")
    roles = config.workflows[workflow]
    if role not in roles:
        raise ConfigError(f"unknown role {role!r} in workflow {workflow!r}")
    chosen = roles[role]
    lvl = (
        chosen.complexity.get(complexity, LeafOverride())
        if complexity
        else LeafOverride()
    )
    alias = lvl.model or chosen.model or config.default_model
    effort = lvl.reasoning_effort or chosen.reasoning_effort or config.default_effort
    return config.models[alias], alias, effort


def default_path() -> Path:
    beside = Path(__file__).resolve().with_name("model-roles.default.yaml")
    return (
        beside
        if beside.is_file()
        else Path(__file__).resolve().parents[1] / "config" / "model-roles.default.yaml"
    )


def _select_override(repo: Path, user_config: Path | None) -> Path | None:
    repo_dir = repo / ".preflight"
    if repo_dir.is_symlink():
        raise ConfigError(
            f"cannot read model configuration {repo_dir}: symlinks are not supported"
        )
    repo_path = repo_dir / "model-roles.yaml"
    user_path = (
        user_config
        if user_config is not None
        else Path.home() / ".config" / "preflight" / "model-roles.yaml"
    )
    if repo_path.exists() or repo_path.is_symlink():
        if repo_path.is_symlink():
            raise ConfigError(
                f"cannot read model configuration {repo_path}: symlinks are not supported"
            )
        if not repo_path.resolve().is_relative_to(repo.resolve()):
            raise ConfigError(
                f"cannot read model configuration {repo_path}: path escapes repository"
            )
        return repo_path
    if user_path.exists() or user_path.is_symlink() or user_config is not None:
        if user_config is None and user_path.parent.is_symlink():
            raise ConfigError(
                f"cannot read model configuration {user_path.parent}: symlinks are not supported"
            )
        return user_path
    return None


def resolve(
    workflow: str,
    role: str,
    complexity: str | None,
    repo: Path,
    paths: ConfigPaths | None = None,
) -> Assignment:
    if complexity is not None and complexity not in COMPLEXITIES:
        raise ConfigError(f"unknown complexity {complexity!r}")
    if not repo.is_dir():
        raise ConfigError(f"repository directory does not exist: {repo}")
    cfg_paths = paths or ConfigPaths()
    shipped_path = (
        cfg_paths.defaults if cfg_paths.defaults is not None else default_path()
    )
    base = parse_config(read_raw_yaml(shipped_path), str(shipped_path))
    selected = _select_override(repo, cfg_paths.user_config)
    ovr = (
        parse_config(read_raw_yaml(selected), str(selected), base)
        if selected is not None
        else None
    )
    model, alias, effort = assignment_values(
        merge_configs(base, ovr), workflow, role, complexity
    )
    return {
        "model": model,
        "alias": alias,
        "reasoning_effort": effort,
        "workflow": workflow,
        "role": role,
        "complexity": complexity,
        "config_path": str(selected or shipped_path),
        "source": "default" if selected is None else "override",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--role", required=True)
    parser.add_argument("--complexity", choices=COMPLEXITIES)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--user-config", type=Path)
    parser.add_argument("--defaults", type=Path)
    args = parser.parse_args(argv)
    try:
        res = resolve(
            args.workflow,
            args.role,
            args.complexity,
            args.repo,
            ConfigPaths(user_config=args.user_config, defaults=args.defaults),
        )
    except ConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(res, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
