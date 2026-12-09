<a id="model-requirements"></a>
# Model requirements and domain meaning

Select and include useful models during Draft and substantive Revise based on the covered requirements and domain structure, including settled rules. During Review and Validate, assess model adequacy read-only. Requirements own intended outcomes and domain models own business meaning; technical topology, database schemas, and API contracts belong to `design-solution`.

## Interpret the request

Infer subject, objective, scope, and operation from ordinary language:

| Request | Action |
| --- | --- |
| "Draft or substantively revise these requirements." | Select and include views explaining covered paths, decisions, lifecycles, concepts, timing, or context relationships. |
| "Model these requirements throughout." | Add useful views across the document and replace overlapping notation where appropriate. |
| "Model the outcome rules." | Select techniques for that concern only. |
| "Draw the context map for these domain models." | Supply a diagram of the relevant meaning boundaries and relationships. |
| "Suggest where context mapping would help." | Recommend views without creating a map. |
| "Draw the business flow, including unsuccessful outcomes." | Supply an activity diagram rather than prose or a table alone. |
| "Suggest where modelling would help." | Recommend views and locations without generating or inserting them. |
| "Review the models against the requirements." | Assess meaning, omissions, and consistency read-only. |
| "Validate the decision table for overlapping rules." | Check that named property and direct consequences read-only. |
| "Update the models for these changes." | Revise affected views and check immediate dependencies. |

Explicit technique or format requests take precedence over defaults. Mentioning a diagram inside quoted source material alone does not request one.

## Choose a technique for the question

Inspect covered behavior in the priority order below, raising the concern that dominates risk or uncertainty. When a trigger applies, include the view or reuse an adequate one; explain any material omission or substitution in the operation notes (brevity alone does not justify omitting triggered coverage). Select all materially distinct views needed, then remove redundant ones.

| Priority | Material requirements or domain content | Required explanatory coverage |
| --- | --- | --- |
| 1 | Concepts whose identity, meaning, relationships, or cardinalities affect rules | Conceptual domain model with definitions and relevant relationship constraints (never substitute DB tables). |
| 2 | Permitted actions or event effects depend on lifecycle state | [Statechart](#state-transitions) in Mermaid `stateDiagram-v2` (or transition table when no diagram is selected) with events, guards, and effects per distinct lifecycle (a status word alone does not trigger one). |
| 3 | Combinations of conditions determine permitted or required outcomes | Decision table with explicit inputs, outcomes, and hit policy (a simple isolated rule can use a boundary example). |
| 4 | Scope, external responsibilities, information restrictions, or meanings differ across boundaries | System context for external boundary; context map for meaning boundaries and translations; responsibility matrix where role distinctions need it. |
| 5 | Business paths, ordering, branches, or handoffs determine an outcome | Outcome-oriented business flowchart including alternative and unsuccessful paths. |
| 6 | Externally observable exchanges, acknowledgements, or ordering constrain participants | Black-box interaction sequence with conditions and responses (no internal components). |
| Supporting | Event timing or time boundaries determine an outcome | Precise time constraints and a revealing timeline. |
| Supporting | Necessary, alternative, or shared results contribute to a larger outcome | Contribution graph with explicit grouping (distinct from execution order). |
| Supporting | Obligations must be traced into specific output revisions or observations | Small traceability matrix when material to the requested understanding. |

## Select views and resolve necessary meaning first

Select the smallest set of views that lets the reader understand or decide the stated objective, driven by requirement structure rather than waiting for user prompts or ambiguity. Test coverage with a revealing case covering alternatives, shared results, handoffs, corrections, revision-sensitive uses, or partial-scope changes.

Before creating models, check source support via [decision-completeness checks](requirements.md#check-decision-completeness-against-the-objective) or [domain semantic checks](domain-meaning.md#review) (using the `domain` activity in [model routing](../../../shared/model-selection.md) when delegating domain judgment). Omit details irrelevant to the objective. For unresolved business decisions, follow [findings guidance](../../../shared/principles.md#actions-questions-and-scope) and wait before publishing a settled model for the affected rule; you may show clearly labeled provisional alternatives while continuing independent models.

## Apply the selected techniques

### Context maps

Run [context analysis](domain-meaning.md#contexts-and-relationships) first. Show each context's purpose, meaning scope, links to local definitions, supplying/consuming roles, dependency direction, translations, information restrictions, lost distinctions, and shared agreements. Distinguish information flow, semantic dependency, and decision ownership with labels or a legend. An explicit request to draw a context map requires a diagram. A context map does not choose software components or deployment, and a C4 system context never substitutes for it. If drawn as a Mermaid flowchart, check mediation and acyclicity with [check_mermaid.py](../../../shared/check_mermaid.py) (`--must-mediate`, `--acyclic`), and use [structural modeling patterns](../../../shared/diagramming.md#structural-modeling-patterns) for optional `elinvar` translation-sufficiency checks.

### Concepts and relationships

Use UML-style conceptual class notation (or repo equivalent) with governing terms. Distinguish identity, membership, and association; name meaningful relationships and cardinalities; keep concepts independent of storage and preserve actual scope (do not infer whole-subject effects from subsets). When cross-entity rules, uniqueness, acyclicity, or cardinality invariants are non-trivial, optionally verify them with `elinvar` under [relational and numeric model checks](../../../shared/diagramming.md#relational-and-numeric-model-checks).

For contribution graphs, separate necessary results from alternatives, share child nodes only when outcome and criteria match, and distinguish contribution from execution order. For traceability matrices, link obligations to exact output revisions and expose missing or stale links.

### Activities

Give each flowchart one clear process question and a consistent level of detail. Name actors, starting conditions, observable end outcomes, explicit decision questions, and guarded branches (never hide outcome-selecting logic inside a generic "validate" or "process" box). Include supported failure, incomplete, waiting, and retry paths (loops require a progress condition and exit; joins state all vs. any; "for each" never implies unspecified concurrency). Name handoffs and next responsible roles. Run [check_mermaid.py](../../../shared/check_mermaid.py) on Mermaid flowcharts to catch `trap_cycle`, `unreachable_cycle`, `diamond_underbranched`, `diamond_unlabeled_edge`, `isolated_node`, and `xor_to_and_join`, plus `--must-mediate` where required.

### State transitions

Name the subject in the title and keep independent dimensions (assessments, conditions, execution controls, completion codes) and separate subjects in separate lifecycles. Include a distinction as a state only when it changes behavior or obligations. Use concise state names and distinguish states ("awaiting evidence"), events ("evidence received"), and activities ("assess eligibility"). Put triggers and guards on transitions, and add a short before/after trace table distinguishing observations from domain facts and leaving unsupported precedence unresolved when cross-subject event ordering matters.

Follow [shared diagramming](../../../shared/diagramming.md#statecharts-and-mermaid-state-models) for Mermaid `stateDiagram-v2` state models, invariants, and checking limits (no formal model checking). Run [check_mermaid.py](../../../shared/check_mermaid.py) on Mermaid `stateDiagram-v2` blocks for per-region reachability, terminal paths, ambiguous transitions, and `--must-mediate`.

### Decisions and coverage

State the decision question, inputs and allowed values, outputs, wildcard meaning, unknown-vs-false distinction, and hit policy (for example Unique, without inventing precedence from row order). Check reachable overlaps, uncovered combinations, boundaries, and exclusions (an example per row never proves overlap or gap coverage). For Markdown decision tables, run [check_decision_table.py](../../../shared/check_decision_table.py) per [deterministic checks](../../../shared/diagramming.md#deterministic-decision-table-and-mermaid-checks) before or alongside hand-written `.smt2` rules when `z3` is on `PATH`, or pass `--emit-smt2` when `z3` is absent, and use `z3 -smt2` under [relational and numeric model checks](../../../shared/diagramming.md#relational-and-numeric-model-checks) for non-trivial numeric thresholds. Do not claim executable DMN conformance from a Markdown table.

### Time constraints and timelines

Identify ordered events or states, reference clock or timezone, precision, durations, and inclusive or exclusive boundaries. Separate effective, publication, observation, and retrieval times, and distinguish uncertain date bounds from continuous effects. Test before, at, and after boundaries without inventing precision or thresholds.

### Responsibilities

Use a matrix where roles performing activities, supplying information, or making decisions could be confused. Separate reporting a decision from making it, and supplying evidence from deciding meaning. Do not force RACI or technical ownership without a governing rule.

## Integrate without duplicating rules

Place each view beside its owning rules or in the owning domain document. State whether a view illustrates prose rules or owns a normative rule. Replace redundant summaries rather than stacking duplicates, and reconcile discrepancies against governing meaning. Before removing or simplifying any view, verify where the question it answered remains covered.

## Verify and report

Run [independent model-coverage inspection](../../../shared/diagramming.md#independent-model-coverage-inspection), [consistency comparison](../../../shared/principles.md#compare-related-representations) across concepts, guards, flows, lifecycles, and contexts, and [four-layer diagram verification](../../../shared/diagramming.md#four-layer-diagram-verification) (describe Mermaid class/flow views as UML-style rather than full UML conformance). Also run [deterministic decision-table and Mermaid checks](../../../shared/diagramming.md#deterministic-decision-table-and-mermaid-checks) (`check_decision_table.py`, `check_mermaid.py`), plus optional [Elinvar or Z3 checks](../../../shared/diagramming.md#relational-and-numeric-model-checks) and [structural modeling patterns](../../../shared/diagramming.md#structural-modeling-patterns) when applicable and on `PATH`. Report created or revised views, locations, gaps, performed checks, and unverified limits.
