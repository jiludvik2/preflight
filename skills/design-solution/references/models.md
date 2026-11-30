# Models and diagrams

During Draft and substantive Revise, select and include the smallest set of models that makes
material technical structure or behavior explicit. Inspect responsibilities, dependencies,
execution paths, data relationships, state-dependent behavior, interacting conditions, runtime
placement and timing. Settled rules still select useful views; ambiguity and a diagram request
are not prerequisites. Include the selected models beside the design content they explain.
Architecture documents also require the embedded context diagram in
[architecture](architecture.md#system-context). Do not create an architecture document merely
to model a small change, or produce every view in the table below.

Explicit scope and format limits prevail. "Suggest where modelling would help" requests
recommendations only. Review and Validate assess adequacy within their read-only scope.
A simple interface can be complete with signatures, semantics and a revealing example.
Select views for material relationships, rather than adding a diagram for every type or step.
Establish each selected view's question, scope, meaning, representation, governing source and
checks in working reasoning or the existing operation record, not new mandatory metadata.

An explicitly requested model remains a deliverable. Distinguish a model from a diagram:
a requested diagram needs meaningful visual relationships, not a list of enums or a prose
substitute. Conversation context can establish that a diagram is expected. Reuse adequate
views and explain their source and any technical refinement. Linking can suffice except for
the required embedded architecture context. Complete each selected, requested or reused view
within its stated scope, or identify the particular output or check that remains unresolved.

## Choose the semantic view

Choose the question, useful level of detail and meaning of edges before the notation. Preserve
adequate existing or user-selected notation unless a concrete semantic, readability or supported
rendering limitation requires a change. Agent preference alone is not a reason to redraw.

Reuse requirements and domain models as the basis for technical realization. Show which
components implement domain actions, which records represent concepts and how technical states
refine business transitions. Preserve meanings, information constraints and decision ownership.
Do not infer one service per domain context or one table per entity. Canonical types or schemas
can supply an adequate data view without a duplicate record diagram or another owning definition.
Distinguish conceptual relationships, logical schema, physical storage and execution records when
those differences matter. Operational records can be domain concepts when operations are the subject.

Inspect the following concerns in priority order, raising the concern that carries the dominant
risk or uncertainty. This is an order of attention, not a fixed production sequence. When a
trigger applies, include the corresponding coverage or reuse an adequate representation.
Explain a material omission or substitution in the existing operation notes or result: identify
where equivalent coverage exists, the scope exclusion or the unresolved decision. Brevity alone
does not justify omitting material structure or behavior. Simple changes need no omission checklist.

| Priority | Material technical content | Required explanatory coverage and default representation |
| --- | --- | --- |
| 1 | Responsibilities are allocated across collaborating components, or material component boundaries or interfaces change | Component structure and interactions: Mermaid flowchart with responsibility boundaries and labelled invocation and data connectors. |
| 2 | System scope, users or external interactions need explanation | C4 system context: Mermaid C4Context. Every architecture document requires its embedded context view as specified above. |
| 3 | Concept identities, data relationships or ownership affect technical behavior | Domain-to-technical mapping and class or entity-relationship view, or adequate canonical types or schemas. Reuse domain meanings and distinguish them from storage structure. |
| 4 | Execution paths, branches, loops or handoffs determine the end-to-end outcome | Activity or flow: Mermaid flowchart, including material linear handoffs. |
| 5 | Call, message or concurrency order determines a scenario's behavior | Interaction sequence: Mermaid sequenceDiagram for consequential scenarios. |
| 6 | Technical behavior depends on lifecycle state | State machine: Mermaid stateDiagram-v2 or a complete transition table when no diagram is selected. |
| 7 | Runtime placement, process isolation or infrastructure affects operation | Deployment: Mermaid C4Deployment. |
| 8 | Interacting conditions determine technical outcomes | Decision model: Markdown decision table with explicit matching semantics. |
| 9 | Deadlines or relative timing constrain behavior | Timing view: Mermaid timeline plus precise constraints in companion text. |

A component view establishes responsibilities, boundaries and connections. A flowchart of actions
establishes execution paths; a sequence establishes scenario-specific ordering. A flow or sequence
alone does not replace the component view when component structure is material. For a small change
to one settled interface, existing signatures, semantics and a revealing example may suffice.

For component flowcharts, define roles, boundaries and connector meanings. Distinguish ownership,
invocation and data transfer. Draw invocation from caller to callee; include a response when its
information matters. Hosting nodes are runtime locations, not logical responsibility boundaries.
Use C4Deployment to place runtime instances in hosts or processes and show relevant isolation and
communication. Do not substitute UML deployment or Mermaid architecture-beta as the default.

In sequence views, preserve supported partial order. Use concurrency constructs or separate scoped
scenarios when participants can act independently; vertical position must not invent a total order.

For activity flowcharts, give each view one process question and a consistent level of detail.
Use concise action labels, explicit decision questions and guards that distinguish the relevant
alternatives. Name supported completion, failure and waiting outcomes. Distinguish returning one
case's result from completing the wider operation. Keep subordinate detail in its owning activity
unless its branches change the outcome shown here.
For a retry or other consequential loop, show what changes or permits another attempt and what
ends repetition. A wait for an input is different from a correction to an invalid plan. State
whether a join waits for all paths, any path or another defined condition. An arrow labelled
"for each" does not establish iteration, concurrency or completion semantics. For example, a
publication flow must distinguish finishing one recipient from satisfying its overall delivery
condition. Derive that condition from the governing contract rather than inventing an all-recipient
guarantee. Check material path reachability, branch coverage and consistency with the owning rules.

For decision tables, state whether rows are mutually exclusive, first-match in a specified order,
or all-match with defined combination semantics. Expose overlaps, gaps and undecided outcomes.
For timing views, identify event anchors, units, deadlines and relevant inclusivity or clock rules.
A timeline communicates event placement, but its layout does not enforce precise temporal semantics.
Do not claim full UML compliance or UML timing semantics from Mermaid notation.

Keep editable source. These defaults preserve adequate reused views and explicit notation choices
unless a concrete conflict requires a change. Do not introduce a renderer or dependency merely to
follow a notation preference. State models use Mermaid without a formal-checking dependency.

Use a fallback from the required C4 context notation only for a concrete compatibility or
rendering limitation. Identify the limitation and use a supported renderable notation with explicit roles, boundaries and
purposeful, directed relationships. A C4 context fallback must preserve C4 context semantics.
Plain-text boxes and connectors are a last resort when no suitable renderable option is available;
a block labeled "C4 system context" alone does not establish compliance. Missing validation tools
do not prove viewer incompatibility. When support is unknown, retain the default editable source
and report unperformed checks. Other views remain conditional on material technical content;
do not require a diagram bundle.

## Align related views

Use the shared [comparison procedure](../../../shared/principles.md#compare-related-representations)
to select relevant relationships and report scope, evidence and limits. Apply the technical
alignment criteria below within the existing authoring or review work.

When several views describe the same design, make each view's question, scope and level of
detail clear through its title, labels or nearby prose. Keep shared identities and meanings
consistent. Distinguish a decomposition from views that answer different questions. A component
diagram, sequence diagram and data model need not contain the same nodes or relationships.

In component views, distinguish components, their internal parts, provided operations, stored
data and external systems where confusion would affect understanding. Do not present an internal
adapter as a peer of its owning component without explaining that relationship. An operation
does not need to become a component.

When a view expands a component from another view:

- Identify the expanded component and its boundary.
- Show relevant callers and dependencies outside that boundary, even when they belong to the
  same application or host.
- Connect boundary interactions to the responsible internal parts or operations. Explain how
  detailed names and endpoints map to the parent elements where that mapping is unclear.
  Names may become more specific at the detailed level.
- Check both directions within the views' shared scope. Material parent interactions must
  remain traceable in the detail. Detailed interactions crossing the expanded boundary must
  agree with the parent view's direction and purpose.
- Allow internal interactions to disappear when their endpoints collapse into one parent component.

A focused view may omit unrelated behavior. Explain its scope without excluding interactions
needed to answer its stated question or satisfy the requested deliverable. Resolve unexplained
differences by correcting the views or explaining their actual scope difference. Do not invent
behavior to complete a diagram.

Before removing, replacing or simplifying a view, identify the question it answered and where
that coverage will remain. Revise the component view when boundaries or interfaces change;
replacing it with a workflow does not preserve its structural explanation. Retain useful coverage
or report the particular unresolved gap, including on revisions focused on another contract.

Trace consequential sequence participants and exchanges to defined component responsibilities
and interfaces. Check that payloads agree with their contracts, deployment locations agree with
logical boundaries, and technical states preserve the governing lifecycle meaning. Explain scope
and abstraction differences rather than forcing views to contain identical elements.

Invocation arrows, data relationships and state transitions express different relationships.
Related views need consistent facts, not identical arrows. Use a short mapping table when names
or aggregation make the relationship difficult to follow. Do not require a mapping register,
a fixed diagram hierarchy, or a detailed diagram for every component.

## Keep connectors traceable

In architecture context and component interaction diagrams, arrange nodes and route connectors
so each relationship is easy to follow from its source to its destination. Avoid overlapping
connector segments and unnecessary crossings. Keep lines clear of unrelated nodes and labels,
and keep relationship labels and arrowheads distinct. Sequence diagrams may need crossings to
show message order; preserve that order.

Use the supported notation's layout controls: adjust direction, node order, spacing, grouping
or label placement. Inspect the rendered result and revise the layout when paths are ambiguous.
If a complex view remains crowded, use focused views with consistent component identities and
explicit scope, retaining the required system context view. Preserve material relationships,
directions and boundaries; do not remove or merge distinct interactions just to simplify routing.
Where crossings cannot reasonably be avoided, minimize them and keep each path traceable.
Report remaining ambiguities and unperformed visual checks.

For C4 context and deployment views, inspect the rendered layout for connectors crossing unrelated
boxes or labels, coincident line segments, line crossings and ambiguous arrowheads. Prioritise
keeping connectors clear of unrelated boxes and labels, then reduce shared segments and crossings.
When defects remain, compare alternative element declaration orders and row arrangements while
preserving the actual boundaries. Use supported `UpdateLayoutConfig` controls and relationship-label
offsets through `UpdateRelStyle` where the renderer provides them. Do not assume C4 supports
PlantUML's `Lay_*` positioning commands or arbitrary node coordinates.

Choose the clearest rendered arrangement, rather than accepting the first generated layout.
Recheck the exact final embedded source after changes. Do not delete relationships, reverse arrows
or invent boundaries to improve routing. If crossings remain unavoidable or tooling prevents visual
inspection, report the specific limitation instead of claiming that overlap has been eliminated.

## Lifecycle completeness

Identify the stateful object/process, starting conditions, legal transitions, triggers/guards,
terminal behavior, and relevant interruption, retry, cancellation, and recovery paths (distinguishing
prohibited vs unknown transitions). Where records or external requests exist, identify which records
change and which identities correlate observations with original work; check late/repeated
observations and effects left outstanding when another subject closes. Do not infer precedence,
atomicity, or cancellation propagation from diagram layout. Keep separate lifecycles distinct from
immutable outcomes, findings, dispositions, and reason codes. For statechart selection, Mermaid
`stateDiagram-v2` notation, invariant grounding, and omission/verification limits, follow
[shared diagramming](../../../shared/diagramming.md#statecharts-and-mermaid-state-models).

## Authority and proof

A diagram explains an authoritative table/prose contract unless explicitly designated normative
under repository conventions; changing normative meaning follows accepted-baseline rules, and a
model never invents missing governing decisions. Apply
[independent model-coverage inspection](../../../shared/diagramming.md#independent-model-coverage-inspection),
[alignment between related views](#align-related-views), and
[four-layer diagram verification](../../../shared/diagramming.md#four-layer-diagram-verification).
Review remains read-only and Validate remains bounded.
