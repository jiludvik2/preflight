# Artifacts and accepted baselines

Follow the repository's existing locations, identities, front-matter keys, and lifecycle without copying prose boilerplate, echoed front matter, or rollout labels from older documents. Create only the artifacts the requested change needs; a concise answer or one document may suffice. Link existing authority instead of copying it.

## Purpose and maintenance

Classify every document by purpose:

- **As-built description:** describes implementation at an identified revision and scope. Reviewing accuracy never approves it as a future constraint.
- **Governing document:** states approved requirements, meanings, or decisions.
- **Proposal:** contains changes awaiting acceptance.

Descriptions, indexes, evidence records, and embedded diagrams do not require front matter. Never relabel an accepted commitment as descriptive to bypass a change decision. Reuse an existing as-built document when it covers the scope, keeping small observations in non-governing sections.

Distinguish a maintained description (update its inspected revision and affected observations when implementation changes under existing edit authority) from a historical snapshot (never overwrite it; record corrections or newer snapshots separately). Use [evidence guidance](principles.md#proof-proportional-to-the-claim) for coverage and limits.

## Locations and identities

When the repository has no convention, use these defaults:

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

Overviews and glossaries orient readers and link to owners; scoped domain models own concepts, rules, and examples. Keep requirement-local terms local unless shared usage justifies promotion. Place shared domain views (`context-map.md`, `ecosystem-map.md`) at the domain root or in an existing owning section; never create empty placeholder files.

Name governing files with lowercase kebab-case concern slugs (except `README.md`), omitting dates, status, revision numbers, and selected solutions so cited paths stay stable. Allocate the next unused ID after inspecting the collection (including numbered `decision-support` files for ADRs) with one writer per namespace. Keep accepted IDs stable, preserve external IDs, and do not add numeric IDs to domain models.

## Default front matter

Use repository front-matter conventions first. Otherwise start new governing Markdown documents and retained design amendments with a YAML block between `---` lines. Apply these defaults during authorized substantive revisions where needed without migrating unrelated files or guessing missing historical metadata. Descriptions, indexes, evidence records, diagrams, and execution plans are exempt.

### Document types and identities

Every covered document requires `type` and `status`:

| Document | `type` | Additional identity fields |
| --- | --- | --- |
| Requirements brief | `requirements` | `id: REQUIREMENTS-NNN` |
| Governing domain model | `domain-model` | None (identified by stable repository-relative path). |
| Governing business workflow | `domain-workflow` | None (identified by stable repository-relative path). |
| Architecture | `architecture` | `id: ARCH-NNN` |
| Architectural decision | `adr` | `id: ADR-NNN` |
| Technical design | `design` | `id: DESIGN-NNN` |
| API contract companion | `api-contract` | `id: API-NNN`; `contract_paths` (nonempty list of repo-relative wire-contract paths). |
| Outcome roadmap | `roadmap` | `id: ROADMAP-NNN` |
| Retained design amendment | `design-amendment` | `id: DESIGN-NNN-AMENDMENT-NNN`; `design_id: DESIGN-NNN`; `affected_scopes` (nonempty list). |

Temporary revision drafts keep their governing document's `type` and `id`.

### Fields by lifecycle state

All types except amendments use `proposed`, `accepted`, or `superseded`. Amendments use `proposed`, `rejected`, or `incorporated`.

| Situation | Required fields beyond type and identity | Fields to omit |
| --- | --- | --- |
| Initial proposal (not an amendment) | `status: proposed` | `revision`, acceptance fields, baseline fields. |
| Proposed substantive revision | `status: proposed`, `based_on_revision`, `based_on_ref` | `revision`, `accepted_on`, `acceptance_ref`. |
| Accepted revisioned document | `status: accepted`, `revision`, `accepted_on`, `acceptance_ref` | Baseline fields. |
| Accepted ADR | `status: accepted`, `accepted_on`, `acceptance_ref` | `revision`, baseline fields. |
| Superseded document or ADR | `status: superseded`; keep accepted fields; `superseded_by` or `supersession_reason` | Baseline fields (ADRs still have no `revision`). |
| Proposed or rejected amendment | Its `status`, `based_on_revision`, `based_on_ref` | `revision`, acceptance fields, `incorporated_revision`. |
| Incorporated amendment | `status: incorporated`, keep baseline fields, add `incorporated_revision`, `accepted_on`, `acceptance_ref` | `revision`. |

Field formats and rules:

- `revision`, `based_on_revision`, and `incorporated_revision` are positive integers. First accepted `revision` is `1`. An incorporated amendment's `incorporated_revision` must exceed `based_on_revision`.
- `accepted_on` is a quoted ISO date (`"YYYY-MM-DD"`).
- `acceptance_ref` is a nonempty string locating human approval or scoped delegation for the exact content.
- `based_on_ref` is an immutable resolvable reference to the exact accepted baseline (such as a full Git commit SHA, never a moving branch name).
- `supersedes` and `superseded_by` name an ID, repo-relative path, or nonempty list. Use `supersession_reason` when no replacement exists. A replacement ADR requires `supersedes`; omit it for unrelated new decisions.
- Omit inapplicable fields instead of writing nulls or placeholders. Check header fields against both tables and real acceptance evidence before finishing Draft or Revise.

Run [check_artifact.py](check_artifact.py) to check frontmatter, ADR headings and body purity/atomicity (`--strict-historical` checks accepted docs too), requirement IDs, unlinked prose shorthand, one-off migration or execution-plan headings, transient delivery IDs (`PLAN-*`, `PR #N`, `Sprint N`, dotted `Unit`/`Slice` IDs), unapproved placeholder labels (`--glossary <file>` or `<!-- preflight:approved-terms ...; source=... -->` allow governed terms), and typed decision tables (`<!-- decision-table: hit_policy=unique|first|collect; inputs=...; outputs=... -->`). Pass `--allow-extra-keys` for extra frontmatter fields or `--allow-untyped-markdown` for plain Markdown. Run `--cross-check [--repo-root <dir>]` across bundles to check duplicate IDs, supersession, stale links, acceptance coverage, and cross-doc approved terms. Mechanical checks never prove semantic validity.

### Examples

Replace angle-bracket placeholders with resolvable evidence before use (replacement ADRs add `supersedes: ADR-NNN` and omit `revision`):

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

Record dependencies in the artifact that relies on them. Do not require upstream documents to catalogue downstream designs, tests, or implementations; creating downstream work does not trigger upstream revisions unless it challenges an upstream commitment. Preserve the exact accepted baseline revisions used for historical decisions or reviews. Use [handoff guidance](execution-handoff.md#information-the-lead-needs) and stable IDs for discovery without creating a central registry.

## Lifecycle

Follow repository statuses, or use `proposed`, `accepted`, and `superseded` (with the ADR and amendment rules below).

### Record acceptance and editorial corrections

Follow [acceptance authority](principles.md#meaning-and-authority). Initial acceptance records `revision: 1`, `accepted_on`, and `acceptance_ref`. Applying existing approval for the exact content needs no second prompt. Meaning-preserving editorial corrections need no renewed approval and preserve lifecycle metadata.

### Prepare a substantive revision

Preserve the accepted baseline until authorized acceptance:

1. Use the repository's review mechanism, or create an adjacent non-governing `<stem>.draft.md` without overwriting another pending proposal.
2. Keep the same identity.
3. Mark the draft `status: proposed` with `based_on_revision` and an immutable `based_on_ref` (never an accepted `revision`).

If the baseline cannot be preserved, continue proposal work without overwriting accepted authority.

### Accept a revision

1. Confirm the baseline is current and the exact change is authorized. Rebase and recheck stale proposals.
2. Apply accepted content and metadata together, replacing baseline fields and advancing `revision` once.
3. Remove the matching temporary draft after full incorporation unless retention was requested.

For partial acceptance, keep unaccepted changes as a proposal on the updated baseline. On retry, finish the same transition without advancing `revision` again.

### Record supersession and check references

Supersession names `superseded_by` or explains `supersession_reason` while preserving original acceptance fields. Acceptance covers only the identified content, not linked documents. Recheck affected references within edit scope; a changed upstream revision requires an impact assessment, not automatic edits to every citing document.

## Artifact-specific exceptions

- **ADRs:** Accepted ADRs are immutable and never carry `revision`. Substantive changes require a new proposed ADR with a new ID and `supersedes: ADR-NNN`. Accept the replacement and mark the old ADR `superseded` together, retaining the old file as history. Close abandoned ADR proposals through the repository's review workflow rather than adding a `rejected` status.
- **Retained design amendments:** Prefer revising an existing `DESIGN-NNN` in place (or via an adjacent `.draft.md` removed on acceptance) unless repository conventions already govern separate amendment files (for example `design-004-z001-amendment-retry-limit.md`, ID `DESIGN-004-AMENDMENT-001`). Every amendment must pass the same distinct-permanent-contract admission test as a new design—never create sibling amendments for one-off migration steps or caller rewiring already governed by another design. Review the combined post-incorporation result. On acceptance, fold only the accepted normative change into the design body, advance the design's `revision` once, mark the amendment `incorporated` in the same change, and verify semantic incorporation. Retained amendments are history, never governing overlays.
- **API families:** Lifecycle metadata lives on the owning source or `api-contract` companion, not in OpenAPI wire-version fields.
