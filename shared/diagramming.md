# Shared diagramming, state modelling, and verification

This guide covers shared diagramming, rendering, connector layout, and deterministic or relational model verification for `define-change` and `design-solution`. Load it once models are selected in `references/models.md` (state models and `elinvar` during model construction, and rendering and connector layout after prose polish), or when you inspect or lay out existing diagrams.

## State models with Mermaid

Use Mermaid `stateDiagram-v2` when you author or substantively update a covered permanent lifecycle whose event effects depend on state. Read-only assessments, early chat sketches, and layout-only edits instead inspect existing `stateDiagram-v2` charts without regenerating diagrams.

- Preserve states, events, guards, effects, repeated events, and terminal behaviour from accepted sources. Use hierarchy or concurrent regions only when supported by the source rules.
- Derive accepted invariants only from supported obligations. Label provisional assumptions clearly. Never encode an undecided business choice as an accepted guard.
- Lock expected outcomes for concrete cases before tracing state-model scenarios or running checks. Put a short plain-English paraphrase beside each non-trivial guard or invariant, and quarantine any ambiguous specification clause that cannot be paraphrased cleanly into front-matter `open_questions` rather than coercing it into logic.
- Keep separate lifecycles separate. Distinguish mutable lifecycle states from immutable outcomes, findings, dispositions, and terminal closure or completion codes consistently across sibling entities. Add a short before-and-after trace table when cross-subject event ordering matters.
- Keep semantic review, syntax checks, rendering, and target-viewer compatibility distinct. Diagram checks do not establish exhaustive formal proof or source fidelity.
- Multi-thread concurrency protocols, sequential proofs, or bounded code checks outside Mermaid state models route to separate formal verification tools outside Preflight.

<a id="relational-model-checks"></a>
## Relational model checks (Elinvar)

Run optional `elinvar` checks only when non-trivial structure, rules, or SQL contracts make them materially useful. When running read-only, use `-` stdin or existing files without creating temporary files or editing artifacts. Check `command -v elinvar` first. Never auto-install missing tools or substitute Mermaid syntax alone for an unrun solver check.

- **Scope.** Check cardinality, set membership, acyclic graphs, equivalence or transitivity, relational uniqueness, cross-entity invariants, non-vacuity, non-interleaving Alloy 6 temporal invariants (`--induction`), and SQL DDL or schema diffs (`elinvar import`, `elinvar diff`). Keep lifecycle statecharts in Mermaid `stateDiagram-v2`, and route multi-thread concurrency or bounded code proofs to separate formal verification tools outside Preflight.
- **Commands.** Run `elinvar --help` for flags. Run `elinvar check <file> [Name] --json --explain` (or `-` for stdin) and inspect both exit code and JSON `verdict` and `warnings`. For SQL migrations whose tables or columns change (causing `model.diff_mismatch` on `elinvar diff`), verify post-migration SQL with `elinvar import`, `run`, `discover`, or `check <schema.sql> --with <promises.als>`. Run `elinvar render <file> --mermaid` (or pipe one counterexample JSON into `elinvar render - --mermaid`) to visualise structure or traces.
- **Pre-check expectations and paraphrases.** Lock expected outcomes for concrete cases before running the solver. Put a short plain-English paraphrase beside each non-trivial scratch-model invariant or guard, and quarantine any ambiguous specification clause that cannot be paraphrased cleanly into front-matter `open_questions` rather than coercing it into logic.
- **Honest reporting.** Treat `vacuous` and `unknown` as unproved, never as `holds`. Report integer-wrap or vacuity warnings, declared atom scopes (even with `--induction`), any `sql.skipped` or `not_compared` SQL diff rules, omitted behaviour, and unrun checks honestly when `elinvar` is absent or disallowed.

<a id="deterministic-mermaid-checks"></a>
## Deterministic Mermaid checks

Run [check_mermaid.py](check_mermaid.py) (Python 3.11+ standard library only). Pass `-` for stdin when running read-only without temporary files.

The script parses `flowchart`, `graph`, `stateDiagram-v2`, `erDiagram`, `classDiagram`, and `C4Context` blocks from one or more `.md` or `.mmd` paths, or `-` for stdin. It skips `sequenceDiagram`, `timeline`, and other C4 diagram types (`C4Container`, `C4Component`, `C4Dynamic`, `C4Deployment`). By default, `flowchart` checks enforce `isolated_node` (keep keys and legends as Markdown prose outside Mermaid fences) and unlabelled or underbranched decision diamonds. `stateDiagram-v2` checks reachability, terminals, and ambiguous transitions. `erDiagram` checks duplicate and type conflicts, unlabelled relationships, and `erd_many_to_many` on `PK` or `FK` keyed blocks (or `--normalized-erd`). `classDiagram` checks duplicates, type conflicts, and unlabelled associations. `C4Context` forbids bidirectional `BiRel*` relationships (`c4_bidirectional_rel`). Pass `--control-flow` on activity or workflow flowcharts to enforce `trap_cycle` and `unreachable_cycle` (pair with `--block-index N` on a single file when mixing structural maps and activity flowcharts), and pass `--acyclic` to forbid all flowchart cycles.

Never use vague or bare-ID decision diamond labels or guards (`{Valid?}`, `{Compliant?}`, `{OK?}`, `{Meets ADR-002?}`, `[REQ-001-002]`). State the concrete domain condition (for example `{Payment settled?}`).

<a id="structural-modeling-patterns"></a>
## Structural modelling patterns

When non-trivial cross-context translation, schema rollout, or state refinement drives design risk, apply these optional verification patterns with `elinvar` where applicable. Translation sufficiency and `abs: TechState -> BizState` are functional invariants owned by `domain-meaning.md` in `define-change` and `models.md` in `design-solution`.

1. **Context-map translation sufficiency and non-interference (`elinvar`).** Model source state, restricted translation, and consumer decisions. Check `translate[s1] = translate[s2] implies downstreamDecision[s1] = downstreamDecision[s2]` and restricted-field projection invariants.
2. **Mixed-version SQL rollout and crash-idempotent backfill (`elinvar` temporal).** Model interleaved `OldApp` and `NewApp` steps against expanded schemas, crash-resumable backfill idempotence, and prior-release rollback readability.
3. **Domain-to-technical state refinement (`elinvar`).** Verify that `abs: TechState -> BizState` preserves legal business transitions (or stutters inside the same `BizState`). Run this check when multiple technical states refine one business state, or when one process hosts two contexts.

## Independent model-coverage inspection

Before judging supplied models, both author and reviewer inspect governing sources for material concepts, responsibilities, permanent domain or runtime lifecycles, conditions, boundaries, and paths to decide which views are needed. Exclude one-off migration, backfill-cutover, or rollout workflows, because those belong in execution plans. Compare against skill selection triggers, account for reused views and material omissions, and check both directions (no unsupported behaviour added, and no material prose or contract rule omitted). Use [consistency comparison](principles.md#compare-related-representations) across related views.

## Four-layer diagram verification

Keep editable source (repository-supported Mermaid for diagrams, Markdown for tables). Report these four checks separately because none proves the others.

1. **Semantic fidelity.** Checked against governing sources, view-method fit, related views, and revealing boundary cases (with coverage limits).
2. **Syntax validity.** Checked on the exact embedded diagram source or table in the final document.
3. **Rendering and visual inspection.** Readable labels, no clipping, box overlap, or detached or ambiguous floating edge labels, and traceable connectors. Render Mermaid diagrams with available host or CLI rendering tools when supported. In non-vision CLI turns, either rasterise rendered SVGs to inspect them visually or report Layer 3 visual layout inspection as unperformed. Never guess layout coordinates or `UpdateRelStyle` pixel offsets. Keep temporary renders out of deliverables unless requested.
4. **Target-viewer compatibility.** Checked in the intended publication viewer when relevant.

Repeat affected checks after edits. When rendering tools are unavailable, report visual checks as unperformed without calling settled semantics incomplete. Explicitly requested rendered output remains unmet until supplied.

## Keep connectors traceable

Arrange nodes and connectors in context, component, and workflow diagrams so every path is easy to trace. Minimise box intersections, overlapping segments, and crossings. Keep arrowheads and labels distinct. For Dagre-laid-out Mermaid flowcharts, declare all nodes before edges, order node declarations by reading tier, emit edges in matching order, and untangle crossings by swapping same-tier sibling order. Inspect rendered output and refine direction, declaration order, or grouping. For native C4, prefer `UpdateLayoutConfig` over `UpdateRelStyle` pixel offsets. Place any shape, arrow-direction, or custom-style legend as a one-line Markdown note outside the Mermaid fence rather than as unconnected nodes. C4 does not support PlantUML `Lay_*` commands. Do not accept the first layout. Split crowded views with consistent IDs while preserving the required system context. Never delete relationships or reverse arrows to simplify routing. Report unavoidable crossings or unperformed visual checks honestly.
