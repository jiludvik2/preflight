# Artifacts and accepted baselines

Follow the repository's existing locations, identities, front-matter keys, and lifecycle. Do not copy prose boilerplate, echoed front matter, or rollout labels from older documents. Create only the artifacts the requested change needs. A concise answer or one document may suffice. Link to existing authority instead of copying it.

## Purpose and maintenance

Classify every document by purpose.

- **As-built description.** Describes implementation at an identified revision and scope. Reviewing accuracy never approves it as a future constraint.
- **Governing document.** States approved requirements, meanings, or decisions.
- **Proposal.** Contains changes awaiting acceptance.

Descriptions, indexes, evidence records, and embedded diagrams do not require front matter. Never relabel an accepted commitment as descriptive to bypass a change decision. Reuse an existing as-built document when it covers the scope, and keep small observations in non-governing sections.

Keep maintained descriptions distinct from historical snapshots. Update a maintained description's inspected revision and affected observations when implementation changes under existing edit authority. Never overwrite a historical snapshot. Record corrections or newer snapshots separately. Use [evidence guidance](principles.md#proof-proportional-to-the-claim) for coverage and limits.

## Locations and identities

When the repository has no convention, use these defaults.

| Content | Default location and identity |
| --- | --- |
| Durable requirements brief | `docs/requirements/requirements-NNN-<concern>.md`, `REQUIREMENTS-NNN` |
| Domain overview and shared glossary | `docs/domain/README.md`, `docs/domain/glossary.md` |
| Scoped domain meaning and rules | `docs/domain/models/<concern>.md` |
| Cross-model business workflow | `docs/domain/workflows/<business-process>.md` |
| Domain supporting record | `docs/domain/supporting/<record-type>-<scope>.md` |
| Architecture overview and component map | `docs/architecture/architecture-NNN[-<scope>].md`, `ARCH-NNN` |
| Architectural decision | `docs/decisions/adr-NNN-<decision-scope>.md`, `ADR-NNN` |
| Supporting decision assessment, if needed | `docs/decision-support/adr-NNN-<description>.<extension>` |
| Technical design | `docs/designs/design-NNN-<concern>.md`, `DESIGN-NNN` |
| API contract family | `docs/apis/api-NNN-<api-name>/`, `API-NNN` |
| Outcome roadmap | `docs/roadmaps/roadmap-NNN-<scope>.md`, `ROADMAP-NNN` |
| Execution plan or record | The execution lead's established location and convention |

Overviews and glossaries orient readers and link to owners. Scoped domain models own concepts, rules, and examples. Keep requirement-local terms local unless shared usage justifies promotion. Place shared domain views (`context-map.md`, `ecosystem-map.md`) at the domain root or in an existing owning section. Never create empty placeholder files.

Name governing files with lowercase kebab-case concern slugs (except `README.md`). Omit dates, status, revision numbers, and selected solutions so cited paths stay stable. Inspect the collection (including numbered `decision-support` files for ADRs) before you allocate the next unused ID, with one writer per namespace. Keep accepted IDs stable, preserve external IDs, and do not add numeric IDs to domain models.

## Default front matter

Use repository front-matter conventions first. Otherwise, start new governing Markdown documents and retained design amendments with a YAML block between `---` lines. Apply these defaults during authorised substantive revisions where needed. Do not migrate unrelated files or guess missing historical metadata. Descriptions, indexes, evidence records, diagrams, and execution plans are exempt.

### Document types and identities

Every covered document requires `type` and `status`.

| Document | `type` | Additional identity fields |
| --- | --- | --- |
| Requirements brief | `requirements` | `id: REQUIREMENTS-NNN` |
| Governing domain model | `domain-model` | None (identified by stable repository-relative path). |
| Governing business workflow | `domain-workflow` | None (identified by stable repository-relative path). |
| Architecture | `architecture` | `id: ARCH-NNN` |
| Architectural decision | `adr` | `id: ADR-NNN` |
| Technical design | `design` | `id: DESIGN-NNN` |
| API contract companion | `api-contract` | `id: API-NNN`. Also `contract_paths` (nonempty list of repository-relative wire-contract paths). |
| Outcome roadmap | `roadmap` | `id: ROADMAP-NNN` |
| Retained design amendment | `design-amendment` | `id: DESIGN-NNN-AMENDMENT-NNN`. Also `design_id: DESIGN-NNN` and `affected_scopes` (nonempty list). |

Temporary revision drafts keep their governing document's `type` and `id`.

### Fields by lifecycle state

All types except amendments use `proposed`, `accepted`, or `superseded`. Amendments use `proposed`, `rejected`, or `incorporated`.

| Situation | Required fields beyond type and identity | Fields to omit |
| --- | --- | --- |
| Initial proposal (not an amendment) | `status: proposed` (optional `open_questions`, `premises`; `recommended_by` on `adr`) | `revision`, acceptance fields, baseline fields. |
| Proposed substantive revision | `status: proposed`, `based_on_revision`, `based_on_ref` (optional `open_questions`, `premises`) | `revision`, `accepted_on`, `acceptance_ref`. |
| Accepted revisioned document | `status: accepted`, `revision`, `accepted_on`, `acceptance_ref` (optional `premises`) | Baseline fields, `open_questions`. |
| Accepted ADR | `status: accepted`, `accepted_on`, `acceptance_ref` (optional `premises`, `recommended_by`) | `revision`, baseline fields, `open_questions`. |
| Superseded document or ADR | `status: superseded`, plus accepted fields and either `superseded_by` or `supersession_reason` (optional `premises`; `recommended_by` on `adr`) | Baseline fields, `open_questions` (ADRs still have no `revision`). |
| Proposed or rejected amendment | Its `status`, `based_on_revision`, `based_on_ref` (optional `open_questions`) | `revision`, acceptance fields, `incorporated_revision`. |
| Incorporated amendment | `status: incorporated`, baseline fields, `incorporated_revision`, `accepted_on`, `acceptance_ref` | `revision`, `open_questions`. |

Follow these field formats and rules.

- `revision`, `based_on_revision`, and `incorporated_revision` are positive integers. The first accepted `revision` is `1`. An incorporated amendment's `incorporated_revision` must exceed `based_on_revision`.
- `accepted_on` is a quoted ISO date (`"YYYY-MM-DD"`).
- `acceptance_ref` is a nonempty string locating human approval or scoped delegation for the exact content.
- `based_on_ref` is an immutable resolvable reference to the exact accepted baseline (such as a full Git commit SHA, never a moving branch name).
- `supersedes` and `superseded_by` name an ID, repository-relative path, or nonempty list. Use `supersession_reason` when no replacement exists (for superseding ADRs, explain why the prior choice was overturned in the replacing ADR's `## Context`, because `supersession_reason` is valid only on `status: superseded` documents). A replacement ADR requires `supersedes`. Omit `supersedes` for unrelated new decisions.
- `open_questions` is an optional nonempty list of quoted strings on proposed documents and proposed or rejected amendments. Name each unverified assumption or deferred choice, the affected obligation, and the consequence if wrong. Quote items containing colons or special YAML punctuation.
- `premises` is an optional nonempty YAML list of governing document IDs or repository-relative paths allowed on all non-amendment types across `proposed`, `accepted`, and `superseded` statuses (forbidden on `design-amendment`, and `DESIGN-NNN-AMENDMENT-NNN` entries are rejected). Keep `premises` acyclic (keep mutual co-design links in prose references, and keep plain-English environmental constraints in `## Context` or `## References`).
- `recommended_by` is an optional nonempty scalar string allowed on `adr` across `proposed`, `accepted`, and `superseded` statuses (forbidden on other types; quote values containing `: `). It records who nominated or recommended the chosen option (for example `"human"`, `"agent:model"`, or `"unknown"` in historical recovery) and never grants acceptance authority (`acceptance_ref` does). Omit it when unknown.
- Omit inapplicable fields instead of writing nulls or placeholders. Check header fields against both tables and real acceptance evidence before you finish Draft or Revise.

Run [check_artifact.py](check_artifact.py) to check single documents and bundles.

- **Single-document checks.** Validates front matter (including `open_questions` status gating), ADR eight-heading structure, requirement ID uniqueness, and opt-in typed decision tables (`<!-- decision-table: hit_policy=unique|first|collect; inputs=...; outputs=... -->`). Decision-table checks verify header match, declared `bool` or `enum` domains, `hit_policy=unique` disjointness, and `hit_policy=first` row reachability on finite `bool` or `enum` inputs.
- **Extra keys and untyped Markdown.** Pass `--extra-key KEY` (repeatable) to allow named repository-specific front-matter keys while keeping unknown-key typo checks active on other keys, `--allow-extra-keys` to allow any unknown front-matter key, or `--allow-untyped-markdown` for plain Markdown.
- **Bundle checks.** Run `--cross-check` (with optional `--repo-root <dir>`) to check duplicate IDs, supersession symmetry and cycles, `design-amendment` targets and revisions, `premises` (no self-premise, no premise cycles including adjacent `.draft.md` overlays, no `design-amendment` targets, no `proposed` premise on an `accepted` document, and no `superseded` premise on an active document), stale references, and acceptance coverage.

Mechanical checks never prove semantic validity.

### Examples

Replace angle-bracket placeholders with resolvable evidence before use. Replacement ADRs add `supersedes: ADR-NNN` and omit `revision`.

```yaml
---
type: requirements
id: REQUIREMENTS-001
status: proposed
open_questions:
  - "REQ-001-001: confirm threshold effective date before acceptance; wrong date invalidates duty trigger."
---
```

```yaml
---
type: design
id: DESIGN-004
status: accepted
revision: 2
accepted_on: "2026-11-10"
acceptance_ref: "<approval record identifying this exact content>"
---
```

```yaml
---
type: design
id: DESIGN-004
status: proposed
based_on_revision: 2
based_on_ref: "<full commit SHA resolving to the accepted baseline>"
---
```

```yaml
---
type: api-contract
id: API-001
status: proposed
contract_paths:
  - docs/apis/api-001-orders/openapi.yaml
---
```

```yaml
---
type: design-amendment
id: DESIGN-004-AMENDMENT-002
design_id: DESIGN-004
status: incorporated
based_on_revision: 2
based_on_ref: "<full commit SHA resolving to the accepted baseline>"
affected_scopes:
  - Retry recovery
incorporated_revision: 3
accepted_on: "2026-11-10"
acceptance_ref: "<approval record identifying the incorporated change>"
---
```

## References and discovery

Record dependencies in the artifact that relies on them. Do not require upstream documents to catalogue downstream designs, tests, or implementations. Creating downstream work does not trigger upstream revisions unless it challenges an upstream commitment. Preserve the exact accepted baseline revisions used for historical decisions or reviews. Use [handoff guidance](execution-handoff.md#information-the-lead-needs) and stable IDs for discovery without creating a central registry.

## Lifecycle

Follow repository statuses, or use `proposed`, `accepted`, and `superseded` (with the ADR and amendment rules below).

### Record acceptance and editorial corrections

Follow [acceptance authority](principles.md#meaning-and-authority). Initial acceptance records `revision: 1`, `accepted_on`, and `acceptance_ref`. Applying existing approval for the exact content needs no second prompt. Meaning-preserving editorial corrections need no renewed approval and preserve lifecycle metadata. Before you transition a draft from `proposed` to `accepted`, confirm every declared upstream decision premise in `premises` is already `accepted` (if accepting conditionally under a provisional-policy `acceptance_ref`, remove unconfirmed `proposed` upstream docs from `premises` and state the provisional assumption directly), and clear front-matter `open_questions`. If clearing it changes, narrows, or removes any normative clause, model, or acceptance criterion, run Playbook 1 review on the `proposed` draft first. Only when normative content stays unchanged (verified facts confirm the drafted rule, or `acceptance_ref` records explicit provisional-policy acceptance) may the lifecycle fast path remove `open_questions` and accept directly.

### Prepare a substantive revision

Preserve the accepted baseline until authorised acceptance.

1. Use the repository's review mechanism, or create an adjacent non-governing `<stem>.draft.md` without overwriting another pending proposal.
2. Keep the same identity and preserve any existing `supersedes` field.
3. Mark the draft `status: proposed` with `based_on_revision` and an immutable `based_on_ref` (never an accepted `revision`).

If you cannot create a review branch or an adjacent `<stem>.draft.md` file, for example when writes are unauthorised, return the proposed revision in chat instead of overwriting the accepted file.

### Accept a revision

1. Confirm that the baseline is current and that the exact change is authorised. Rebase and recheck stale proposals.
2. Apply accepted content and metadata together. Replace baseline fields, omit `open_questions`, and advance `revision` once.
3. Remove the matching temporary draft after full incorporation unless retention was requested.

For partial acceptance, keep unaccepted changes as a proposal on the updated baseline. On retry, finish the same transition without advancing `revision` again.

### Record supersession and check references

Supersession names `superseded_by` or explains `supersession_reason` while preserving original acceptance fields. Acceptance covers only the identified content, not linked documents. Recheck affected references within edit scope. A changed upstream revision requires an impact assessment, not automatic edits to every citing document. When a superseded document appears in a downstream ADR's `premises`, assess the impact: supersede the downstream ADR if its commitment changes, or update the premise citation only if repository policy treats citation repointing as meaning-preserving (otherwise supersede).

## Artifact-specific exceptions

- **ADRs.** Accepted ADRs are immutable and never carry `revision`. Substantive changes require a new proposed ADR with a new ID and `supersedes: ADR-NNN`. Accept the replacement and mark the old ADR `superseded` together. Retain the old file as history. Close abandoned ADR proposals through the repository's review workflow instead of adding a `rejected` status.
- **Retained design amendments.** Prefer revising an existing `DESIGN-NNN` in place (or in an adjacent `.draft.md` removed on acceptance) unless repository conventions already govern separate amendment files (for example `design-004-z001-amendment-retry-limit.md`, ID `DESIGN-004-AMENDMENT-001`). Every amendment must pass the same unowned or contradicted durable-contract admission test as a new design. Never author companion or mirror amendments for encapsulated component internals, one-off migration steps, caller rewiring, or contracts already governed by an accepted design. When a newer design refines an older general design without contradiction, cite the older design's accepted revision without editing it. When a newer design replaces an older design or transferred sub-scope, supersede the older design or narrow that sub-scope once at design time. Resolve genuine contradictions directly in the owning design or block dependent implementation explicitly instead of promising deferred companion amendments. Review the combined post-incorporation result. On acceptance, fold only the accepted normative change into the design body, advance the design's `revision` once, and mark the amendment `incorporated` in the same change. Verify semantic incorporation. Retained amendments are history, never governing overlays.
- **API families.** Lifecycle metadata lives on the owning source or `api-contract` companion, not in OpenAPI wire-version fields.
