# Shared diagramming, statecharts, and model verification

Shared modeling mechanics for `define-change` and `design-solution`. Load when authoring, revising,
or assessing diagrams or state-transition models.

## Statecharts and Mermaid state models

When a covered lifecycle makes event effects depend on state during Draft or substantive Revise:

- Select a state-transition view without waiting for a diagram request and supply editable Mermaid
  `stateDiagram-v2` source (or a complete transition table when no diagram is required).
- Preserve supported events, guards, observable effects, terminal behavior, and revealing lifecycle
  scenarios; use composite states, concurrent regions, or choice states only when supported
  behavior requires them.
- Derive accepted invariants only from governing obligations; label provisional alternatives
  clearly and never encode an undecided business choice as an accepted guard.
- Keep separate lifecycles separate—distinguish mutable lifecycle state from immutable outcomes,
  findings, dispositions, and reason codes; use a short before/after trace table when cross-subject
  event ordering matters.
- Omission is not prohibition unless an explicitly closed transition contract makes it one. Mermaid
  is the state-machine notation for this standalone package; it does not invoke formal model
  checkers, and syntax or rendering checks never prove source fidelity or exhaustive verification.

## Independent model-coverage inspection

Before judging supplied models, both author and independent reviewer inspect governing sources for
material concepts, responsibilities, lifecycles, conditions, boundaries, and paths to identify the
views actually needed. Compare against skill selection triggers, account for adequate reused views
and material omissions, and check both directions (no unsupported behavior added; no material
prose/contract rule omitted). Use [consistency comparison](principles.md#compare-related-representations)
across related views without adding a separate coverage report or review pass.

## Four-layer diagram verification

Keep editable source (repository-supported Mermaid for diagrams, Markdown for tables). Report these
four checks separately—none proves the others:

1. **Semantic fidelity:** Checked against governing sources, alignment with related views, and
   revealing boundary cases/combinations (with coverage limits).
2. **Syntax validity:** Exact embedded diagram source or table expressions in the final document.
3. **Rendering & visual inspection:** Readable labels, no clipping/overlap, and traceable
   connectors using an available local renderer (never install a renderer merely to model; keep
   temporary renders out of deliverables unless requested).
4. **Target-viewer compatibility:** Checked in the intended publication environment when relevant.

Repeat affected checks after edits. If rendering tools are unavailable, report unperformed visual
checks without calling settled semantics incomplete (explicitly requested rendered output stays
unmet until supplied). Formal verification and executable decision engines are outside these
preparation skills.
