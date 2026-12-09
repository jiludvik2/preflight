---
name: design-solution
description: Recover, establish or assess architecture and technical contracts, including component boundaries, ADRs, technical designs, API contracts and useful technical models. Use for documenting an existing implementation, a bounded solution or its review. Not for free-form exploration, empirical data or limit analysis, re-running settled comparisons, routine code structure, execution planning or implementation.
---

# Design solution

Explain how intended behavior will be delivered with clear boundaries, contracts, and proof using the fewest useful artifacts. *(When installed as a symlink under `~/.agents/skills/`, resolve `../../shared/` links relative to this skill's realpath, not the symlink directory.)*

Load [working principles](../../shared/principles.md) on every invocation (including its bundled [writing guidance](../../shared/writing.md)). Start independent challenge early for durable files and complete chat proposals ready for acceptance, so the reviewer frames the concern from sources first. Meaning-preserving edits and small scoped clarifications are exempt. Interactive `unreviewed working draft` chat sketches defer independent challenge until you finalize for acceptance or write durable files, and standalone Review and Validate never recursively delegate.

Load references by operation:

- **Read-only `Review` or `Validate`:** Load only [working principles](../../shared/principles.md) and the owning reference for the reviewed artifact or property.
- **`Draft` or substantive `Revise`:** Also load [artifact conventions](../../shared/artifacts.md), [model assignments](../../shared/model-selection.md), and [independent challenge](../../shared/independent-review.md).

## Approach

### Establish scope and authority

**Pre-Baseline Freeze.** For an unproven capability lacking a passing baseline prototype on a real or frozen benchmark, do not author durable ADRs, multi-component designs, or production persistence contracts. Stop durable contract authoring, report the freeze finding, and route to a throwaway prototype first unless the user explicitly overrides or requests descriptive as-built recovery or an experimental sketch.

**Do not over-trigger.** When the user asks for empirical data analysis, parameter sizing, or a spike-scoping question over an already-completed comparison, answer directly using existing evidence rather than running a full design-contract workflow.

Inspect governing requirements, domain definitions, ADRs, designs, protocols, code, and live package or tool versions directly rather than repeating stale checkpoint text. Preserve governing terminology and keep as-built descriptions distinct from governing contracts and proposals. Report missing domain decisions or term conflicts instead of inventing them while independent design work continues. Reuse settled contracts when adequate rather than amending them to mirror an experiment. Write for humans and implementing agents who lack this conversation, using [concept explanations](../../shared/principles.md#useful-explanations) before schemas or algorithms.

### Select only the relevant guidance

Separate architectural choices from technical realization and read only needed references:

- [Architecture](references/architecture.md) for component boundaries, interfaces, main technology choices, and required system context diagrams on created or revised architecture docs.
- [Decisions](references/decisions.md) for the required ADR structure, admission, authoring, substantive revision, verification, and review.
- [Technical contracts](references/technical-contracts.md) for technical designs, resource limits, standard code sets, protocols, HTTP contracts, and [internal Python contract defaults](references/technical-contracts.md#internal-python-contracts).
- [Models](references/models.md) to select the smallest set of materially useful technical views on Draft and substantive Revise, plus [deterministic table and diagram checks](references/models.md#authority-and-proof) (`check_decision_table.py`, `check_mermaid.py`) and optional Elinvar or Z3 checks when on `PATH` (Review and Validate assess model gaps read-only).
- [Artifact conventions](../../shared/artifacts.md) for revisions, supersession, and retained design amendments.
- [Execution handoff](../../shared/execution-handoff.md) when handing work to an execution lead or changing in-flight work.
- [Investigation guidance](../../shared/principles.md#investigate-disputed-premises) for consequential disputed factual premises.

### Develop in focused rounds

Develop responsibilities, contracts, and selected models together. Start with a coherent end-to-end account before elaborating every schema, and test whether local contracts could pass while the required outcome still fails. Refine only for concrete defects, new evidence, or user input. During interactive chat shaping, you may present key boundary distinctions and a concise `unreviewed working draft` first for early feedback without waiting on the three-step independent challenge. In autonomous runs, continue authorized design and block only work that depends on undelegated choices. Run the full three-step [independent challenge](../../shared/independent-review.md) before authoring durable `Draft` or substantive `Revise` files, or reporting a complete chat proposal as ready for acceptance. Apply edits at their owning decision or contract, consolidate revised sections cleanly instead of stacking clarifications, and run [change consistency](references/technical-contracts.md#changes-and-completion) whenever names, owners, hosting, or interfaces change.

## Finish the requested operation

### Draft or revise

Complete [independent challenge](../../shared/independent-review.md) including its five mandatory challenge probes (report honestly if unavailable). Run [model coverage checks](references/models.md#authority-and-proof) and [consistency comparison](../../shared/principles.md#compare-related-representations) across views, sibling ADRs, and governing sources. Check both comprehension perspectives: can a human explain the problem, responsibilities, normal flow, and exceptions, and can an implementing agent determine inputs, conditions, outputs, and open choices without guessing or consulting this chat? Link cross-cutting guarantees rather than duplicating them. When [default front matter](../../shared/artifacts.md#default-front-matter) applies, including default ADR metadata and headings, run [check_artifact.py](../../shared/check_artifact.py) on changed files, and pass `--cross-check` when validating artifact bundles.

### Review or validate

Stay read-only. For general Review, apply broad judgment without editing (flagging missing or incorrect context diagrams in architecture reviews); for bounded Validate (including `"Validate consistency"`), check named properties and directly affected consequences. Use [consistency comparison](../../shared/principles.md#compare-related-representations) and [inspectable contract coverage](references/technical-contracts.md#make-contract-review-coverage-inspectable) within scope, running read-only [check_artifact.py](../../shared/check_artifact.py), including `--cross-check` for bundles, or [model checks](references/models.md#authority-and-proof) when relevant. For ADR Review, apply [structure and reasoning checks](references/decisions.md#review-an-adr); for ADR Validate, apply them only to named properties and direct consequences.

### Return the result

Deliver the artifact or findings, stating what is proposed, governed, and unverified, any downstream designs or upstream requirements affected or made stale by the change, independent work that can continue, and prepared user decisions. Pass lead handoff context via [execution handoff](../../shared/execution-handoff.md) without starting a second coordinator or treating a proposal as implementation authority.
