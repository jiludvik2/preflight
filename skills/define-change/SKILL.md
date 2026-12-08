---
name: define-change
description: Establish or revise the intended behavior and domain meaning of a bounded product change, including recovering requirements and domain models from an existing system. Use for requirements briefs, domain models and context relationships, their assessment, and requirements and domain visualisations. Not for free-form exploration, implementation planning, or technical design.
---

# Define change

Help the user and implementer agree what should happen and what it means in the domain, starting from a problem, objective, or concrete examples. *(When installed as a symlink under `~/.agents/skills/`, resolve `../../shared/` links relative to this skill's realpath, not the symlink directory.)*

Read [working principles](../../shared/principles.md) on every invocation (including its bundled [writing guidance](../../shared/writing.md)). Read [artifact conventions](../../shared/artifacts.md) (including [default front matter](../../shared/artifacts.md#default-front-matter) when the repo has none) before creating or revising durable governing docs, and read [model assignments](../../shared/model-selection.md) when selecting a Preflight model. For a new governing Draft or substantive Revise (excluding meaning-preserving edits and small scoped clarifications), read and start [independent challenge](../../shared/independent-review.md) before authoring so the reviewer frames from sources first; Review and Validate never recursively delegate.

## Approach

### 1. Understand scope, authority, and early-prototype exemption

Inspect governing sources and their authority before treating current code as a requirement; for as-built recovery, keep observed behavior separate from proposals. Establish the intended outcome and representative activities before listing obligations, applying [objective-support and obligation-boundary checks](references/requirements.md#quality-of-the-result). Investigate repository facts before asking product questions.

**Early-prototype exemption.** For an unproven capability lacking a working end-to-end baseline, do not block prototyping on durable requirements formalization. Start from a concise working hypothesis and anchored example cases, and formalize durable requirements only after empirical runs show what real data can decide. Otherwise settle uncertain intended behavior and domain meaning here before methods or metrics are chosen, reusing accepted meanings when they already settle the question.

### 2. Choose the smallest output and supporting guidance

Use a requirements brief for intended behavior and acceptance examples, and a domain model for reusable business meaning and rules (use both only when both have distinct work; neither owns UI, components, DB schemas, or delivery plans). Read only the needed references:

- [Requirements](references/requirements.md) for outcomes, real-data decidability, acceptance criteria, scope, and IDs.
- [Domain meaning](references/domain-meaning.md) for concepts, rules, terminology, and [context analysis](references/domain-meaning.md#contexts-and-relationships) whenever contextual boundaries or information restrictions affect the outcome.
- [Existing systems](references/existing-systems.md) when code, experiments, or prior delivery are inputs.
- [Execution handoff](../../shared/execution-handoff.md) when handing work to an execution lead or changing in-flight work.
- [Investigation guidance](../../shared/principles.md#investigate-disputed-premises) for consequential disputed factual premises.

<a id="model-requirements-when-requested"></a>
### 3. Model requirements and domain meaning proportionately

During Draft and substantive Revise, use the [question-to-technique aid](references/models.md#choose-a-technique-for-the-question) and [modelling guidance](references/models.md) to include the smallest set of views that explains materially distinct rules (simple isolated rules need only a boundary example; place views beside their owning rules, not in a separate portfolio). State-transition views where event effects depend on state use [state-transition guidance](references/models.md#state-transitions). *"Suggest where modelling would help"* returns recommendations only; Review and Validate assess adequacy read-only.

### 4. Develop in focused rounds

Draft a coherent account sufficient to test the outcome, then refine only for concrete defects, new evidence, or user input (interactive: invite early feedback on key distinctions; autonomous: continue authorized drafting, blocking only work dependent on undelegated product choices). Apply feedback at its owning source and reconcile affected rules and models via [consistency comparison](../../shared/principles.md#compare-related-representations).

## Finish the requested operation

- **Draft or substantive Revise:** Complete [independent challenge](../../shared/independent-review.md) including its five mandatory challenge probes (report honestly if unavailable). Run [model coverage checks](references/models.md#verify-and-report), [consistency comparison](../../shared/principles.md#compare-related-representations), and [requirement-boundary and ID check](references/requirements.md#check-requirement-boundaries-and-identifiers) on changed obligations, owners, and criteria, verifying semantic fidelity, terminology fit, and reader comprehension.
- **Review or Validate (read-only):** For general Review, apply broad judgment without editing; for bounded Validate (including `"Validate consistency"`), check named properties and directly affected consequences. Use the [requirements review protocol](references/requirements.md#review-requirements) and [consistency comparison](../../shared/principles.md#compare-related-representations) within scope.
- **Return the result:** Deliver the artifact or findings, actionable unresolved items, what can proceed, and whether user action is needed, preserving accepted IDs and baselines and passing lead handoff context via [execution handoff](../../shared/execution-handoff.md) without starting a second coordinator or claiming acceptance.
