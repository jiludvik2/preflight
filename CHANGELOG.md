# Changelog

All notable changes to Preflight (`define-change` and `design-solution`) are documented in this file.

Preflight follows [Semantic Versioning](https://semver.org/) (`0.x.y` while pre-1.0). `v0.7.0` is the first tagged release; earlier milestones summarize the pre-tag public history on `main`.

## [Unreleased]

## [0.10.0] - 2026-12-23

### Added
- Unknown-domain acquisition and two-gate approval guidance in `skills/define-change/references/domain-acquisition.md` (provider-neutral primary-source research, contextualised Gate 1 chat framing, blind Step 1 separation, and durable Gate 2 quarantine via YAML front-matter `open_questions`).
- Optional `premises` front-matter key across non-amendment types (with `--cross-check` checks against self-premises, `design-amendment` targets, premise cycles including `.draft.md` overlays, `proposed` premises on `accepted` documents, and `superseded` premises on active documents) and optional `recommended_by` provenance on `adr`.
- Black-box change-invariance floor, single-owner amendment admission, anti-echo execution handoffs (`shared/execution-handoff.md`), symmetric Probe 6 single-concern cohesion with five split triggers, two-beat blind Step 1 plus transient 1:1 ownership partition matrix gate for catalogues of three or more designs, and conditional post-bundle whole-catalogue cross-seam review pass.
- Closed-grammar `hit_policy=first` row reachability checks on finite `bool` or `enum` inputs (plus `enum(..., ANY)` wildcard precedence fix), repeatable `--extra-key KEY` allowlisting in `check_artifact.py`, multi-file `PATH` batching and `C4Context` `BiRel*` checks in `check_mermaid.py`, and opt-in `--control-flow` for flowchart `trap_cycle` and `unreachable_cycle` checks.
- Sanitized regression exercises and `P1-5` through `P1-9` entries in `tests/test_enforcement_matrix.py`.

### Changed
- Relocated `## Technology authority` from `skills/design-solution/references/architecture.md` to `skills/design-solution/references/decisions.md`, keeping `ARCH-NNN` strictly structural without per-library technology tables or mirrored ADR lifecycle statuses, and directing any persistent technology-to-ADR index to the ADR index (`docs/decisions/README.md` or `adr/README.md`).
- Refined modelling fidelity across both skills and `shared/diagramming.md`: seam-coverage competency queries, pre-check expected-case locking and `open_questions` quarantine for ambiguous rules, Stage 2 topology hygiene (cylinder store shapes, single declared arrow-direction convention outside Mermaid fences, nested process subgraphs, no central message-bus hub boxes), Dagre declaration ordering, store-paradigm fit and authoritative-state write invariants, discretionary case-work milestones, explicit `Cannot` and data-visibility scope, exact identifier parity across registries/schemas/data dictionaries, and problem-framed ADR skeleton headings.
- Aligned `shared/writing.md` with the 40-word prose sentence ceiling across drafts and post-review fix edits, updated `SKILL.md` versions and `pyproject.toml`/`uv.lock` to `0.10.0`, and aligned `tests/test_package.py` private-leak tokens.

### Removed
- Brittle prose, heading, suffix, and lexical heuristics from `check_artifact.py` and `check_mermaid.py`, along with CLI flags `--glossary`, `--strict-historical`, and `--allow-traceability-ids`, inline pragma comments (`preflight:approved-terms`, `preflight:coupled-rules`, `preflight:allow-entity-name`, `preflight:traceability-diagram`), the `< 2 inputs or < 3 rows` typed decision-table floor, and retired tests `tests/test_durable_scope.py` and `tests/test_placeholder_labels.py`.
- Default-on flowchart control-flow cycle checks (`trap_cycle` and `unreachable_cycle`) in `check_mermaid.py` (now opt-in via `--control-flow`).

## [0.9.0] - 2026-12-20

### Added
- Upfront path-routing tables across two playbooks (author or revise, and read-only assessment) plus three lightweight fast paths in `define-change` and `design-solution`, with lazy-loaded references and a single-owner `shared/principles.md`.
- Tiered independent review: full three-step exchange (with overlapped Step 1 source-only framing) by default, and one-shot Step 2 challenge for localised substantive revisions, using self-contained `shared/independent-review.md#three-step-exchange` and concise artifact-specific `## Review` deltas (reserving grouped coverage tables for standalone Playbook 2 deep audits).
- Adjacent non-ADR `.draft.md` cross-check pair support (preventing accepted baselines from masking dropped `REQ-*` acceptance references), bold-period glossary lead-in parsing, `tests/test_check_artifact_cross.py`, and negative disjunct-binary-rule exercises in `tests/modelling-consistency-cases.md` and `tests/independent-review-cases.md`.
- Fragment-aware Markdown anchor validation in `tests/test_package.py` and expanded private-leak guardrails scanning `tests/` as well as package source and skills.

### Changed
- Aligned functional topology across both skills: separated view selection priority from stage build order, closed co-discovery fold-back loops, broadened the five-trigger upstream return-check contract, tightened `--cross-check --repo-root`/`--glossary` wiring, post-Step-2 re-checks, and lifecycle `--strict-historical` checks, and scoped `shared/writing.md` structural rewrite checks to new durable documents and major rewrites.
- Refined all active Preflight Markdown documentation and references in UK English for clarity, short active sentences, and consistent terminology.
- Tightened decision-table triggers across both `models.md` files, `skills/design-solution/SKILL.md`, and `shared/independent-review.md` Probe 4 and Probe 6 so cross-cutting multi-condition rules trigger tables while independent or disjunct binary rules, single-key dispatch, linear guard ladders, and two or three simple rules stay concise prose rules or discriminated unions without an omission note.
- Hardened `check_artifact.py` (`design-amendment` cross-check targets and revisions, opt-in 3-row typed decision-table checks with orphaned-header detection, H2 and H3 glossary and placeholder scoping) and `check_mermaid.py` (`PK`/`FK`-gated `erd_many_to_many`), and synchronized `pyproject.toml`, `uv.lock`, `skills/*/SKILL.md` (`0.9.0`), `README.md`, and `tests/test_enforcement_matrix.py`.

### Removed
- Custom YAML model-routing layer (`config/model-roles.default.yaml`, `shared/model-selection.md`, `shared/configure-models.md`, `shared/resolve_model.py`, `shared/configure_models.py`, `tests/test_configure_models.py`, `tests/test_models.py`); hosts now dispatch fresh reviewers on the default/session model or an explicit user-requested model.
- Brittle `check_prose_shorthand` regex check from `check_artifact.py` (retaining `check_mermaid.py`'s structural `opaque_id_in_workflow` and Reviewer Probe 3).

## [0.8.0] - 2026-12-19

### Added
- Deterministic artifact-body and Mermaid model lints (`shared/_artifact_body.py`, `shared/_mermaid_models.py`): ADR decision-statement purity and multi-decision/alternatives checks (`--strict-historical`), unlinked prose shorthand detection, typed Markdown decision-table contract checks inside `check_artifact.py` (`--allow-untyped-markdown`), ERD and `classDiagram` structural lints (`entity_wrapper_name`, `erd_type_conflict`, `erd_duplicate_entity`, `erd_many_to_many`), and workflow opaque-ID checks (`--allow-traceability-ids`).
- Unapproved placeholder-label and casual abstract-jargon guards (`unapproved_placeholder_label`) across prose and Mermaid workflows, with governed-term allowlists via `--glossary <file>` and `<!-- preflight:approved-terms ...; source=... -->` (plus cross-document sharing in `--cross-check`).
- Durable-contract admission, two-part steady-state vs. one-off migration split, downstream caller-rewiring vs. contradicted-contract partitioning, and deterministic `check_artifact.py` lints for one-off execution/migration headings and transient delivery IDs (`PLAN-*`, `PR #N`, `Sprint N`, dotted `Unit`/`Slice` IDs; `tests/test_durable_scope.py`).
- Variation-axis counter-instance framing in Step 1 independent review, layer-partitioned Step 2 review bundles (at most one layer and three governing files per turn), hardened six-probe review criteria (including artifact necessity in Probe 6), and the maintainer enforcement matrix (`tests/test_enforcement_matrix.py`, `tests/test_placeholder_labels.py`, `tests/test_durable_scope.py`).

### Changed
- Shifted bundled `shared/writing.md` guidance from a final polish pass to pre-drafting load plus a pre-freeze structural rewrite check covering prose, diagram nodes, table headers, and lead-ins; strengthened durable-prose rules against execution-plan labels, echoed front matter, and boilerplate.
- Deduplicated model verification references into `shared/diagramming.md`, split dense Elinvar reporting bullets, and consolidated `skills/define-change/references/existing-systems.md` into `skills/define-change/references/requirements.md#existing-systems-and-experimental-work`.
- Expanded `tests/test_package.py` leak guardrails to also block `render-mermaid`, `technical-writing`, and `unslop`.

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
