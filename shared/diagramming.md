# Shared diagramming, statecharts, and model verification

Shared modeling mechanics for `define-change` and `design-solution`. Load when authoring, revising, or assessing diagrams or state-transition models.

## Statecharts and Mermaid state models

When a covered lifecycle makes event effects depend on state during Draft or substantive Revise:

- Select a state-transition view without waiting for a diagram request and supply editable Mermaid `stateDiagram-v2` source (or a complete transition table when no diagram is required).
- Preserve supported events, guards, observable effects, terminal behavior, and revealing lifecycle scenarios; use composite states, concurrent regions, or choice states only when supported behavior requires them.
- Derive accepted invariants only from governing obligations. Label provisional alternatives clearly and never encode an undecided business choice as an accepted guard.
- Keep separate lifecycles separate. Distinguish mutable lifecycle state from immutable outcomes, findings, dispositions, and completion codes. Use a short before/after trace table when cross-subject event ordering matters.
- Omission is not prohibition unless an explicitly closed transition contract makes it one. Mermaid is the state-machine notation for this standalone package; it does not invoke formal model checkers, and syntax or rendering checks never prove source fidelity or exhaustive verification.

## Independent model-coverage inspection

Before judging supplied models, both author and reviewer inspect governing sources for material concepts, responsibilities, lifecycles, conditions, boundaries, and paths to determine which views are needed. Compare against skill selection triggers, account for reused views and material omissions, and check both directions (no unsupported behavior added; no material prose or contract rule omitted). Use [consistency comparison](principles.md#compare-related-representations) across related views.

## Four-layer diagram verification

Keep editable source (repository-supported Mermaid for diagrams, Markdown for tables). Report these four checks separately because none proves the others:

1. **Semantic fidelity:** Checked against governing sources, related views, and revealing boundary cases (with coverage limits).
2. **Syntax validity:** Checked on the exact embedded diagram source or table in the final document.
3. **Rendering and visual inspection:** Readable labels, no clipping or box overlap, and traceable connectors using an available local renderer. Never install a renderer merely to model, and keep temporary renders out of deliverables unless requested. In non-vision CLI turns, either rasterize rendered SVGs to inspect them visually or report Layer 3 visual layout inspection as unperformed. Never guess layout coordinates or `UpdateRelStyle` pixel offsets.
4. **Target-viewer compatibility:** Checked in the intended publication viewer when relevant.

Repeat affected checks after edits. When rendering tools are unavailable, report visual checks unperformed without calling settled semantics incomplete. Explicitly requested rendered output remains unmet until supplied. Formal verification and executable decision engines are outside these preparation skills.
