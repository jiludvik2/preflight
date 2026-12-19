# Shared diagramming, statecharts, and model verification

Shared modeling mechanics for `define-change` and `design-solution`. Load when authoring, revising, or assessing diagrams or state-transition models.

## Statecharts and Mermaid state models

When a covered lifecycle makes event effects depend on state during Draft or substantive Revise:

- Select a state-transition view without waiting for a diagram request and supply editable Mermaid `stateDiagram-v2` source (or a complete transition table when no diagram is required).
- Preserve supported events, guards, observable effects, terminal behavior, and revealing lifecycle scenarios; use composite states, concurrent regions, or choice states only when supported behavior requires them.
- Derive accepted invariants only from governing obligations. Label provisional alternatives clearly and never encode an undecided business choice as an accepted guard.
- Keep separate lifecycles separate. Distinguish mutable lifecycle state from immutable outcomes, findings, dispositions, and completion codes. Use a short before/after trace table when cross-subject event ordering matters.
- Omission is not prohibition unless an explicitly closed transition contract makes it one. Mermaid is the state-machine notation for this standalone package; it does not invoke formal model checkers, and syntax or rendering checks never prove source fidelity or exhaustive verification.

<a id="relational-model-checks"></a>
## Relational model checks (Elinvar)

During Draft, substantive Revise, and bounded read-only Validate of named relational properties, check optional models only when non-trivial structure, rules, or contracts make the check materially useful (keep Validate read-only without creating temp files or editing governing artifacts, such as via stdin checks or read-only file inputs). Check availability on `PATH` (`command -v elinvar`) first; never auto-install missing tools or substitute Mermaid syntax alone for an unrun solver check.

- **Relational, temporal, and SQL models (`elinvar`).** Check cardinality, set membership, acyclic graphs, equivalence or transitivity, relational uniqueness, cross-entity invariants, non-vacuity (`vacuous`), non-interleaving Alloy 6 temporal invariants (`--induction`), and SQL DDL or migration compatibility (`elinvar import`, `elinvar diff`) when `elinvar` is on `PATH`. Keep multi-thread concurrency protocols, sequential invariant proofs, and bounded code verification in separate external formal-verification tools outside Preflight, and keep lifecycle statecharts whose event effects depend on state on the Mermaid state-model workflow above.
- **Execution and reporting rules:**
  - **Check execution.** Run `elinvar check <file> [Name] --json --explain` (or `-` for stdin). Inspect both exit status (`0` holds/proved/expect met; `1` counterexample or unmet expect; `2` unknown/vacuous; `3` error) and JSON fields (`verdict`, `errors`, `warnings`, `core`). `--json` returns one object for one command or `[Name]`, and an array for multiple checks.
  - **Schema diffs.** `elinvar diff` exits `0` (`equivalent`), `1` (`tightened`, `loosened`, or `diverged`), `2` (`unknown`, `vacuous`, or `not_compared`), or `3` (error). It requires matching signatures and fields on both sides. On `model.diff_mismatch` for added or dropped tables/columns, verify the post-migration SQL via `elinvar import`, `elinvar run <schema.sql>`, `elinvar discover <schema.sql>`, or `elinvar check <schema.sql> --with <promises.als>`, because imported SQL alone contains no assertions (`als.no_command`, exit `3`).
  - **Rendering.** Run `elinvar render <file> --mermaid` to render model structure. Piping `elinvar check <file> <Name> --json | elinvar render - --mermaid` renders only single-check counterexample traces (`holds`, `proved`, `vacuous`, and `unknown` exit `3` with `eval.result`).
  - **Limits and honest reporting.** Treat `vacuous` and `unknown` as unproved checks requiring rule fixes or explicit reporting, never as `holds`. Record `als.int_wrap`, `model.vacuous_premise`, or `model.trivial_holds` warnings, `--no-overflow`, declared atom scopes (even with `--induction`), and any `sql.skipped` or `not_compared` SQL diff rules. Report scope, bounds, assumptions, omitted behavior, and unrun checks honestly when `elinvar` is absent or disallowed.

<a id="deterministic-mermaid-checks"></a>
### Deterministic Mermaid checks

Run this local helper during Draft, substantive Revise, and read-only Validate (passing `-` for standard input avoids creating temp files):

- **Flowcharts, statecharts, ERDs, and class diagrams ([check_mermaid.py](check_mermaid.py)).** Uses Python 3.11+ standard library only to parse `flowchart`/`graph`, `stateDiagram-v2`, `erDiagram`, and `classDiagram` blocks from `.md`, `.mmd`, or `-` (skipping sequence, C4, and timeline blocks). Flowcharts check `isolated_node`, `diamond_underbranched`, `diamond_unlabeled_edge`, `unreachable_cycle`, `trap_cycle`, `opaque_id_in_workflow`, `unapproved_placeholder_label`, and optional `--acyclic` (`dependency_cycle`). Statecharts check per-region `unreachable_state`, `no_path_to_terminal`, `ambiguous_transition`, `opaque_id_in_workflow`, and `unapproved_placeholder_label`. ERDs and class diagrams check `entity_wrapper_name`, unlabeled edges, per-block `erd_type_conflict` and `erd_duplicate_entity`, and `erd_many_to_many` on typed or `--normalized-erd` blocks. Pass `--allow-traceability-ids` (`%% preflight:traceability-diagram`) for traceability graphs and `--glossary <file>` (`%% preflight:approved-terms ...; source=...`) for governed labels.

<a id="structural-modeling-patterns"></a>
### Structural modeling patterns

When non-trivial cross-context translation, schema rollout, or state refinement drives design risk, apply these optional structural patterns with `elinvar` when on `PATH` (or separate external model-checking tools outside Preflight when concurrent interleaving is central):

1. **Context-map translation sufficiency and non-interference (`elinvar`).** Model source state, restricted translation, and consumer decisions; check `translate[s1] = translate[s2] implies downstreamDecision[s1] = downstreamDecision[s2]` and restricted-field projection invariants.
2. **Mixed-version SQL rollout and crash-idempotent backfill (`elinvar` temporal).** Model interleaved old and new application steps against expanded schemas, crash-resumable backfill idempotence, and prior-release rollback readability.
3. **Domain-to-technical state refinement (`elinvar`).** Verify an abstraction mapping `abs: TechState -> BizState` preserves legal business transitions (or stutters inside the same `BizState`) when multiple technical states refine one business state or one process hosts two contexts.

## Independent model-coverage inspection

Before judging supplied models, both author and reviewer inspect governing sources for material concepts, responsibilities, permanent domain/runtime lifecycles, conditions, boundaries, and paths to determine which views are needed—excluding one-off migration, backfill-cutover, or rollout workflows that belong in execution plans. Compare against skill selection triggers, account for reused views and material omissions, and check both directions (no unsupported behavior added; no material prose or contract rule omitted). Use [consistency comparison](principles.md#compare-related-representations) across related views.

## Four-layer diagram verification

Keep editable source (repository-supported Mermaid for diagrams, Markdown for tables). Report these four checks separately because none proves the others:

1. **Semantic fidelity:** Checked against governing sources, related views, and revealing boundary cases (with coverage limits).
2. **Syntax validity:** Checked on the exact embedded diagram source or table in the final document.
3. **Rendering and visual inspection:** Readable labels, no clipping or box overlap, and traceable connectors using an available local renderer. Never install a renderer merely to model, and keep temporary renders out of deliverables unless requested. In non-vision CLI turns, either rasterize rendered SVGs to inspect them visually or report Layer 3 visual layout inspection as unperformed. Never guess layout coordinates or `UpdateRelStyle` pixel offsets.
4. **Target-viewer compatibility:** Checked in the intended publication viewer when relevant.

Repeat affected checks after edits. When rendering tools are unavailable, report visual checks unperformed without calling settled semantics incomplete. Explicitly requested rendered output remains unmet until supplied. Multi-thread formal verification (such as TLA+/TLC, Lean 4, or Kani) and executable decision engines (such as DMN runtimes) are outside these preparation skills; optional bounded relational CLI checks use `elinvar` when already available on `PATH`.
