# Technical contracts

Write for a reader who must understand and implement one coherent concern. Select materially useful views using [model selection](models.md) and place each beside the contract it explains. Headings serve the content. A small interface change can be a short operation description.

## Compose an implementable contract

Apply [useful explanations](../../../shared/principles.md#useful-explanations) and governing terminology. Explain unfamiliar contract concepts and their roles before fields, encodings, or mechanics. Scale detail to consequential behaviour.

- **Inputs, decisions, and provenance.** Connect inputs to the decisions they inform, the responsible component, retained records (and how later steps use them), and resulting outputs. For every derived output or transformation, name the authoritative upstream source field, precedence rule, and missing-input or conflicting-input behaviour. Apply the [upstream return check](../../../shared/principles.md#upstream-changes-and-return-checks) instead of inventing defaults whenever upstream requirements or domain models omit business derivation precedence, `TechState -> BizState` cancel or compensation dispositions, or over-cap and incomplete-result product outcomes.
- **Multi-effect independence and variation axes.** Test multi-effect clauses with a concrete case. Separate effects that can hold or fail independently (for example durability before acknowledgement versus duplicate suppression on retry), while preserving coupled atomic guarantees. Dry-run one structurally dissimilar variation-axis counter-instance when schemas or protocols claim reuse across providers, tenants, formats, or jurisdictions.
- **Normal path before exceptions.** State normal behaviour before exceptions and recovery. Make conditions and rule precedence explicit wherever interpretation could change behaviour.
- **Execution-limit counting.** If an execution limit depends on a count, define what one unit counts, its scope, and when it advances or resets, without inventing undecided limits.
- **Resource budgets and numeric limits.** Do not invent arbitrary limits. Every memory, page, timeout, or concurrency cap must state three things. (1) Its exact component or process scope (never copy a cap from one runtime, such as a PDF parser, onto another, such as a browser). (2) Its measurement or hardware derivation. (3) Whether it is a `hard invariant` or an `uncalibrated provisional default`. Uncalibrated defaults cannot block qualification without measurement. Enforce at most one cap per distinct failure mode instead of stacking redundant gates.
- **Standard vocabularies and complete enums.** Prefer established code sets (HTTP, gRPC, ISO) over bespoke status taxonomies. When you reference a standard enum, either include the full allowed set or state explicitly that the full external standard applies. That stops implementing agents from treating an inline subset as exhaustive.
- **Discriminated unions for stateful and multi-outcome payloads.** Use tagged unions instead of optional-field or boolean-flag bags. Specify `oneOf` with `discriminator` for OpenAPI or JSON Schema wire payloads, a literal discriminant with `@typescript-eslint/switch-exhaustiveness-check` or `never` in TypeScript, and `Literal`-tagged dataclasses or Pydantic `Field(discriminator=...)` with `typing.assert_never` in Python.
- **Synthetic fixtures cannot silently create scope.** A failure observed only in a synthetic test with no real-corpus evidence is an open scope question for the user, never a silent qualification blocker. Report synthetic stress-test results separately from real-data runs.
- **Representative case and alias mapping.** When a design includes a workflow and conceptual model, trace a representative case. Show which component coordinates, which executes, and which conceptual information each step reads or writes. Whenever engineering aliases ("case", "context", "result") or multi-representation boundaries exist, include one compact mapping table relating Domain Concept, Canonical Record or Type, Wire Payload, and Engineering Alias. Never expose raw 1:1 storage rows on wire APIs where context-map information restrictions or independent storage evolution apply.
- **Handoff action separation.** At consequential handoffs, separate permission, execution, interpretation, state writes, and result delivery (a component heading does not assign every action beneath it). Preserve distinctions between observations, interpreted claims, conclusions, real-world subjects, and published records.
- **Examples.** Use examples to resolve material ambiguities (interacting conditions, recovery from retained state). Keep examples, diagrams, and prose aligned. Never let an example silently invent missing contract behaviour.

## Internal Python contracts

Choose representation by how callers consume it. Reuse adequate existing definitions.

- **In-process interfaces.** Use typed signatures and records, with semantics, invariants, and failure behaviour in docstrings or contract prose. Skip JSON Schema when callers exchange Python values in-process.
- **Serialised JSON boundaries.** Use JSON Schema beside concise Markdown for semantics, invariants, and failures (model input and output, subprocess messages, and persisted JSON records). Define the schema with the prose instead of deferring it to implementation. Keep LLM-skill orchestration separate from deterministic CLI packages, and keep authored prose out of structured tool JSON contracts.
- **HTTP interfaces.** Follow [HTTP contract guidance](#http-and-external-contracts).

Give each record structure one canonical owner. State whether schemas derive from types or types derive from schemas. Verify derived forms against that owner, and keep structural constraints in the owner instead of duplicating them in prose. Explain any justified exception.

Statically typed internal contracts in other languages, such as TypeScript, follow the same typed-signature, tagged-union, and canonical-owner principles.

## Establish execution realisation

For consequential execution steps, trace the caller to the real API, command, or process that performs the work. Name inputs, outputs or retained records, completion signal, constraints, and recovery owner. Keep instruction packages, interface adapters, and executable runtimes distinct. A package name or diagram arrow does not prove that a process exists or runs in the target host.

Separate documented capability, local availability, tested integration, and workload suitability. Inspect entry points, manifests, docs, and retained output. Use permitted local checks to resolve consequential uncertainty without introducing unauthorised paid calls, installs, or mutations. Report remaining uncertainty and the smallest permitted check that resolves it.

## Establish scope and obligations

Link material behaviour to governing requirements, domain definitions, ADRs, and architecture. Inspect negative scope as well as positive scope. For every new persisted structure, public or cross-component interface, transition, trust rule, aggregation, compatibility rule, or recovery mechanism, confirm who owns its meaning and whether this design may propose it. Plans cannot invent missing design authority.

Define inputs, outputs, invariants, normal behaviour, and material failure paths precisely enough to implement without new product or architectural decisions. Cover concurrency, idempotency, persistence, recovery, and compatibility where consequential. Never infer production automation from prototypes that relied on human judgment.

Check contracts together across producers and consumers (states, failure codes, and responsibilities). For material ambiguities, include a discriminating example derived from governing sources with the expected disposition. Ensure incomplete results can be represented truthfully. Give each rule one owner. Distinguish what generation enforces, what runtime checks enforce, and what needs human judgment. Treat any downstream transformation that emits replacement records as a new producer.

Preserve inherited verification obligations and assurance levels instead of replacing them with generic "add tests" notes. Schema checks and hand-crafted examples do not prove that a live producer follows the contract. Report untested producer behaviour and unresolved expected results in the handoff.

## Persisted state and schema evolution

Separate **ongoing steady-state compatibility contracts** (owned by the technical design) from **one-off migration execution** (owned by an execution plan and pre-code module and signature sketch).

- **Keep in the design: steady-state compatibility and recovery invariants.**
  - **Compatibility with existing stored records.** State how readers and writers handle prior-version formats that remain supported at runtime. Examples are read-old defaults, runtime-read legacy alias maps, or expand-contract dual-read and dual-write invariants while old and new binaries serve live traffic concurrently.
  - **Mixed-version and crash-recovery safety.** Define how old and new releases behave when both run concurrently against shared storage. Keep steady-state writers idempotent or resumable after partial crashes.
  - **Rollback invariants.** State whether a prior release can safely read newly written records without corruption, or whether a format transition is irreversible and requires a deployment gate. Escalate to an operating-model ADR under [decisions.md](decisions.md) when the gate alters system-wide availability or rollback guarantees.
  - **SQL schema and migration verification (`elinvar`).** When `elinvar` is on `PATH`, optionally verify non-trivial SQL DDL (`CREATE TABLE`, constraints, triggers) or schema diffs under [relational model checks](../../../shared/diagramming.md#relational-model-checks). Run `elinvar import`, `elinvar run <schema.sql>`, `elinvar discover <schema.sql>`, or `elinvar check <schema.sql> --with <promises.als>`. When tables and columns match on both sides, you can run `elinvar diff BASE --migration MIG.sql`. Align compared columns with matching `REFERENCES` where needed, and report `skipped` or `not_compared` rules honestly.
  - **Mixed-version rollout and backfill models.** For optional temporal models of interleaved old and new writers, crash-idempotent backfill, and prior-release rollback readability, see [structural modelling patterns](../../../shared/diagramming.md#structural-modeling-patterns).
- **Keep out of the design: one-off transition mechanics.** Place current-to-target legacy path mappings, retired filename lists, and one-time data harvests in an execution plan or runbook. Also place cutover and rollback checklists, clean-room rebuild gates, and PR or unit landing order there. Never place them in a durable design or sibling amendment.

## HTTP and external contracts

Keep wire behaviour in the established API contract (such as OpenAPI): purpose, authority, request and response shapes, validation, status and error semantics, authorisation boundary, and version and compatibility rules. Use [artifact conventions](../../../shared/artifacts.md) for API family IDs (compatible evolution keeps the family ID).

Without a repository convention, pair `api-contract.md` (rationale, `contract_paths`, and lifecycle metadata under [default front matter](../../../shared/artifacts.md#default-front-matter)) beside `openapi.yaml` or coexisting `openapi-vN.yaml` files. Do not duplicate operations or hand-edit generated OpenAPI specs. Keep availability (`planned`, `active`, `deprecated`, `retired`) separate from acceptance.

For API changes, compare against the accepted baseline and known consumers across meaning, units, errors, authorisation, and wire shape. Classify changes as compatible, breaking, or unestablished, noting uninspected consumers. Keep unauthorised breaks proposed with required migration or versioning decisions. Run available repository validators without installing tools. Syntax validity does not establish compatibility or acceptance.

## Changes and completion

Apply [consistency comparison](../../../shared/principles.md#compare-related-representations) and [artifact lifecycle](../../../shared/artifacts.md). Inspect the combined resulting design, not just the patch. Responsibilities, contracts, models, failures, and verification obligations must form one coherent solution. Assess requirements coverage and design coherence separately.

Trace every changed name, responsibility, owner, host, or interface through current prose, contracts, and diagrams (by relationship as well as name, including unlinked callers). Update permitted artifacts, recheck consistency, and report out-of-scope contradictions to their owner instead of editing them silently.

## Review

Apply these technical-contract checks inside Playbook 1 Step 2 (alongside the six probes) or directly in Playbook 2.

- **Contract parity and ownership.** Verify producer and consumer parity (states, failure codes, and responsibilities) and discriminated unions over flag bags. Also verify canonical schema ownership (Python, JSON, and HTTP), concept-to-alias mapping, and HTTP baseline compatibility classification (`compatible`, `breaking`, or `unestablished`).
- **Multi-effect independence.** Confirm that multi-effect clauses pass the independence and variation-axis checks above while preserving coupled atomic guarantees.
- **Steady-state persistence.** Verify that steady-state compatibility, mixed-version safety, and rollback invariants stay distinct from excluded one-off transition mechanics.
- **Coverage map (Playbook 2 deep audits only).** In standalone Playbook 2 whole-contract coverage audits (not routine Playbook 1 drafts), include a compact grouped table. Map examined clauses and tables to observable guarantees, owners, verification observations, and conclusions.
