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
also needing current-to-target path mappings, a one-off migration script, clean-room rebuild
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
