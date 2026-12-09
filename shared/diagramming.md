# Shared diagramming, statecharts, and model verification

Shared modeling mechanics for `define-change` and `design-solution`. Load when authoring, revising, or assessing diagrams or state-transition models.

## Statecharts and Mermaid state models

When a covered lifecycle makes event effects depend on state during Draft or substantive Revise:

- Select a state-transition view without waiting for a diagram request and supply editable Mermaid `stateDiagram-v2` source (or a complete transition table when no diagram is required).
- Preserve supported events, guards, observable effects, terminal behavior, and revealing lifecycle scenarios; use composite states, concurrent regions, or choice states only when supported behavior requires them.
- Derive accepted invariants only from governing obligations. Label provisional alternatives clearly and never encode an undecided business choice as an accepted guard.
- Keep separate lifecycles separate. Distinguish mutable lifecycle state from immutable outcomes, findings, dispositions, and completion codes. Use a short before/after trace table when cross-subject event ordering matters.
- Omission is not prohibition unless an explicitly closed transition contract makes it one. Mermaid is the state-machine notation for this standalone package; it does not invoke formal model checkers, and syntax or rendering checks never prove source fidelity or exhaustive verification.

<a id="relational-and-numeric-model-checks"></a>
## Relational and numeric model checks (Elinvar and Z3)

During Draft, substantive Revise, and bounded read-only Validate of named relational or numeric properties, check optional models only when non-trivial structure, rules, or contracts make the check materially useful (keep Validate read-only without creating temp files or editing governing artifacts, such as via stdin checks or read-only file inputs). Check availability on `PATH` (`command -v elinvar`, `command -v z3`) first; never auto-install missing tools or substitute Mermaid syntax alone for an unrun solver check.

- **Relational, temporal, and SQL models (`elinvar`).** Check cardinality, set membership, acyclic graphs, equivalence or transitivity, relational uniqueness, cross-entity invariants, non-vacuity (`vacuous`), non-interleaving Alloy 6 temporal invariants (`--induction`), and SQL DDL or migration compatibility (`elinvar import`, `elinvar diff`) when `elinvar` is on `PATH`. Keep multi-thread concurrency protocols, sequential invariant proofs, and bounded code verification in separate external formal-verification tools outside Preflight, and keep lifecycle statecharts whose event effects depend on state on the Mermaid state-model workflow above.
- **Numeric limits and decision tables (`z3 -smt2`).** Check resource budgets, timeout/retry arithmetic, cutoff math, and non-trivial decision-table overlap or gap completeness when `z3` is on `PATH`. Because Alloy integers default to small signed bitwidths (`4 Int`, `-8..7`) and larger bitwidths (`16 Int`) can time out to `unknown`, route non-trivial integer arithmetic and numeric budgets to Z3 instead of `elinvar`.
- **Execution and reporting rules:**
  - **Elinvar execution and status.** Run `elinvar check <file> [Name] --json --explain` (or read stdin via `-`) and inspect both exit status (`0` `holds`, `proved`, or `expect` met; `1` `counterexample` or unmet `expect`; `2` `unknown` or `vacuous`; `3` error) and JSON fields (`"verdict"`, `"errors"`, plus optional `"warnings"` and `"core"`; `--json` returns one object for a single command or `[Name]`, and a JSON array across multiple checks). For schema comparisons, `elinvar diff` exits `0` (`equivalent`), `1` (`tightened`, `loosened`, or `diverged`), `2` (`unknown`, `vacuous`, or `not_compared`), or `3` (error), and requires matching signatures and fields on both sides (`model.diff_mismatch` on added or dropped tables or columns means you should verify the post-migration SQL schema via `elinvar import`, `elinvar run <schema.sql>` for satisfiability, `elinvar discover <schema.sql>` for inductive invariants, or `elinvar check <schema.sql> --with <promises.als>`, because imported SQL alone contains no assertions and exits `3` with `als.no_command`). Run `elinvar render <file> --mermaid` to render model structure directly; piping `elinvar check <file> <Name> --json | elinvar render - --mermaid` only renders single-check results with a non-null `counterexample` instance or trace (`holds`, `proved`, `vacuous`, and `unknown` exit `3` with `eval.result`).
  - **Z3 execution and status.** Invoke `z3 -smt2 <file.smt2>` (or `z3 -smt2 -in` for stdin; never pass `-`). Z3 prints `sat`, `unsat`, or `unknown` on stdout and exits `0` in all three cases (`1` on SMT-LIB syntax or symbol errors, `108` on missing or unreadable input files, `109` on CLI usage errors). Require exit `0` with no `(error ...)` output before trusting the printed verdict, and pair `unsat` property checks with a separate `sat` witness check on the premises so contradictory rules do not masquerade as proofs.
  - **Limits and honest reporting.** Treat `vacuous` and `unknown` as unproved checks requiring rule fixes or explicit reporting, never as `holds`. Record `als.int_wrap`, `model.vacuous_premise`, or `model.trivial_holds` warnings, `--no-overflow`, declared atom scopes (even with `--induction`, which proves unbounded steps within the declared scope only), and any `sql.skipped` or `not_compared` unread rules in SQL diffs (aligning compared columns with matching `REFERENCES` where needed to avoid type-join errors). Report scope, bounds, assumptions, omitted behavior, and unrun checks honestly whenever `elinvar` or `z3` is absent or disallowed; neither tool proves source fidelity or completeness outside the encoded model.

<a id="deterministic-decision-table-and-mermaid-checks"></a>
### Deterministic decision-table and Mermaid checks

Run these stdlib helpers together in one combined shell call during Draft, substantive Revise, and read-only Validate (passing `-` for standard input avoids creating temp files):

- **Decision tables ([check_decision_table.py](check_decision_table.py)).** This script parses Markdown pipe tables and optional `<!-- decision-table: hit_policy=...; inputs=...; outputs=... -->` metadata (or CLI `--hit-policy`, `--inputs`, `--outputs`, and `--table-index`), compiles predicates to SMT-LIB2, and runs `z3` to detect `row_unsat`, `overlap` (`unique`), `shadowed_row` (`first`), `conflicting_overlap` (`all`), and `gap` completeness findings. Pass `--emit-smt2` to emit deterministic SMT-LIB2 scripts with Python stdlib only. Without `--emit-smt2`, the script fails closed with exit `2` (`status: "unavailable"` in `--json`) when `z3` is absent on `PATH`.
- **Flowcharts and statecharts ([check_mermaid.py](check_mermaid.py)).** This script uses Python stdlib only to parse Mermaid `flowchart` or `graph` and `stateDiagram-v2` blocks from `.md`, `.mmd`, or `-` (skipping sequence, C4, timeline, and ER blocks). Flowcharts check `isolated_node`, `diamond_underbranched`, `diamond_unlabeled_edge`, `unreachable_cycle`, `trap_cycle`, and `xor_to_and_join`. Statecharts check per-region `unreachable_state`, `no_path_to_terminal`, and `ambiguous_transition`. Add `--parent-map` (or inline `<!-- parent-map: ... -->`), `--acyclic`, and `--must-mediate SRC:DST:MEDIATOR` (or inline `<!-- check: ... -->`) to check parent-detail flowchart homomorphism (`undeclared_boundary_crossing`, `unrealized_parent_edge`), flowchart acyclicity (`dependency_cycle`), and mandatory mediation (`mediation_bypass`).

<a id="structural-modeling-patterns"></a>
### Structural modeling patterns (Tier 2)

When non-trivial cross-context translation, schema rollout, or state refinement drives design risk, apply these optional structural patterns with `elinvar` when on `PATH` (or separate external model-checking tools outside Preflight when concurrent interleaving is central):

1. **Context-map translation sufficiency and non-interference (`elinvar`).** Model source state, restricted translation, and consumer decisions; check `translate[s1] = translate[s2] implies downstreamDecision[s1] = downstreamDecision[s2]` and restricted-field projection invariants.
2. **Mixed-version SQL rollout and crash-idempotent backfill (`elinvar` temporal).** Model interleaved old and new application steps against expanded schemas, crash-resumable backfill idempotence, and prior-release rollback readability.
3. **Domain-to-technical state refinement (`elinvar`).** Verify an abstraction mapping `abs: TechState -> BizState` preserves legal business transitions (or stutters inside the same `BizState`) when multiple technical states refine one business state or one process hosts two contexts.

## Independent model-coverage inspection

Before judging supplied models, both author and reviewer inspect governing sources for material concepts, responsibilities, lifecycles, conditions, boundaries, and paths to determine which views are needed. Compare against skill selection triggers, account for reused views and material omissions, and check both directions (no unsupported behavior added; no material prose or contract rule omitted). Use [consistency comparison](principles.md#compare-related-representations) across related views.

## Four-layer diagram verification

Keep editable source (repository-supported Mermaid for diagrams, Markdown for tables). Report these four checks separately because none proves the others:

1. **Semantic fidelity:** Checked against governing sources, related views, and revealing boundary cases (with coverage limits).
2. **Syntax validity:** Checked on the exact embedded diagram source or table in the final document.
3. **Rendering and visual inspection:** Readable labels, no clipping or box overlap, and traceable connectors using an available local renderer. Never install a renderer merely to model, and keep temporary renders out of deliverables unless requested. In non-vision CLI turns, either rasterize rendered SVGs to inspect them visually or report Layer 3 visual layout inspection as unperformed. Never guess layout coordinates or `UpdateRelStyle` pixel offsets.
4. **Target-viewer compatibility:** Checked in the intended publication viewer when relevant.

Repeat affected checks after edits. When rendering tools are unavailable, report visual checks unperformed without calling settled semantics incomplete. Explicitly requested rendered output remains unmet until supplied. Multi-thread formal verification (such as TLA+/TLC, Lean 4, or Kani) and executable decision engines (such as DMN runtimes) are outside these preparation skills; optional bounded relational and numeric CLI checks use `elinvar` and `z3` when already available on `PATH`.
