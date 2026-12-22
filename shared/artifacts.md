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
| Initial proposal (not an amendment) | `status: proposed` | `revision`, acceptance fields, baseline fields. |
| Proposed substantive revision | `status: proposed`, `based_on_revision`, `based_on_ref` | `revision`, `accepted_on`, `acceptance_ref`. |
| Accepted revisioned document | `status: accepted`, `revision`, `accepted_on`, `acceptance_ref` | Baseline fields. |
| Accepted ADR | `status: accepted`, `accepted_on`, `acceptance_ref` | `revision`, baseline fields. |
| Superseded document or ADR | `status: superseded`, plus accepted fields and either `superseded_by` or `supersession_reason` | Baseline fields (ADRs still have no `revision`). |
| Proposed or rejected amendment | Its `status`, `based_on_revision`, `based_on_ref` | `revision`, acceptance fields, `incorporated_revision`. |
| Incorporated amendment | `status: incorporated`, baseline fields, `incorporated_revision`, `accepted_on`, `acceptance_ref` | `revision`. |

Follow these field formats and rules.

- `revision`, `based_on_revision`, and `incorporated_revision` are positive integers. The first accepted `revision` is `1`. An incorporated amendment's `incorporated_revision` must exceed `based_on_revision`.
- `accepted_on` is a quoted ISO date (`"YYYY-MM-DD"`).
- `acceptance_ref` is a nonempty string locating human approval or scoped delegation for the exact content.
- `based_on_ref` is an immutable resolvable reference to the exact accepted baseline (such as a full Git commit SHA, never a moving branch name).
- `supersedes` and `superseded_by` name an ID, repository-relative path, or nonempty list. Use `supersession_reason` when no replacement exists. A replacement ADR requires `supersedes`. Omit `supersedes` for unrelated new decisions.
- Omit inapplicable fields instead of writing nulls or placeholders. Check header fields against both tables and real acceptance evidence before you finish Draft or Revise.

Run [check_artifact.py](check_artifact.py) to check single documents and bundles.

- **Single-document checks.** Validates front matter, ADR headings, ADR body purity and atomicity (`--strict-historical` checks accepted documents too), and requirement IDs. Also validates one-off migration or execution-plan headings, transient delivery IDs (`PLAN-*`, `PR #N`, `Sprint N`, dotted `Unit` or `Slice` IDs), unapproved placeholder labels, and typed decision tables (`<!-- decision-table: hit_policy=unique|first|collect; inputs=...; outputs=... -->`).
- **Governed term exemptions.** Pass `--glossary <file>` or add `<!-- preflight:approved-terms ...; source=... -->` to allow governed terms.
- **Extra keys and untyped Markdown.** Pass `--allow-extra-keys` for extra front-matter fields or `--allow-untyped-markdown` for plain Markdown.
- **Bundle checks.** Run `--cross-check` (with optional `--repo-root <dir>`) to check duplicate IDs, supersession symmetry and cycles, `design-amendment` targets and revisions, stale links, acceptance coverage, and cross-document approved terms.

Mechanical checks never prove semantic validity.

### Examples

Replace angle-bracket placeholders with resolvable evidence before use. Replacement ADRs add `supersedes: ADR-NNN` and omit `revision`.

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

Follow [acceptance authority](principles.md#meaning-and-authority). Initial acceptance records `revision: 1`, `accepted_on`, and `acceptance_ref`. Applying existing approval for the exact content needs no second prompt. Meaning-preserving editorial corrections need no renewed approval and preserve lifecycle metadata.

### Prepare a substantive revision

Preserve the accepted baseline until authorised acceptance.

1. Use the repository's review mechanism, or create an adjacent non-governing `<stem>.draft.md` without overwriting another pending proposal.
2. Keep the same identity and preserve any existing `supersedes` field.
3. Mark the draft `status: proposed` with `based_on_revision` and an immutable `based_on_ref` (never an accepted `revision`).

If you cannot create a review branch or an adjacent `<stem>.draft.md` file, for example when writes are unauthorised, return the proposed revision in chat instead of overwriting the accepted file.

### Accept a revision

1. Confirm that the baseline is current and that the exact change is authorised. Rebase and recheck stale proposals.
2. Apply accepted content and metadata together. Replace baseline fields and advance `revision` once.
3. Remove the matching temporary draft after full incorporation unless retention was requested.

For partial acceptance, keep unaccepted changes as a proposal on the updated baseline. On retry, finish the same transition without advancing `revision` again.

### Record supersession and check references

Supersession names `superseded_by` or explains `supersession_reason` while preserving original acceptance fields. Acceptance covers only the identified content, not linked documents. Recheck affected references within edit scope. A changed upstream revision requires an impact assessment, not automatic edits to every citing document.

## Artifact-specific exceptions

- **ADRs.** Accepted ADRs are immutable and never carry `revision`. Substantive changes require a new proposed ADR with a new ID and `supersedes: ADR-NNN`. Accept the replacement and mark the old ADR `superseded` together. Retain the old file as history. Close abandoned ADR proposals through the repository's review workflow instead of adding a `rejected` status.
- **Retained design amendments.** Prefer revising an existing `DESIGN-NNN` in place (or in an adjacent `.draft.md` removed on acceptance) unless repository conventions already govern separate amendment files (for example `design-004-z001-amendment-retry-limit.md`, ID `DESIGN-004-AMENDMENT-001`). Every amendment must pass the same distinct-permanent-contract admission test as a new design. Never create sibling amendments for one-off migration steps or caller rewiring already governed by another design. Review the combined post-incorporation result. On acceptance, fold only the accepted normative change into the design body, advance the design's `revision` once, and mark the amendment `incorporated` in the same change. Verify semantic incorporation. Retained amendments are history, never governing overlays.
- **API families.** Lifecycle metadata lives on the owning source or `api-contract` companion, not in OpenAPI wire-version fields.
