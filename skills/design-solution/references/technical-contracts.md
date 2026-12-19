# Technical contracts

Write for a reader who must understand and implement one coherent concern. Select materially useful views using [model selection](models.md) and place each beside the contract it explains. Headings serve the content; a small interface change can be a short operation description.

## Compose an implementable contract

Apply [governing terminology and reader context](../SKILL.md#establish-scope-and-authority). Explain unfamiliar contract concepts and their roles before fields, encodings, or mechanics. Scale detail to consequential behavior:

- Connect inputs to the decisions they inform, the responsible component, retained records (and how later steps use them), and resulting outputs.
- State normal behavior before exceptions and recovery, making conditions and rule precedence explicit wherever interpretation could change behavior.
- If an execution limit depends on a count, define what one unit counts, its scope, and when it advances or resets, without inventing undecided limits.
- **Resource budgets and numeric limits:** Do not invent arbitrary limits. Every memory, page, timeout, or concurrency cap must state three things: (1) its exact component or process scope (never copy a cap from one runtime, such as a PDF parser, onto another, such as a browser), (2) its measurement or hardware derivation, and (3) whether it is a `hard invariant` or an `uncalibrated provisional default`. Uncalibrated defaults cannot block qualification without measurement. Enforce at most one cap per distinct failure mode instead of stacking redundant gates.
- **Standard vocabularies and complete enums:** Prefer established code sets (HTTP, gRPC, ISO) over bespoke status taxonomies. When referencing a standard enum, either include the full allowed set or state explicitly that the full external standard applies so implementing agents do not treat an inline subset as exhaustive.
- **Discriminated unions for stateful and multi-outcome payloads:** Use tagged unions instead of optional-field or boolean-flag bags. Specify `oneOf` with `discriminator` for OpenAPI or JSON Schema wire payloads, a literal discriminant with `@typescript-eslint/switch-exhaustiveness-check` or `never` in TypeScript, and `Literal`-tagged dataclasses or Pydantic `Field(discriminator=...)` with `typing.assert_never` in Python.
- **Synthetic fixtures cannot silently create scope:** A failure observed only in a synthetic test with no real-corpus evidence is an open scope question for the user, never a silent qualification blocker. Report synthetic stress-test results separately from real-data runs.
- When a design includes a workflow and conceptual model, trace a representative case showing which component coordinates versus executes, which conceptual information each step reads or writes, and how engineering aliases ("case", "context", "result") map to domain concepts.
- At consequential handoffs, separate permission, execution, interpretation, state writes, and result delivery (a component heading does not assign every action beneath it). Preserve distinctions between observations, interpreted claims, conclusions, real-world subjects, and published records.
- Use examples to resolve material ambiguities (interacting conditions, recovery from retained state), keeping examples, diagrams, and prose aligned. Never let an example silently invent missing contract behavior.

## Internal Python contracts

Choose representation by how callers consume it, reusing adequate existing definitions:

- **In-process interfaces:** Use typed signatures and records, with semantics, invariants, and failure behavior in docstrings or contract prose. Skip JSON Schema when callers exchange Python values in-process.
- **Serialized JSON boundaries:** Use JSON Schema beside concise Markdown for semantics, invariants, and failures (model I/O, subprocess messages, persisted JSON records). Define the schema with the prose rather than deferring it to implementation. Keep LLM-skill orchestration separate from deterministic CLI packages, and keep authored prose out of structured tool JSON contracts.
- **HTTP interfaces:** Follow [HTTP contract guidance](#http-and-external-contracts).

Give each record structure one canonical owner (stating whether schemas derive from types or types derive from schemas), verify derived forms against that owner, and keep structural constraints in the owner instead of duplicating them in prose. Explain any justified exception.

Statically typed internal contracts in other languages, such as TypeScript, follow the same typed-signature, tagged-union, and canonical-owner principles.

## Establish execution realization

For consequential execution steps, trace the caller to the real API, command, or process performing the work, naming inputs, outputs or retained records, completion signal, constraints, and recovery owner. Keep instruction packages, interface adapters, and executable runtimes distinct; a package name or diagram arrow does not prove a process exists or runs in the target host.

Separate documented capability, local availability, tested integration, and workload suitability. Inspect entrypoints, manifests, docs, and retained output, and use permitted local checks to resolve consequential uncertainty without introducing unauthorized paid calls, installs, or mutations. Report remaining uncertainty and the smallest permitted check that resolves it.

## Establish scope and obligations

Link material behavior to governing requirements, domain definitions, ADRs, and architecture (inspecting negative scope as well as positive scope). For every new persisted structure, public or cross-component interface, transition, trust rule, aggregation, compatibility rule, or recovery mechanism, confirm who owns its meaning and whether this design may propose it. Plans cannot invent missing design authority.

Define inputs, outputs, invariants, normal behavior, and material failure paths precisely enough to implement without new product or architectural decisions. Cover concurrency, idempotency, persistence, recovery, and compatibility where consequential. Never infer production automation from prototypes that relied on human judgment.

Check contracts together across producers and consumers (states, failure codes, responsibilities). For material ambiguities, include a discriminating example derived from governing sources with expected disposition, ensuring incomplete results can be represented truthfully. Give each rule one owner, distinguish what generation enforces versus runtime checks versus human judgment, and treat any downstream transformation emitting replacement records as a new producer. Preserve inherited verification obligations and assurance levels rather than replacing them with generic "add tests", keeping untested producer reliability explicit in handoff.

## Make contract review coverage inspectable

When reviewing contract completeness or guarantee boundaries, map examined clauses (including tables and unnumbered prose) in the review result to their observable guarantees, owners, verification observations, and conclusions. Group simple clauses while keeping coverage and missing owners visible; valid headings or links do not prove semantic coverage.

Test multi-effect clauses with a concrete case to see whether effects can hold or fail independently (for example durability before acknowledgement versus duplicate suppression on retry), while preserving coupled atomic guarantees. Initial review covers whole-contract scope; revision and correction checks cover changed meaning, affected guarantees, and unresolved findings. ADR rule admission stays in [decision guidance](decisions.md).

## Persisted state and schema evolution

Separate **ongoing steady-state compatibility contracts** (owned by the technical design) from **one-off migration execution** (owned by an execution plan and pre-code module/signature sketch):

- **Keep in the design — steady-state compatibility and recovery invariants:**
  - **Compatibility with existing stored records.** State how readers and writers handle prior-version formats that remain supported at runtime (for example read-old defaults, runtime-read legacy alias maps, or expand-contract dual-read/dual-write invariants while old and new binaries serve live traffic concurrently).
  - **Mixed-version and crash-recovery safety.** Define how old and new releases behave when both run concurrently against shared storage, and keep steady-state writers idempotent or resumable after partial crashes.
  - **Rollback invariants.** State whether a prior release can safely read newly written records without corruption, or whether a format transition is irreversible and requires a deployment gate.
  - **SQL schema and migration verification (`elinvar`).** For non-trivial SQL DDL (`CREATE TABLE`, constraints, triggers) or schema diffs, optionally verify the resulting schema with `elinvar import`, `elinvar run <schema.sql>`, `elinvar discover <schema.sql>`, or `elinvar check <schema.sql> --with <promises.als>` (or `elinvar diff BASE --migration MIG.sql` when tables and columns match on both sides) under [relational model checks](../../../shared/diagramming.md#relational-model-checks) when `elinvar` is on `PATH`, aligning compared columns with matching `REFERENCES` where needed and reporting `skipped` or `not_compared` rules honestly.
  - **Mixed-version rollout and backfill models.** For optional temporal models of interleaved old and new writers, crash-idempotent backfill, and prior-release rollback readability, see [structural modeling patterns](../../../shared/diagramming.md#structural-modeling-patterns).
- **Keep out of the design — one-off transition mechanics:** Place current-to-target legacy path mappings, retired filename lists, one-time data harvests, cutover/rollback checklists, clean-room rebuild gates, and PR or unit landing order in an execution plan or runbook, never in a durable design or sibling amendment.

## HTTP and external contracts

Keep wire behavior in the established API contract (such as OpenAPI): purpose, authority, request and response shapes, validation, status and error semantics, authorization boundary, and version/compatibility rules. Use [artifact conventions](../../../shared/artifacts.md) for API family IDs (compatible evolution keeps the family ID).

Without a repository convention, pair `api-contract.md` (rationale, `contract_paths`, lifecycle metadata per [default front matter](../../../shared/artifacts.md#default-front-matter)) beside `openapi.yaml` or coexisting `openapi-vN.yaml` files without duplicating operations or hand-editing generated OpenAPI specs. Keep availability (`planned`, `active`, `deprecated`, `retired`) separate from acceptance.

For API changes, compare against the accepted baseline and known consumers across meaning, units, errors, authorization, and wire shape. Classify changes as compatible, breaking, or unestablished, noting uninspected consumers. Keep unauthorized breaks proposed with required migration or versioning decisions. Run available repository validators without installing tools, remembering syntax validity does not establish compatibility or acceptance.

## Changes and completion

Apply [revision and comprehension checks](../SKILL.md#draft-or-revise) and [artifact lifecycle](../../../shared/artifacts.md). Inspect the combined resulting design, not just the patch: responsibilities, contracts, models, failures, and verification obligations must form one coherent solution. Assess requirements coverage and design coherence separately.

Trace every changed name, responsibility, owner, host, or interface through current prose, contracts, and diagrams (by relationship as well as name, including unlinked callers). Update permitted artifacts, recheck consistency, and report out-of-scope contradictions to their owner instead of editing them silently.
