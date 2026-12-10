#!/usr/bin/env python3
"""Validate and configure Preflight model-role overrides against a runtime catalog."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

_SHARED_DIR = Path(__file__).resolve().parent
if str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from _preflight_io import (  # noqa: E402
    IoError,
    atomic_write_bytes,
    read_regular_bytes as _io_read_regular_bytes,
)
from resolve_model import (  # noqa: E402
    COMPLEXITIES,
    MAX_BYTES,
    ConfigError as ConfigError,
    ModelConfig,
    _as_dict,
    _nonempty,
    assignment_values,
    default_path,
    merge_configs,
    parse_config,
    read_raw_yaml,
    read_yaml as read_yaml,
    yaml,
)

RUNTIMES = ("codex", "claude-code", "antigravity")
_SYS_ALIASES = {Path("/tmp"): Path("/private/tmp"), Path("/var"): Path("/private/var")}
_RFC3339_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:[0-5]\d)"
)


@dataclass(frozen=True)
class ConfigureRequest:
    catalog_path: Path
    repo: Path
    scope: str
    models: dict[str, str]
    efforts: dict[str, str]
    user_config: Path | None = None
    defaults: Path | None = None
    target: Path | None = None
    dry_run: bool = False


def _abs(path: Path) -> Path:
    return Path(os.path.abspath(path.expanduser()))


def check_regular_path(path: Path) -> None:
    """Refuse links except verified macOS /tmp and /var ancestor aliases."""
    for part in reversed((path, *path.parents)):
        if part.is_symlink() and not (
            part != path and _SYS_ALIASES.get(part) == part.resolve()
        ):
            raise ConfigError(f"symlinks are not supported: {part}")
        if part.exists() and part != path and not part.is_dir():
            raise ConfigError(f"parent is not a directory: {part}")
    if path.exists() and not path.is_file():
        raise ConfigError(f"not a regular file: {path}")


def read_regular_bytes(path: Path) -> bytes | None:
    check_regular_path(path)
    if not path.exists():
        return None
    try:
        return _io_read_regular_bytes(path, max_bytes=MAX_BYTES)
    except IoError as error:
        raise ConfigError(str(error)) from error


def _parse_observed_at(raw_obs: object) -> str:
    obs = _nonempty(raw_obs, "catalog.observed_at")
    if _RFC3339_RE.fullmatch(obs) is None:
        raise ConfigError(
            "catalog.observed_at must be a timezone-aware RFC3339 timestamp"
        )
    try:
        ts = datetime.fromisoformat(obs[:-1] + "+00:00" if obs[-1] in "Zz" else obs)
    except ValueError as error:
        raise ConfigError(
            "catalog.observed_at must be a timezone-aware RFC3339 timestamp"
        ) from error
    if ts.utcoffset() is None:
        raise ConfigError(
            "catalog.observed_at must be a timezone-aware RFC3339 timestamp"
        )
    return obs


def _read_catalog(path: Path) -> tuple[str, str, dict[str, set[str] | None]]:
    raw_bytes = read_regular_bytes(path)
    if raw_bytes is None:
        raise ConfigError(f"file does not exist: {path}")
    try:
        cat = _as_dict(json.loads(raw_bytes), "JSON document")
    except (ValueError, UnicodeError) as error:
        raise ConfigError(f"invalid JSON document: {path}") from error
    if type(cat.get("version")) is not int or cat["version"] != 1:
        raise ConfigError("catalog.version must be 1")
    runtime = cat.get("runtime")
    if not isinstance(runtime, str) or runtime not in RUNTIMES:
        raise ConfigError(f"catalog.runtime must be one of: {', '.join(RUNTIMES)}")
    obs = _parse_observed_at(cat.get("observed_at"))
    prov = _nonempty(cat.get("provenance"), "catalog.provenance")
    if prov not in ("codex-app-server", "user-confirmed"):
        raise ConfigError(
            "catalog.provenance must be codex-app-server or user-confirmed"
        )
    if runtime in ("claude-code", "antigravity") and prov != "user-confirmed":
        label = "Claude" if runtime == "claude-code" else "Antigravity"
        raise ConfigError(
            f"{label} catalogs must be user-confirmed in the target runtime"
        )
    models_raw = cat.get("models")
    if not isinstance(models_raw, list) or not models_raw:
        raise ConfigError("catalog.models must be a nonempty list")
    available: dict[str, set[str] | None] = {}
    for entry in models_raw:
        sel, supported = _catalog_entry(entry, runtime)
        if sel in available:
            raise ConfigError(f"duplicate catalog selector: {sel!r}")
        available[sel] = supported
    return runtime, obs, available


def _catalog_entry(entry: object, runtime: str) -> tuple[str, set[str] | None]:
    rec = _as_dict(entry, "catalog model")
    sel = _nonempty(rec.get("selector"), "model.selector")
    unsup = rec.get("reasoning_effort_unsupported", False)
    if "reasoning_effort_unsupported" in rec and type(unsup) is not bool:
        raise ConfigError(
            f"model {sel!r} reasoning_effort_unsupported must be a boolean"
        )
    if unsup:
        if runtime != "antigravity":
            raise ConfigError(
                f"model {sel!r}: only tier-only runtimes such as antigravity may set reasoning_effort_unsupported"
            )
        if (
            "supported_reasoning_efforts" in rec
            and rec["supported_reasoning_efforts"] != []
        ):
            raise ConfigError(
                f"model {sel!r} cannot combine reasoning_effort_unsupported with supported_reasoning_efforts"
            )
        return sel, None
    effs = rec.get("supported_reasoning_efforts")
    if not isinstance(effs, list):
        raise ConfigError(f"model {sel!r} needs explicit supported_reasoning_efforts")
    return sel, {_nonempty(e, "reasoning effort") for e in effs}


def parse_edits(values: list[str], context: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for val in values:
        k, sep, entry = val.partition("=")
        if not sep or not k or not entry or k in result:
            raise ConfigError(f"{context} expects distinct name=value edits")
        result[k] = entry
    return result


def _clone_dict(obj: object) -> object:
    if isinstance(obj, dict):
        return {k: _clone_dict(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clone_dict(x) for x in obj]
    return obj


def _apply_edits(
    base_cfg: ModelConfig,
    original: dict[str, object],
    models: dict[str, str],
    efforts: dict[str, str],
) -> dict[str, object]:
    raw_copy = _clone_dict(original)
    proposed = _as_dict(raw_copy, "proposed configuration")
    base_merged = merge_configs(base_cfg, parse_config(proposed, "override", base_cfg))
    for alias, selector in sorted(models.items()):
        if alias not in base_merged.models:
            raise ConfigError(f"unknown model alias: {alias!r}")
        models_tbl = _as_dict(proposed.get("models", {}), "override.models")
        models_tbl[alias] = _nonempty(selector, "model selector")
        proposed["models"] = models_tbl
    for path, effort in sorted(efforts.items()):
        parts = path.split(".")
        if parts[-1] != "reasoning_effort" or len(parts) < 2:
            raise ConfigError("effort edits must name an exact reasoning_effort leaf")
        cur: dict[str, object] = proposed
        for part in parts[:-1]:
            nxt = cur.get(part)
            child: dict[str, object] = (
                {} if nxt is None else _as_dict(nxt, "effort edit path")
            )
            cur[part] = child
            cur = child
        cur[parts[-1]] = _nonempty(effort, "reasoning effort")
    parse_config(proposed, "override", base_cfg)
    return proposed


def _check_assignments(
    cfg: ModelConfig, available: dict[str, set[str] | None]
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for wf, roles in cfg.workflows.items():
        for role in roles:
            for comp in (None, *COMPLEXITIES):
                model, alias, effort = assignment_values(cfg, wf, role, comp)
                ctx = f"{wf}/{role}/{comp or 'unspecified'}"
                if model not in available:
                    raise ConfigError(
                        f"{ctx}: selector {model!r} is absent from the catalog"
                    )
                if (sup := available[model]) is not None and effort not in sup:
                    raise ConfigError(
                        f"{ctx}: selector {model!r} does not support effort {effort!r}"
                    )
                rows.append(
                    {
                        "workflow": wf,
                        "role": role,
                        "complexity": comp,
                        "model": model,
                        "alias": alias,
                        "reasoning_effort": effort,
                    }
                )
    return rows


@contextmanager
def _writer_lock(target: Path) -> Iterator[None]:
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_regular_path(target)
    lock = target.with_name(f"{target.name}.lock")
    check_regular_path(lock)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as error:
        raise ConfigError(f"writer lock exists: {lock}") from error
    try:
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


def _write_if_changed(tgt_p: Path, text: str) -> tuple[str, str | None]:
    with _writer_lock(tgt_p):
        cur = read_regular_bytes(tgt_p)
        prop_b = text.encode("utf-8")
        if cur is not None and prop_b == cur:
            return "unchanged", None
        mode = stat.S_IMODE(tgt_p.stat().st_mode) if cur is not None else 0o600
        backup: str | None = None
        if cur is not None:
            bak_p = tgt_p.with_name(f"{tgt_p.name}.bak.{os.getpid()}")
            atomic_write_bytes(bak_p, cur, mode=0o600)
            backup = str(bak_p)
        atomic_write_bytes(tgt_p, prop_b, mode=mode)
        return "written", backup


def _resolve_paths_for(
    req: ConfigureRequest,
) -> tuple[Path, Path, Path, Path, Path, Path]:
    if not req.repo.is_dir():
        raise ConfigError(f"repository directory does not exist: {req.repo}")
    if req.scope not in ("project", "user"):
        raise ConfigError("scope must be project or user")
    if yaml is None:
        raise ConfigError("PyYAML is required to configure model roles")
    repo, cat_p = _abs(req.repo), _abs(req.catalog_path)
    def_p = _abs(req.defaults or default_path())
    user_p = _abs(req.user_config or Path.home() / ".config/preflight/model-roles.yaml")
    proj_p = repo / ".preflight/model-roles.yaml"
    tgt_p = _abs(req.target or (proj_p if req.scope == "project" else user_p))
    if tgt_p in (def_p, cat_p):
        raise ConfigError(
            "configuration target must be separate from defaults and catalog"
        )
    return repo, cat_p, def_p, user_p, proj_p, tgt_p


def run_configure(req: ConfigureRequest) -> dict[str, object]:
    """Validate catalog & edits, compute assignments, and optionally write atomically."""
    repo, cat_p, def_p, user_p, proj_p, tgt_p = _resolve_paths_for(req)
    runtime, obs, available = _read_catalog(cat_p)
    base_cfg = parse_config(read_raw_yaml(def_p), str(def_p))
    inherited = req.scope == "project" and read_regular_bytes(tgt_p) is None
    user_bytes = read_regular_bytes(user_p) if inherited else None
    orig_bytes = read_regular_bytes(tgt_p)
    src_path = user_p if inherited and user_bytes is not None else tgt_p
    orig_yaml: dict[str, object] = (
        read_raw_yaml(src_path)
        if read_regular_bytes(src_path) is not None
        else {"version": 2}
    )
    proposed = _apply_edits(base_cfg, orig_yaml, req.models, req.efforts)
    eff = merge_configs(base_cfg, parse_config(proposed, "override", base_cfg))
    assignments = _check_assignments(eff, available)
    assert yaml is not None
    text = (
        orig_bytes.decode("utf-8")
        if proposed == orig_yaml and orig_bytes is not None
        else yaml.safe_dump(proposed, sort_keys=False)
    )
    warnings = [
        f"Catalog availability was observed at {obs}; write does not refresh availability or switch runtimes."
    ]
    if orig_bytes is not None and text.encode() != orig_bytes:
        warnings.append(
            "Writing normalizes YAML formatting and comments; original bytes will be backed up."
        )
    if inherited and user_bytes is not None:
        warnings.append(
            "The new project file includes the current user override, preserving its customization."
        )
    if req.scope == "user" and read_regular_bytes(proj_p) is not None:
        warnings.append(
            "This repository has a project override which shadows the user configuration."
        )
    if runtime == "antigravity" and any(v is None for v in available.values()):
        warnings.append(
            "Runtime antigravity does not accept reasoning_effort; dispatch omits reasoning_effort and applies only the model selector."
        )
    status, backup = (
        ("dry-run", None) if req.dry_run else _write_if_changed(tgt_p, text)
    )
    return {
        "version": 1,
        "status": status,
        "runtime": runtime,
        "repo": str(repo),
        "scope": req.scope,
        "defaults_path": str(def_p),
        "target": str(tgt_p),
        "backup": backup,
        "proposed_yaml": text,
        "assignments": assignments,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--catalog", required=True, type=Path, help="validated runtime catalog JSON"
    )
    parser.add_argument(
        "--repo", required=True, type=Path, help="target project repository root"
    )
    parser.add_argument(
        "--scope",
        required=True,
        choices=("project", "user"),
        help="override target scope",
    )
    parser.add_argument(
        "--model", action="append", default=[], help="alias=selector override"
    )
    parser.add_argument(
        "--effort", action="append", default=[], help="dotted reasoning_effort override"
    )
    parser.add_argument(
        "--user-config", type=Path, help="override ~/.config/preflight/model-roles.yaml"
    )
    parser.add_argument(
        "--defaults", type=Path, help="override shipped model-roles.default.yaml"
    )
    parser.add_argument("--target", type=Path, help="override output YAML path")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate and print preview without writing",
    )
    parser.add_argument(
        "--json", dest="as_json", action="store_true", help="emit JSON result"
    )
    args = parser.parse_args(argv)
    try:
        res = run_configure(
            ConfigureRequest(
                catalog_path=args.catalog,
                repo=args.repo,
                scope=args.scope,
                models=parse_edits(args.model, "--model"),
                efforts=parse_edits(args.effort, "--effort"),
                user_config=args.user_config,
                defaults=args.defaults,
                target=args.target,
                dry_run=args.dry_run,
            )
        )
    except (ConfigError, OSError, UnicodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if args.as_json or args.dry_run:
        print(json.dumps(res, indent=2, sort_keys=True))
    else:
        print(f"{res['status']} {res['target']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
