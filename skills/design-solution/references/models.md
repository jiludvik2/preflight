# Model technical architecture and contracts

Select the smallest set of models that makes material technical structure or behaviour explicit, including settled rules. Neither ambiguity nor a user diagram request is required. Place each view beside the contract it explains. Architecture documents also require the embedded context diagram in [architecture](architecture.md#system-context).

Explicit scope and format limits take precedence over defaults. A tiny change to one settled interface may need only signatures, semantics, and a revealing example. An explicitly requested diagram must show visual relationships, not a list of enums or a prose substitute.

## Choose the semantic view

Choose the question, detail level, and edge meanings before notation. Preserve adequate existing or user-selected notation unless a concrete semantic, readability, or rendering limit requires change. Reuse upstream domain meanings and canonical schemas (mapping components to domain actions, records to concepts, and technical states to business lifecycles). Do not force one service per context, one table per entity, or duplicate structural diagrams.

Inspect concerns across the stages below, raising the concern that dominates risk or uncertainty. When a trigger applies, include the view or reuse an adequate one. Explain any material omission or substitution in the operation notes (brevity alone does not justify omitting triggered coverage).

| Stage | Material technical content | Required explanatory coverage and default representation |
| --- | --- | --- |
| Stage 1. Outer context | System scope, users, or external interactions need explanation | C4 system context using Mermaid `C4Context` (embedded in every architecture document). |
| Stage 2. Boundaries and placement | Responsibilities allocated across collaborating components, or boundaries and interfaces change | Component structure and interactions using a Mermaid flowchart with boundaries and labelled invocation and data connectors. |
| Stage 2. Boundaries and placement | Runtime placement, process isolation, or infrastructure affects operation | Deployment using Mermaid `C4Deployment`. |
| Stage 3. Data and lifecycle | Concept identities, data relationships, or ownership affect technical behaviour | Domain-to-technical mapping and class or ER view, or adequate canonical types and schemas. |
| Stage 3. Data and lifecycle | Technical behaviour depends on a permanent domain or runtime lifecycle state | State model using Mermaid `stateDiagram-v2` (do not model one-off migration, backfill-cutover, or rollout workflows in durable designs, because those belong in execution plans). |
| Stage 4. Protocols and rules (parallel) | Call, message, or concurrency order determines a scenario's behaviour | Interaction sequence using Mermaid `sequenceDiagram` for consequential scenarios. |
| Stage 4. Protocols and rules (parallel) | Execution paths, branches, loops, or handoffs determine the end-to-end outcome | Activity or flow using a Mermaid flowchart (including material linear handoffs). |
| Stage 4. Protocols and rules (parallel) | Multiple cross-cutting conditions interact across outcomes where prose rules would hide overlaps, gaps, or precedence | Decision model using a Markdown decision table with an explicit hit policy. Keep independent or disjunct binary rules, single-key dispatch, linear guard ladders, and two or three simple rules as concise prose rules or discriminated unions without an omission note. |
| Stage 4. Protocols and rules (parallel) | Deadlines or relative timing constrain behaviour | Timing view using Mermaid `timeline` plus precise constraints in text. |

Build only the triggered subset top-to-bottom by stage, running peers within a stage concurrently. Fold exposed races, correlation keys, and upstream return checks back into contracts before you freeze.

A flowchart or sequence alone never replaces a component view when component structure is material. Follow these per-view rules.

- **Component flowcharts.** Separate ownership, invocation, and data transfer with boundaries and edge labels instead of flipping arrow directions. Draw databases, indexes, and persistent file or object stores as Mermaid cylinders (`id[("...")]`). Keep runtime components, processes, actors, and external services as rectangles (`id["..."]`). Declare one arrow-direction convention for the diagram in a one-line Markdown note outside the Mermaid fence (alongside any shape legend, matching [shared diagramming](../../../shared/diagramming.md#keep-connectors-traceable)). Default to **dependency and invocation direction** matching `C4Context`, where callers point to callees and both reads and writes point from the active component to the store (for example `Reader --> Store` and `Writer --> Store`, stating returned data in the edge label, or using `sequenceDiagram` when request and response ordering matters). Never mix dependency or invocation arrows (`caller --> callee` or `writer --> store`) with reversed data-flow read arrows (`store --> reader`) in the same diagram. Enclose in-process components inside their owning container or process `subgraph` instead of mixing peer abstraction levels. Never insert a central message-bus hub box (such as a single "Kafka" node) that hides producer-to-consumer coupling; model named channels or labelled producer-to-consumer flows instead. Ban bare "Uses" or "Calls" labels and bidirectional `<-->` or `BiRel` arrows. Mark whether each boundary crossing is an **in-process typed call** or an **inter-process serialised boundary** (containers, stores, queues, or brokers). Keep hosting nodes distinct from logical boundaries. Use `C4Deployment` for hosts and process isolation instead of UML deployment or `architecture-beta`.
- **Sequence views.** Preserve partial order using concurrency blocks or separate scenarios so vertical placement never invents a total order.
- **Activity flowcharts.** Give each view one process question and a consistent detail level. Include explicit decision questions and guards, plus clear completion, failure, waiting, and loop-exit conditions. Joins state all versus any, and "for each" never implies concurrency or all-recipient guarantees. Keep subordinate details in their owning activity.
- **Decision tables and timing views.** Use a decision table only when multiple cross-cutting conditions interact across distinct outcomes where prose rules would obscure overlaps, gaps, precedence, or unknown-versus-false handling. Write disjunct binary rules, single-key dispatch, linear guard ladders, or two or three simple rules as concise prose rules or a discriminated union instead. When a decision table is warranted, factor oversized combinatorial tables into linked sub-decisions when clearer, require intentional business priority (never overlap evasion) for `hit_policy=first`, state unmatched-input disposition on non-exhaustive tables, and specify aggregation semantics (`list`, `sum`, `min`, `max`, or `count`) for `hit_policy=collect`. Precede each decision table with a typed `<!-- decision-table: hit_policy=...; inputs=...; outputs=... -->` comment so `check_artifact.py` checks domains, `hit_policy=unique` disjointness, and `hit_policy=first` row reachability on finite `bool` or `enum` inputs. For timing, anchor events, units, clocks, and inclusive or exclusive bounds in prose (layout spacing carries no temporal semantics). Do not claim full UML conformance from Mermaid.

Keep editable source. Do not install new renderers merely for notation preference. Fall back from `C4Context` only for a concrete compatibility or rendering limit while preserving C4 context semantics. When falling back to a C4-styled `flowchart`, keep any Key or legend as a one-line Markdown note outside the Mermaid fence (never unconnected nodes). Plain-text boxes are a last resort.

## Align related views

Use [consistency comparison](../../../shared/principles.md#compare-related-representations) across views. Make each view's question, scope, and abstraction level clear so complementary views (component, sequence, data) share consistent facts without forcing identical nodes or arrows. Keep internal adapters distinct from peer components. Do not promote operations into components.

When a detailed view expands a component from a parent view, meet these three rules.

- Show the expanded component's boundary plus relevant external callers and dependencies (even on the same host).
- Connect boundary interactions to responsible internal parts and map detailed names back to parent elements where unclear.
- Check both directions. Material parent interactions must remain traceable in the detail, and boundary-crossing detail calls must match the parent's direction and purpose (internal-only calls may collapse away in the parent).

Before you remove, replace, or simplify any view, confirm where its question stays covered (replacing a component view with a workflow drops structural coverage). Trace sequence participants and payloads to defined component contracts, deployment hosts to logical boundaries, and technical states to business lifecycles.

## Lifecycle completeness

State the stateful subject, start conditions, legal transitions, triggers and guards, terminals, and interruption, retry, cancellation, and recovery behaviour. When technical states refine a business lifecycle, maintain `abs: TechState -> BizState` so every technical transition maps to a legal business transition or stutters within the same `BizState`. Return undecided business guards upstream to `define-change`.

Keep mutable lifecycle states separate from terminal closure or completion codes consistently across sibling entities (do not model closure reasons as states in one entity and as completion codes in another). Where external requests or records exist, identify which records change, correlation IDs, late or repeated observations, and effects left open when another subject closes. Never infer precedence, atomicity, or cancellation propagation from layout.

## Authority and proof

Diagrams explain authoritative contracts unless designated normative under repository conventions. Apply [shared diagramming](../../../shared/diagramming.md) for independent model-coverage inspection (including [alignment between related views](#align-related-views)), four-layer verification, `check_mermaid.py`, Mermaid `stateDiagram-v2` state models, and optional `elinvar` checks. Report bounds and unrun checks honestly.
