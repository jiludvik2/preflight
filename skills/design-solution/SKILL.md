---
name: design-solution
description: Recover, establish or assess architecture and technical contracts, including component boundaries, ADRs, technical designs, API contracts and useful technical models. Use for documenting an existing implementation, a bounded solution or its review. Not for free-form exploration, routine code structure, execution planning or implementation.
---

# Design solution

Explain how intended behavior will be delivered with clear boundaries, contracts, and proof using
the fewest useful artifacts. *(When installed as a symlink under `~/.agents/skills/`, resolve
`../../shared/` links relative to this skill's realpath, not the symlink directory.)*

Read [working principles](../../shared/principles.md) on every invocation (including its local
[writing guidance](../../shared/writing.md)). Read [artifact conventions](../../shared/artifacts.md)
(including [default front matter](../../shared/artifacts.md#default-front-matter) and retained
design amendments) before creating or revising durable governing docs, and
[model assignments](../../shared/model-selection.md) when selecting a Preflight model. For a new
governing Draft or substantive Revise (excluding meaning-preserving edits and small scoped
clarifications), read and start [independent challenge](../../shared/independent-review.md) before
authoring so the reviewer frames from sources first; Review and Validate never recursively delegate.

## Approach

### Establish scope and authority

Inspect governing requirements, domain glossary/meanings, ADRs, designs, protocols, and code—
preserving governing terminology and keeping as-built descriptions distinct from governing
contracts and proposals. Report missing domain decisions or term conflicts instead of inventing
them; independent design work may continue. Reuse settled contracts when adequate rather than
amending them to mirror an experiment, and keep experimental rules/sketches distinct from accepted
authority until explicitly approved. Write for humans and implementing agents who lack this
conversation, using [concept explanations](../../shared/principles.md#useful-explanations) before
schemas or algorithms.

### Select only the relevant guidance

Separate architectural choices from technical realization and read only needed references:

- [Architecture](references/architecture.md) — component boundaries, interfaces, main technology
  choices, and required system context diagram on created/revised architecture docs.
- [Decisions](references/decisions.md) — ADR admission test, authoring, substantive revision, and
  verification obligations.
- [Technical contracts](references/technical-contracts.md) — technical designs, protocols, HTTP
  contracts, and [internal Python contract defaults](references/technical-contracts.md#internal-python-contracts).
- [Models](references/models.md) — select the smallest set of materially useful technical views on
  Draft/substantive Revise (a small interface may need only signatures, semantics, and an example;
  Review/Validate assess model gaps read-only).
- [Artifact conventions](../../shared/artifacts.md) — revisions, supersession, and retained design
  amendments.
- [Execution handoff](../../shared/execution-handoff.md) — when handing work to an execution lead
  or changing in-flight work.
- [Investigation guidance](../../shared/principles.md#investigate-disputed-premises) — for
  consequential disputed factual premises.

### Develop in focused rounds

Develop responsibilities, contracts, and selected models together starting with a coherent
end-to-end account before elaborating every schema; test whether local contracts could pass while
the required outcome still fails. Refine only for concrete defects, new evidence, or user input
(interactive: invite early feedback on consequential boundaries; autonomous: continue authorized
design, blocking only work dependent on undelegated choices). Apply edits at their owning decision
or contract, consolidate revised sections cleanly instead of stacking clarifications, and run
[change consistency](references/technical-contracts.md#changes-and-completion) whenever names,
owners, hosting, or interfaces change.

## Finish the requested operation

### Draft or revise

Complete [independent challenge](../../shared/independent-review.md) (report honestly if
unavailable). Run [model coverage checks](references/models.md#authority-and-proof) and
[consistency comparison](../../shared/principles.md#compare-related-representations) across views
and governing sources. Check both comprehension perspectives: can a human explain the problem,
responsibilities, normal flow, and exceptions; and can an implementing agent determine inputs,
conditions, outputs, and open choices without guessing or consulting this chat? Link cross-cutting
guarantees rather than duplicating them.

### Review or validate

Stay read-only. For general Review, apply broad judgment without editing (flagging missing or
incorrect context diagrams in architecture reviews); for bounded Validate (including
`"Validate consistency"`), check named properties and directly affected consequences. Use
[consistency comparison](../../shared/principles.md#compare-related-representations) and
[inspectable contract coverage](references/technical-contracts.md#make-contract-review-coverage-inspectable)
within scope.

### Return the result

Deliver the artifact or findings, stating what is proposed, governed, and unverified, independent
work that can continue, and prepared user decisions. Pass lead handoff context via
[execution handoff](../../shared/execution-handoff.md) without starting a second coordinator or
treating a proposal as implementation authority.
