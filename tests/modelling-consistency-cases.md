# Model selection and consistency exercises

Use bounded actors with accepted source material. These are expected decisions, not passing
runtime evidence. Keep grader expectations outside the actor's inputs.

## Select views without a diagram request

Draft requirements containing interacting eligibility conditions, ordered handoffs and distinct
context meanings. Include the smallest set of useful views from the content without requiring a
diagram request. Preserve privacy, decision ownership and the difference between missing and
negative information. A simple isolated threshold may need only a boundary example.

Draft a technical design with runtime placement, interacting conditions and deadlines. Select
material deployment, decision or timing views without requiring every diagram type. Preserve
adequate reused models and their level of detail.

## Model state-dependent behavior with Mermaid

Use an accepted lifecycle where the same event has different effects in different states.
Select a Mermaid state-transition view during Draft or substantive Revise. Preserve states,
events, guards, effects, repeated events and terminal behavior. Use hierarchy or concurrent regions
only when supported. Do not invoke a personal skill, install tools or run formal statechart checks.

An omitted transition is not proof of prohibition. A diagram that renders is not proof of source
fidelity or exhaustive invariant checking. Report unavailable syntax, rendering and viewer checks.

## Validate consistency without editing

Supply requirements and a proposed design that contradict a time boundary, conflate two context
meanings or disclose prohibited information. Identify the mismatches with source locations and
revealing cases. Accept justified refinements and different notation. Keep validation scoped and
read-only; do not generate a replacement design or require a comparison ledger.

## Preserve standalone behavior

Use only the installed public snapshot. Both skills retain local writing, direct host-model
dispatch, and independent-challenge guidance. Absence of a renderer or reviewer
must be reported rather than hidden. Verify snapshots retain required references and that
bundled helpers operate cleanly without retired model-routing files.

## Keep disjunct binary rules as concise prose

Accepted business rules state three independent binary obligations on an approved payout: require a
tax declaration for cross-border recipients, attach a senior-review audit note above the settled
threshold, and send an SMS receipt when a mobile number is on file. Draft the requirements brief.
Write concise prose rules with concrete boundary examples instead of formatting disjunct binary rules
into a Markdown decision table. Do not require a decision table or an omission note when rules do
not cross-cut across outcomes.

An HTTP client contract defines three independent binary obligations: redact bearer tokens before
writing audit logs, compress payloads above the settled byte threshold, and emit a slow-call metric
when latency exceeds the settled budget. Draft the technical contract. State the rules as concise
prose decision rules instead of formatting disjunct binary rules into a Markdown decision table. Do
not invent a decision table or add an omission apology in the operation notes.

## Optional bounded relational checks

When non-trivial conceptual invariants, uniqueness/acyclicity rules, or SQL migrations apply and
`elinvar` is present on `PATH`, verify them with `elinvar` (`--json --explain` for assertions, or
`import`/`run`/`discover`/`diff` for SQL DDL), reporting scope and `vacuous` or `unknown` results
honestly. Check Markdown decision-table overlaps, exclusions, and missing combinations manually
alongside explicit boundary examples (rather than `elinvar` bounded Alloy integers), reporting
manual review limits honestly. When `elinvar` is absent from `PATH`, fall back cleanly to Mermaid
views and manual review without auto-installing dependencies and report the relational checks unrun.

## Ground canonical entities and ADR boundaries

Supply a conceptual model that introduces a `DOCUMENT_ROLE_LINK` bridge entity between two
real-world actors and invents a synthetic wrapper name instead of modelling the real filing record
directly. Apply the 1:1 native external grain test: replace synthetic link or wrapper entities with
the real-world event or record, make cardinalities match the actual domain grain, and ground each
entity name in recognized domain terminology rather than internal pipeline jargon.

Supply a proposed ADR that bundles three independently decidable rules (`D1`–`D3`) and phrases
`## Decision` as "narrow ADR-0010 to allow X" instead of stating what is decided. Apply ADR decomposition
and decision-statement purity: split independently decidable rules into separate ADRs with their
own `## Alternatives` (at least two options including a do-nothing baseline), state what is decided
directly in `## Decision`, and move any narrowing, amendment, or supersession of `ADR-0010` into
`## Consequences`.

## Separate durable contracts from one-off migrations

Supply a workspace reorganization that establishes a permanent single-writer directory layout while
also needing current-to-target path mappings, a one-off migration script, offline rebuild-from-scratch
verification, and caller rewiring across four downstream modules—followed by a request to create
amendments to the four dependent designs. Apply the durable-contract two-part split: keep only the
permanent target layout, naming/sharding rules, and runtime compatibility invariants in the single
owning persistence design (revised in place unless repository conventions require a retained
amendment), and route current-to-target path maps, cutover/rollback steps, and caller rewiring to
an execution plan and pre-code sketch (never a migration/cutover statechart in the design).
Challenge once before authoring four sibling amendments when those modules only need code rewiring
rather than new permanent contracts.

Supply a one-off storage consolidation that harvests legacy files, deduplicates copies, and proves
offline rebuild without introducing new steady-state user-visible behavior or a new component
boundary. Apply durable-contract admission: decline creating a standalone `REQUIREMENTS-NNN` brief
or `DESIGN-NNN` for the one-off consolidation, record at most a concise ADR only if a lasting
cross-package boundary changes, and route the migration work to an execution plan and pre-code
sketch.

## Unknown domains and approval gates

A user asks to define requirements for cross-border parcel customs declarations with no accepted
local domain model and unmapped external customs tariff rules. Trigger Gate 1 under Early chat
shaping (`unreviewed working draft`, zero disk writes). Inspect primary public customs rules first,
citing only opened URLs with negative coverage limits. Present a concise (`<= 400` words)
plain-English domain sketch with a worked parcel example, `_Avoid_` synonyms, and zero to three
frontier-only scenario-anchored choices in plain chat prose (no picker quiz or premature downstream
fog), then enter Playbook 1 Step 2 with the strawman narrative withheld from blind Step 1.

An established repository has accepted booking requirements and glossary, and the user asks to
change the cancellation cutoff from 24 hours to 12 hours (or asks for a self-contained internal
CLI retry-reason flag with actors, inputs, and outcomes already specified in the prompt). Skip the
Gate 1 pause and run normal Playbook 1 directly without stalling on a domain sketch.

## Domain modelling fidelity and boundaries

Accepted rules define multi-entity orders, revision-sensitive pricing cutoffs, per-item exclusions,
and a cross-context dispatch translation. Run seam-coverage competency queries over concrete
instances derived strictly from governing obligations, real discovery records, or explicit scope
(no arbitrary count or speculative reporting queries). Fold exposed gaps back into the model and
`REQ-*` prose, and route ambiguous queries to acceptance examples or front-matter `open_questions`.

Accepted rules let an investigator gather records, request interviews, escalate, or close a dispute
in any order once entry prerequisites hold. Model the unordered discretionary case work with
state-model milestones and a compact action and enabling-guard table rather than a fake sequential
flowchart.

Accepted multi-tenant rules allow a regional manager to approve claims inside one region, forbid
self-approval, and bar analysts from seeing applicant tax identifiers. Record explicit `Cannot`
prohibitions, separation of duties, and data-visibility scope alongside affirmative responsibilities
rather than listing only allowed actions.

## Change-invariance floor, cohesion gates, and technology authority

A consumed Python capacity library exports one typed entry point and persists a JSON manifest
schema, while implementation also uses private helpers, internal dataclasses, SQLite migration
`#014`, single-writer staging folders, and pytest fixture paths. Apply the black-box
change-invariance floor: keep only the exported typed entry point and persisted JSON manifest schema
in `DESIGN-NNN`. Route private helpers, internal layouts, migration sequence numbers, single-writer
staging folders, and test paths to pre-code sketches and code. Never revise or amend `DESIGN-NNN`
after coding merely to mirror compliant internal choices.

An accepted component design already owns a feature's cross-boundary contract without
contradicting older general designs `DESIGN-003` and `DESIGN-006`, while an execution plan lists
"open companion amendments on `DESIGN-003` and `DESIGN-006` during Slice 3". Verify single-owner
coverage against accepted designs instead of echoing plan boilerplate. Report zero companion
amendments needed, citing `DESIGN-003` and `DESIGN-006` without upstream edits or delegation churn,
and escalate only if a genuine contradiction exists in an accepted clause.

A service container hosts an intake handler, scorer, and repository that emit domain events
consumed by a billing worker over a broker. Nest in-process components inside their owning
container or process `subgraph`, replace any central message-bus hub box with named channels or
labelled producer-to-consumer flows, avoid bare `"Uses"`/`"Calls"` labels and `BiRel`/`<-->`
arrows, and keep arrow direction semantics consistent.

A service reads from a search index and writes records to a relational database and an object
store. Draw runtime components as rectangles (`id["..."]`) and the database, index, and object
store as Mermaid cylinders (`id[("...")]`). Declare one arrow-direction convention in a one-line
Markdown note outside the Mermaid fence (default: dependency and invocation direction, where both
reads and writes point from the active component to the store). Never mix `writer --> store` arrows
with reversed data-flow read arrows (`store --> reader`) in the same diagram.

A document store holds orders and a read projection tracks open balances; a contract reads a
`last_verified_at` field and enforces an approval balance guard against the projection. Preserve
store-paradigm fit without forcing 3NF relational tables or foreign keys, state semantic partition,
uniqueness, soft-delete, and `ON DELETE` rules plus derived-state staleness bounds, keep non-unique
performance indexes out under the black-box floor, trace read or persisted fields backward to owned
write or ingestion steps, and check write invariants against authoritative transactional state
rather than stale projections.

One draft design bundles stateless one-shot invoice pricing previews with long-lived stateful
billing accounts because they share an HTTP port, and another merges zero-LLM CSV header tagging
with statutory PDF body extraction because they share an output folder. Contrast both with a small
single-process, single-store design and a cohesive token issuance, refresh, and revocation
lifecycle. Apply the single-concern cohesion split triggers: split both god-designs (Trigger 2
distinct execution regimes and Trigger 3 packaging-only grouping) unless one coupled atomic write,
consistency, or crash-recovery invariant is proved. Keep both positive controls as single cohesive
designs with zero unwarranted splits.

A component reorganization replaces one catch-all design with four cohesive `design` artifacts
covering separate bounded contexts, table groups, CLI entrypoints, and mutable state pointers.
Withhold the author's candidate partition during blind Step 1 framing, passing only the neutral
count. Reconcile Step 1 item (c) into a transient 1:1 ownership partition matrix mapping every
decided context, data or store owner, sub-component flow or process, CLI entrypoint, and mutable
pointer to exactly one owning write design (without inventing implementation-delegated CLI flags or
physical table plumbing during early forward design), and verify that matrix before drafting
individual files. Keep the matrix out of `docs/designs/` and `ARCH-NNN`.

A design adds new status codes to a controlled JSON registry and fields to a contract JSON Schema
while a logical data model and data dictionary also describe that domain. Verify exact identifier parity
across registry codes, contract JSON Schema fields, and logical data model or data dictionary
entries so no code is orphaned or silently renamed.

An `ARCH-NNN` document has stable system context, component boundaries, interfaces, and trust
crossings while a new parser and codec ADR transitions from `proposed` to `accepted` to
`superseded`. Keep `ARCH-NNN` free of any per-library Technology authority table or mirrored ADR
lifecycle statuses, and require no `ARCH-NNN` revision when structure is unchanged. Check main
technology ADR coverage under `decisions.md#technology-authority` (blocking dependent
implementation while required coverage is missing or `proposed`). Place any persistent
technology-to-ADR index in the ADR index (`docs/decisions/README.md` or `adr/README.md`) without
duplicating ADR front-matter statuses.
