# Changelog

All notable changes to Preflight (`define-change` and `design-solution`) are documented in this file.

Preflight follows [Semantic Versioning](https://semver.org/) (`0.x.y` while pre-1.0). `v0.7.0` is the first tagged release; earlier milestones summarize the pre-tag public history on `main`.

## [Unreleased]

## [0.7.0] - 2026-12-18

First tagged public release, reflecting the seven milestones published on `main` since initial release.

### Added
- Explicit Semantic Versioning metadata across `pyproject.toml`, `skills/*/SKILL.md` (`metadata.version`), `deploy.py` snapshot receipts (`.preflight-owner.json`), and `CHANGELOG.md`, enforced by packaging tests.
- ADR atomicity, optional non-decision hedge, and upstream exclusion-weakening checks in `skills/design-solution/references/decisions.md`, `shared/independent-review.md`, and `tests/independent-review-cases.md` (#17).

### Removed
- Optional `z3` CLI checks, `--emit-smt2`, and the Python decision-table validator (`shared/check_decision_table.py`, `_dt_*.py`, and its tests); Markdown decision tables now rely on manual overlap/gap/boundary review and explicit boundary examples while keeping `check_artifact.py`, `check_mermaid.py`, Mermaid `stateDiagram-v2` models, and optional `elinvar` relational checks (#17).

## [0.6.0] - 2026-12-10 (pre-tag milestone)

- Simplified CLI tooling and checkers: single-step `shared/configure_models.py` (`--catalog`, `--dry-run`, atomic `.bak.<pid>` writes), atomic staged replacements in `deploy.py` without backup archives, PyYAML frontmatter parsing in `check_artifact.py`, streamlined `check_mermaid.py` checks (`--acyclic`), Python 3.11+ floor, and strict `mypy` (`disallow_any_explicit = true`) (#16).

## [0.5.0] - 2026-12-09 (pre-tag milestone)

- Added deterministic checkers (`check_artifact.py --cross-check`, `check_mermaid.py`) and optional `elinvar` relational/SQL checks when on `PATH` (#9, #10).
- Added overlapped Step 1 independent-review framing, lazy-loaded reference tables, discriminated-union contract defaults, and the sixth review probe (abstraction and simplicity justification) (#11, #12).
- Split checker modules, moved PyYAML to runtime dependencies, adopted `pytest`, enabled strict `mypy` on tests, added subprocess timeouts, and reduced helper complexity (#13, #14, #15).

## [0.4.0] - 2026-12-08 (pre-tag milestone)

- Standardized the 8-section ADR structure, 5-probe independent challenge, unified v2 model-role presets, multi-runtime model routing, and `shared/check_artifact.py` (#7, #8).

## [0.3.0] - 2026-12-02 (pre-tag milestone)

- Slimmed skill entrypoints, introduced shared Mermaid diagramming guidance, hardened deployment/config security checks, and established the three-gate ADR bar (#5, #6).

## [0.2.0] - 2026-11-26 (pre-tag milestone)

- Added proactive model selection, cross-view consistency validation, obligation review coverage, and focused authoring rounds (#1, #2, #3, #4).

## [0.1.0] - 2026-11-20 (pre-tag milestone)

- Initial public release of standalone `define-change` and `design-solution` skills, shared principles, model routing, and installation scripts (`f8eecf4`).
