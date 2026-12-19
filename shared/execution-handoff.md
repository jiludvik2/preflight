# Working with an execution lead

Connect Preflight preparation to your chosen implementation workflow without adding a second controller or execution plan. Preparation returns descriptions, governing proposals or contracts, and scoped gaps to the active lead.

## One lead, two preparation skills

- The controlling session owns implementation planning, progress, scheduling, parallel work, verification, repair, and delivery.
- Use `define-change` when intended behavior or domain meaning is unsettled, and use `design-solution` when architecture or technical contracts need work after baseline feasibility is proven. Never gate early unproven prototypes on durable contracts, invoke both skills automatically, or return to document workflows for routine coding, one-off migrations, workspace reorganizations, or caller rewiring already covered by accepted contracts.
- Use [Preflight model assignments](model-selection.md) for delegated preparation tasks; other workflows retain their own execution and panel settings.
- Plan delegation within actual host capacity: prioritize required fresh-context reviewers over optional fan-out, avoid disposable probe agents, and if spawning fails, preserve completed work, keep dependent review gates closed, and continue independent work without retrying blindly.

| Capability or skill | Route here for |
| --- | --- |
| `define-change` | Unsettled intended behavior, product acceptance examples, domain concepts and context maps, or as-built requirement recovery. |
| `design-solution` | Durable component boundaries, ADRs, persisted or wire contracts, and as-built architecture recovery once baseline feasibility exists. |
| Fast pre-code sketching (outside Preflight) | Module, type, and function-signature sketches inside already-settled contracts, plus one-off migration scripts, workspace reorganizations, cutover steps, and downstream caller rewiring paired with an execution plan. |
| Design bakeoffs and adversarial stress tests (outside Preflight) | Multi-candidate comparisons and adversarial stress tests of contested designs or code diffs. |
| Lifecycle state models versus formal verification (outside Preflight) | Single or paired lifecycle state models with reader-facing Mermaid `stateDiagram-v2` charts stay in `define-change` or `design-solution`. Multi-thread concurrency protocols, sequential invariant proofs, or bounded code verification beyond Mermaid state models route to separate formal verification tools outside Preflight. |
| Optional `elinvar` CLI | Bounded relational domain or component invariants, vacuity checks, Alloy 6 temporal `--induction`, and SQL schema or migration diffs using `elinvar` when available on `PATH` ([shared diagramming](diagramming.md#relational-model-checks)). |

## Information the lead needs

Keep handoff context in the existing task record or operation result using source links rather than copied documents:

- **Outcome and next activity:** Parent objective and source, current phase, verified progress, next authorized action, and scoped blockers.
- **Governing sources and status:** Actual paths, revisions, scope, exclusions, and accepted, proposed, or as-built status.
- **Contracts and obligations:** Affected interfaces, required verification obligations (linked to owning contracts), and material dependencies.
- **Domain terminology:** Key scoped terms, definitions, and unsettled wording needed by implementers without this chat ([useful explanations](principles.md#useful-explanations)).
- **Unresolved findings:** Concrete uncertainty, affected work, next action, and what settles each finding ([finding guidance](principles.md#actions-questions-and-scope)).
- **Authority and limits:** Operation, edit, and [acceptance authority](principles.md#meaning-and-authority), plus network, time, cost, and execution restrictions.

For investigations, also carry the decision question, measure definitions, and assumptions linking observations to impact. For downstream impact discovery, inspect locators in the execution record and search affected collections by stable IDs and paths instead of assuming backlinks are complete.

## Check the returned work

- Apply the [upstream request and return check](principles.md#upstream-changes-and-return-checks) before closing findings. Specialist completion alone does not establish implementation readiness.
- Reconcile overlapping or conflicting findings against governing sources, reuse valid checks for unchanged inputs, and apply [independent challenge](independent-review.md) on Draft and substantive Revise.
- Link material contract obligations (required behavior, discriminating example, expected proof) in the existing execution brief rather than copying them into a second register or weakening them into generic test items.
- Before calling implementation complete, check results against accepted requirements, domain meanings, design and ADR commitments, and approved dependencies. Route unresolved meaning changes through the upstream return check instead of silently renaming concepts or amending specs to match code.

## Continuing work already started

Completing as-built recovery finishes preparation, not the parent implementation goal. When changed meaning or design affects in-flight work, reconcile the existing execution record against code and verification, keeping valid results and flagging only invalidated ones. Leave one clear resume point (next executable action, prerequisites, branch, commit or PR links, local-only changes, and enclosing objective). Updating progress never accepts a proposed spec or design.

## Example handoff

> Pass this accepted design and its governing requirements to the existing implementation lead. Carry the domain meanings, unresolved questions, and proof obligations into the existing task record.
