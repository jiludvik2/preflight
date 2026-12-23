<a id="model-requirements"></a>
# Model requirements and domain meaning

Select the smallest set of models driven by covered requirements and domain structure, including settled rules. Requirements own intended outcomes and domain models own business meaning. Technical topology, database schemas, and API contracts belong to `design-solution`.

Explicit scope, technique, and format requests take precedence over defaults. An explicit request to draw a view (such as a context map or business flow) requires an editable diagram, not prose or a table alone. Mentioning a diagram inside quoted source material alone does not request one.

## Choose a technique for the question

Inspect covered behaviour across the stages below, raising the concern that dominates risk or uncertainty. When a trigger applies, include the view or reuse an adequate one. Explain any material omission or substitution in the operation notes (brevity alone does not justify omitting triggered coverage). Select all materially distinct views needed, then remove redundant ones.

| Stage | Material requirements or domain content | Required explanatory coverage |
| --- | --- | --- |
| Stage 1. Macro and time (parallel) | Meaning boundaries, translations, or information restrictions differ across contexts | Context map for semantic boundaries and translations. |
| Stage 1. Macro and time (parallel) | System scope or external interactions need a black-box perimeter | External system context (never substitutes for a context map). |
| Stage 1. Macro and time (parallel) | Event timing or time boundaries determine an outcome | Precise time constraints and a revealing timeline. |
| Stage 2. Micro and roles | Concepts whose identity, meaning, relationships, or cardinalities affect rules | Conceptual domain model with definitions and relevant relationship constraints (never substitute DB tables). |
| Stage 2. Micro and roles | Roles performing activities, supplying information, or making decisions could be confused | Responsibility matrix where role distinctions need it. |
| Stage 3. Behavioural (parallel) | Permitted actions or event effects depend on a permanent domain lifecycle state | [Statechart](#state-transitions) with events, guards, and effects per distinct lifecycle (a status word alone does not trigger one, and one-off migration or rollout checklists belong in execution plans). |
| Stage 3. Behavioural (parallel) | Multiple cross-cutting conditions interact across outcomes where prose rules would hide overlaps, gaps, or precedence | Decision table with explicit inputs, outcomes, and hit policy. Keep independent or disjunct binary rules, single-key dispatch, linear guard ladders, and two or three simple rules as concise prose rules with boundary examples without an omission note. |
| Stage 3. Behavioural (parallel) | Necessary, alternative, or shared results contribute to a larger outcome | Contribution graph with explicit grouping (distinct from execution order). |
| Stage 4. Flow and protocol (parallel) | Business paths, ordering, branches, or handoffs determine an outcome | Outcome-oriented business flowchart including alternative and unsuccessful paths. |
| Stage 4. Flow and protocol (parallel) | Externally observable exchanges, acknowledgements, or ordering constrain participants | Black-box interaction sequence with conditions and responses (no internal components). |
| Stage 5. Fold-back | Triggered models reveal missing states, rule collisions, lost translations, partial-scope qualifiers, or open decisions, or obligations must trace to specific output revisions or observations | Fold updates back into `REQ-*` prose, definitions, and acceptance scenarios. Add a small traceability matrix when traceability is material. |

## Select views and resolve necessary meaning first

Select the smallest set of views that lets the reader understand or decide the stated objective. Let requirement structure drive selection instead of waiting for user prompts or ambiguity. Test coverage with a revealing case covering alternatives, shared results, handoffs, corrections, revision-sensitive uses, or partial-scope changes.

Build only the triggered subset top-to-bottom by stage, running peers within Stages 1, 3, and 4 concurrently. Complete Stage 5 fold-back before you freeze prose.

Before you finalise settled models, check source support with [decision-completeness checks](requirements.md#check-decision-completeness-against-the-objective) or [domain semantic checks](domain-meaning.md#review). Omit details irrelevant to the objective. For unresolved business decisions, follow [findings guidance](../../../shared/principles.md#actions-questions-and-scope) and wait before you publish a settled model for the affected rule. You may show clearly labelled provisional alternatives while you continue independent models.

## Apply the selected techniques

### Context maps

Run [context analysis](domain-meaning.md#contexts-and-relationships) first. Show each context's purpose, meaning scope, local definition links, supplying and consuming roles, dependency direction, translations, information restrictions, lost distinctions, and shared agreements. Distinguish information flow, semantic dependency, and decision ownership with labels or a legend. An explicit request to draw a context map requires a diagram. A context map does not choose software components or deployment, and a C4 system context never substitutes for it.

### Time constraints and timelines

Define reference clocks, timestamp kinds, precision, and cutoffs before you write time-dependent state guards, decision-table columns, or flowchart timeouts. Identify ordered events or states, reference clock or timezone, precision, durations, and inclusive or exclusive boundaries. Separate effective, publication, observation, and retrieval times. Distinguish uncertain date bounds from continuous effects. Test before, at, and after boundaries without inventing precision or thresholds.

### Concepts and relationships

Use UML-style conceptual class notation (or the repository equivalent) with governing terms. Distinguish identity, membership, and association. Name meaningful relationships and cardinalities. Keep concepts independent of storage and preserve actual scope (do not infer whole-subject effects from subsets).

Stress-test the conceptual model over concrete instances using competency queries derived strictly from governing obligations (`REQ-*`, decision inputs, state guards), real discovery records, or explicit scope (never speculative future reporting queries). Scale coverage to model complexity across each load-bearing structural seam, including non-trivial cross-entity cardinalities, temporal or revision-sensitive lookups, member-versus-subset-versus-whole-subject scope, cross-context translations, and variation-axis counter-instances. Treat this as a working check during construction and review rather than a permanent section; fold exposed gaps back into the model and `REQ-*` prose, and route ambiguous queries to acceptance examples or front-matter `open_questions`.

For contribution graphs, separate necessary results from alternatives. Share child nodes only when outcome and criteria match, and distinguish contribution from execution order. For traceability matrices, link obligations to exact output revisions and expose missing or stale links.

### Responsibilities

Use a matrix where roles performing activities, supplying information, or making decisions could be confused. Separate reporting a decision from making it, and supplying evidence from deciding meaning. When authorisation or multi-tenancy is material, state explicit prohibitions (`Cannot` or separation of duties) and data-visibility scope. Do not force RACI or technical ownership without a governing rule.

### State transitions

Name the subject in the title, bound to a single 1:1 canonical entity from the conceptual model. Keep independent dimensions (assessments, conditions, execution controls, and completion codes) and separate subjects in separate lifecycles, using consistent sibling closure-code conventions. Include a distinction as a state only when it changes behaviour or obligations. Use concise state names. Distinguish states ("awaiting evidence"), events ("evidence received"), and activities ("assess eligibility"). Put triggers and guards on transitions, and add a short before-and-after trace table when cross-subject event ordering matters.

### Decisions and coverage

Use a decision table only when multiple cross-cutting conditions interact across outcomes where prose rules would obscure overlaps, gaps, precedence, or unknown-versus-false handling. Keep independent or disjunct binary rules, single-key dispatch, linear guard ladders, and two or three simple rules as concise prose rules with boundary examples instead. When a decision table is warranted, bind input columns to context-permitted fields, evaluation row grain to conceptual entities, and time predicates to settled timeline rules. Factor oversized multi-factor tables into linked sub-decisions (an intermediate output feeding a downstream table) when that clarifies rules. State the decision question, inputs and allowed values, outputs, wildcard meaning, unknown-versus-false distinction, and hit policy. Require intentional business priority (never overlap evasion) for `hit_policy=first`, explicit unmatched-input disposition on non-exhaustive tables, and stated aggregation semantics (`list`, `sum`, `min`, `max`, or `count`) for `hit_policy=collect`. Precede each decision table with a typed `<!-- decision-table: hit_policy=...; inputs=...; outputs=... -->` comment so `check_artifact.py` can check domains, `hit_policy=unique` disjointness, and `hit_policy=first` row reachability on finite `bool` or `enum` inputs. Do not claim executable DMN conformance from a Markdown table.

### Activities

Give each flowchart one clear process question and a consistent level of detail. Bind decision diamonds to owning rule or decision-table outcomes, waiting and action legality to lifecycle states, and handoffs to the responsibility matrix. Name actors, starting conditions, observable end outcomes, explicit decision questions, and guarded branches. Never hide outcome-selecting logic inside a generic "validate" or "process" box. Include supported failure, incomplete, waiting, and retry paths. Loops require a progress condition and exit. Joins state all versus any, and "for each" never implies unspecified concurrency. Name handoffs and next responsible roles. Do not force unordered discretionary knowledge work (such as investigations, claims, or triage) into fake sequential flowcharts. Model that work with [state-transition](#state-transitions) milestones and a compact action and enabling-guard table instead.

## Integrate without duplicating rules

Place each view beside its owning rules or in the owning domain document. State whether a view illustrates prose rules or owns a normative rule. Replace redundant summaries instead of stacking duplicates, and reconcile discrepancies against governing meaning. Before you remove or simplify any view, verify where the question it answered remains covered.

## Verify and report

Apply [shared diagramming](../../../shared/diagramming.md) for independent model-coverage inspection, four-layer diagram verification, `check_mermaid.py`, Mermaid `stateDiagram-v2` state models, and optional `elinvar` checks, together with [consistency comparison](../../../shared/principles.md#compare-related-representations). Describe Mermaid class and flow views as UML-style instead of claiming full UML conformance. Report created or revised views, locations, gaps, performed checks, and unverified limits.
