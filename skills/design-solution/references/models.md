# Models and diagrams

During Draft and substantive Revise, select and include the smallest set of models that makes material technical structure or behavior explicit, including settled rules (neither ambiguity nor a user diagram request is required). Place each view beside the contract it explains. Architecture documents also require the embedded context diagram in [architecture](architecture.md#system-context).

Explicit scope and format limits take precedence ("Suggest where modelling would help" recommends views without generating them; Review and Validate stay read-only). A tiny change to one settled interface may need only signatures, semantics, and a revealing example. An explicitly requested diagram must show visual relationships, not a list of enums or prose substitute.

## Choose the semantic view

Choose the question, detail level, and edge meanings before notation. Preserve adequate existing or user-selected notation unless a concrete semantic, readability, or rendering limit requires change. Reuse upstream domain meanings and canonical schemas (mapping components to domain actions, records to concepts, and technical states to business lifecycles) without forcing one service per context, one table per entity, or duplicate structural diagrams.

Inspect concerns in priority order, raising the dominant risk or uncertainty. When a trigger applies, include the view or reuse an adequate one; explain any material omission or substitution in the operation notes (brevity alone does not justify omitting triggered coverage).

| Priority | Material technical content | Required explanatory coverage and default representation |
| --- | --- | --- |
| 1 | Responsibilities allocated across collaborating components, or boundaries/interfaces change | Component structure and interactions: Mermaid flowchart with boundaries and labelled invocation/data connectors. |
| 2 | System scope, users, or external interactions need explanation | C4 system context: Mermaid `C4Context` (embedded in every architecture document). |
| 3 | Concept identities, data relationships, or ownership affect technical behavior | Domain-to-technical mapping and class/ER view, or adequate canonical types/schemas. |
| 4 | Execution paths, branches, loops, or handoffs determine end-to-end outcome | Activity or flow: Mermaid flowchart (including material linear handoffs). |
| 5 | Call, message, or concurrency order determines a scenario's behavior | Interaction sequence: Mermaid `sequenceDiagram` for consequential scenarios. |
| 6 | Technical behavior depends on lifecycle state | State machine: Mermaid `stateDiagram-v2` or a complete transition table when no diagram is selected. |
| 7 | Runtime placement, process isolation, or infrastructure affects operation | Deployment: Mermaid `C4Deployment`. |
| 8 | Interacting conditions determine technical outcomes | Decision model: Markdown decision table with explicit hit policy. |
| 9 | Deadlines or relative timing constrain behavior | Timing view: Mermaid `timeline` plus precise constraints in text. |

A flowchart or sequence alone never replaces a component view when component structure is material. Key per-view rules:

- **Component flowcharts:** Separate ownership, invocation (caller to callee, adding response when information matters), and data transfer. Keep hosting nodes distinct from logical boundaries; use `C4Deployment` for hosts and process isolation rather than UML deployment or `architecture-beta`.
- **Sequence views:** Preserve partial order using concurrency blocks or separate scenarios so vertical placement never invents a total order.
- **Activity flowcharts:** One process question and consistent detail level per view; explicit decision questions and guards; clear completion, failure, waiting, and loop-exit conditions; joins state all versus any ("for each" never implies concurrency or all-recipient guarantees); keep subordinate details in their owning activity.
- **Decision tables and timing views:** State matching semantics (exclusive, first-match, or all-match) and expose gaps or overlaps. For timing, anchor events, units, clocks, and inclusive/exclusive bounds in prose (layout spacing carries no temporal semantics). Do not claim full UML conformance from Mermaid.

Keep editable source and do not install new renderers merely for notation preference. State models use Mermaid without a formal-checking dependency. Fall back from `C4Context` only for a concrete compatibility or rendering limit while preserving C4 context semantics (plain-text boxes are a last resort).

## Align related views

Use [consistency comparison](../../../shared/principles.md#compare-related-representations) across views. Make each view's question, scope, and abstraction level clear so complementary views (component, sequence, data) share consistent facts without forcing identical nodes or arrows. Keep internal adapters distinct from peer components, and do not promote operations into components.

When a detailed view expands a component from a parent view:
- Show the expanded component's boundary plus relevant external callers and dependencies (even on the same host).
- Connect boundary interactions to responsible internal parts and map detailed names back to parent elements where unclear.
- Check both directions: material parent interactions must remain traceable in the detail, and boundary-crossing detail calls must match the parent's direction and purpose (internal-only calls may collapse away in the parent).

Before removing, replacing, or simplifying any view, confirm where its question stays covered (replacing a component view with a workflow drops structural coverage). Trace sequence participants and payloads to defined component contracts, deployment hosts to logical boundaries, and technical states to business lifecycles. Run [check_mermaid.py](../../../shared/check_mermaid.py) with `--parent-map` (or an inline `<!-- parent-map: ... -->` directive) to check parent-detail flowchart homomorphism, `--acyclic` for dependency cycles, and `--must-mediate` for mandatory boundaries. For technical-to-business state refinement or multi-context processes, see [structural modeling patterns](../../../shared/diagramming.md#structural-modeling-patterns) (`abs: TechState -> BizState`).

## Keep connectors traceable

Arrange nodes and connectors in context and component diagrams so every path is easy to trace: minimize box intersections, overlapping segments, and crossings, and keep arrowheads and labels distinct (preserve message order in sequence diagrams). Inspect the rendered output and refine direction, declaration order, grouping, or supported C4 controls (`UpdateLayoutConfig`, `UpdateRelStyle`; C4 does not support PlantUML `Lay_*` commands) instead of accepting the first layout. Split crowded views into focused views with consistent IDs while preserving the required system context. Never delete relationships or reverse arrows to simplify routing; report unavoidable crossings or unperformed visual checks honestly.

## Lifecycle completeness

State the stateful subject, start conditions, legal transitions, triggers/guards, terminals, and interruption, retry, cancellation, and recovery behavior. Where external requests or records exist, identify which records change, correlation IDs, late or repeated observations, and effects left open when another subject closes. Never infer precedence, atomicity, or cancellation propagation from layout. Follow [shared diagramming](../../../shared/diagramming.md#statecharts-and-mermaid-state-models) for Mermaid `stateDiagram-v2` state models and checking limits. Run [check_mermaid.py](../../../shared/check_mermaid.py) on Mermaid `stateDiagram-v2` blocks for per-region reachability, terminal paths, ambiguous transitions, and `--must-mediate`, and use [structural modeling patterns](../../../shared/diagramming.md#structural-modeling-patterns) for `abs: TechState -> BizState` refinement checks.

## Authority and proof

Diagrams explain authoritative contracts unless designated normative under repository conventions. Apply [independent model-coverage inspection](../../../shared/diagramming.md#independent-model-coverage-inspection) (including [alignment between related views](#align-related-views)) and [four-layer diagram verification](../../../shared/diagramming.md#four-layer-diagram-verification). Run [deterministic decision-table and Mermaid checks](../../../shared/diagramming.md#deterministic-decision-table-and-mermaid-checks) ([check_decision_table.py](../../../shared/check_decision_table.py) and [check_mermaid.py](../../../shared/check_mermaid.py)) for Markdown tables, flowcharts, and statecharts. For non-trivial structural constraints, SQL schema diffs, decision tables, numeric limits, or [structural modeling patterns](../../../shared/diagramming.md#structural-modeling-patterns), apply optional `elinvar` or `z3` checks under [relational and numeric model checks](../../../shared/diagramming.md#relational-and-numeric-model-checks) when available on `PATH`, reporting bounds and unrun checks honestly.
