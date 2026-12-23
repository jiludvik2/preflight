# Working with an execution lead

This guide connects Preflight (`define-change` and `design-solution`) to your chosen execution lead without adding a second controller or execution plan. Preparation returns descriptions, governing proposals or contracts, and scoped gaps to the active lead.

## One lead, two preparation skills

The controlling session owns implementation planning, progress, scheduling, parallel work, verification, repair, and delivery. Use `define-change` when intended behaviour or domain meaning is unsettled on a bounded product change. Use `design-solution` when architectural or technical contracts need work after baseline feasibility is proven.

Never gate throwaway prototypes on durable contracts. Never invoke both skills automatically. Do not return to document workflows for routine coding, one-off migrations, workspace reorganisations, or caller rewiring already covered by accepted contracts. Execution plans and coding slices must never schedule companion design amendments alongside implementation code. Preflight supplies descriptions, governing content, and scoped gaps. It never supplies a second plan or controller.

Dispatch independent reviewers using an explicit user-requested model if given, or the host's default session model. Plan delegation within actual host capacity. Prioritise required fresh-context reviewers over optional fan-out, and avoid disposable probe agents. If spawning fails, preserve completed work, keep dependent review gates closed, and continue independent work without retrying blindly.

| Capability or skill | Route here for |
| --- | --- |
| `define-change` | Unsettled intended behaviour, product acceptance examples, domain concepts and context maps, or as-built requirement recovery. |
| `design-solution` | Durable component boundaries, ADRs, persisted or wire contracts, and as-built architecture recovery once baseline feasibility exists. |
| Fast pre-code sketching (outside Preflight) | Module, type, and function-signature sketches inside already-settled contracts, plus one-off migration scripts, workspace reorganisations, cutover steps, and downstream caller rewiring paired with an execution plan. |
| Design bakeoffs and adversarial stress tests (outside Preflight) | Multi-candidate comparisons and adversarial stress tests of contested designs or code diffs. |
| Lifecycle state models versus formal verification (outside Preflight) | Single or paired lifecycle state models with reader-facing Mermaid `stateDiagram-v2` charts stay in `define-change` or `design-solution`. Multi-thread concurrency protocols, sequential invariant proofs, or bounded code verification route to separate formal verification tools outside Preflight. |
| Optional `elinvar` CLI | Bounded relational domain or component invariants, vacuity checks, Alloy 6 temporal `--induction`, and SQL schema or migration diffs using `elinvar` when available on `PATH` ([shared diagramming](diagramming.md#relational-model-checks)). |

## Information the lead needs

Keep handoff context in the existing execution record or operation result using source links instead of copied documents.

- **Outcome and next activity.** Parent objective and source, current phase, verified progress, next authorised action, and scoped blockers.
- **Governing sources and status.** Actual paths, revisions, scope, exclusions, and accepted, proposed, or as-built status.
- **Contracts and obligations.** Affected interfaces, required verification obligations (linked to owning contracts), and material dependencies.
- **Domain terminology.** Key scoped terms, definitions, and unsettled wording needed by implementers without this chat ([useful explanations](principles.md#useful-explanations)).
- **Unresolved findings.** Concrete uncertainty, affected work, next action, and what settles each finding ([finding guidance](principles.md#actions-questions-and-scope)).
- **Authority and limits.** Operation, edit, and [acceptance authority](principles.md#meaning-and-authority), plus network, time, cost, and execution restrictions.

For investigations, also carry the decision question, measure definitions, and assumptions linking observations to impact. For downstream impact discovery, inspect locators in the execution record and search affected collections by stable IDs and paths instead of assuming backlinks are complete.

## Check the returned work

- Before you close findings, apply the [upstream request and return check](principles.md#upstream-changes-and-return-checks). Specialist completion alone does not establish implementation readiness.
- Reconcile overlapping or conflicting findings against governing sources. Reuse valid checks for unchanged inputs. Apply [independent challenge](independent-review.md) on Draft and substantive Revise.
- Link material contract obligations (required behaviour, discriminating example, expected proof) in the existing execution brief instead of copying them into a second register or weakening them into generic test items.
- Before you call implementation complete, check results against accepted requirements, domain meanings, design and ADR commitments, and approved dependencies. Encapsulated code choices that satisfy an accepted contract never trigger post-hoc design revisions or amendments. When assessing remaining design work, verify unowned or contradicted contract necessity against accepted designs instead of echoing plan boilerplate. Route unresolved meaning changes through the upstream return check instead of silently renaming concepts or amending specs to match code.

## Continuing work already started

Completing as-built recovery finishes preparation, not the parent implementation goal. When changed meaning or design affects in-flight work, reconcile the existing execution record against code and verification. Keep valid results and flag only invalidated ones. Leave one clear resume point with the next executable action, prerequisites, branch, commit, and PR links, local-only changes, and enclosing objective. Updating progress never accepts a proposed spec or design.
