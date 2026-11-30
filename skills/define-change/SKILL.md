---
name: define-change
description: Establish or revise the intended behavior and domain meaning of a bounded product change, including recovering requirements and domain models from an existing system. Use for requirements briefs, domain models and context relationships, their assessment, and requirements and domain visualisations. Not for free-form exploration, implementation planning, or technical design.
---

# Define change

Help the user and implementer agree what should happen and what it means in the domain, starting
from the problem, objective, or concrete examples. *(When installed as a symlink under
`~/.agents/skills/`, resolve `../../shared/` links relative to this skill's realpath, not the
symlink directory.)*

Read [working principles](../../shared/principles.md) on every invocation (including its local
[writing guidance](../../shared/writing.md)). Read [artifact conventions](../../shared/artifacts.md)
(including [default front matter](../../shared/artifacts.md#default-front-matter)) before creating
or revising durable governing documents, and [model assignments](../../shared/model-selection.md)
when selecting a Preflight model. For a new governing Draft or substantive Revise (excluding
meaning-preserving edits and small scoped clarifications), read and start
[independent challenge](../../shared/independent-review.md) before authoring so the reviewer frames
from sources first; Review and Validate never recursively delegate.

## Approach

### 1. Understand scope and authority

Inspect governing project sources before treating existing behavior as a requirement; keep observed
behavior, proposals, and accepted requirements distinct. Establish the intended outcome and test
whether locally passing work could still fail it using
[objective-support and obligation-boundary checks](references/requirements.md#quality-of-the-result).
Investigate repository facts before asking product questions. When a spike or investigation depends
on unsettled behavior/meaning, establish the practical decision, decision owner, and credible
evidence criteria here first (reusing accepted meanings when already settled).

### 2. Develop in focused rounds

Develop domain meaning, obligations, and selected models together starting with a coherent account
before cataloguing every detail. Refine only when concrete defects, new evidence, or user input
warrant it (interactive: invite early feedback on framing and central distinctions; autonomous:
continue authorized drafting, blocking only work dependent on undelegated business choices). Apply
feedback at its owning source and reconcile affected definitions, models, and examples via
[consistency comparison](../../shared/principles.md#compare-related-representations).

### 3. Select only the relevant guidance

Choose the smallest durable output serving the next step (a requirements brief owns intended
behavior/acceptance examples; a domain model owns reusable business meaning/rules; neither owns UI,
components, or DB schemas). Read only needed references:

- [Requirements](references/requirements.md) — outcomes, acceptance criteria, scope, and IDs.
- [Domain meaning](references/domain-meaning.md) — concepts, rules, terminology,
  [context relationships](references/domain-meaning.md#contexts-and-relationships) (apply when
  boundaries or info restrictions affect outcomes, even without a map request), and examples.
- [Existing systems](references/existing-systems.md) — when code, experiments, or prior delivery
  are inputs.
- [Execution handoff](../../shared/execution-handoff.md) — when handing work to an execution lead
  or changing in-flight work.
- [Investigation guidance](../../shared/principles.md#investigate-disputed-premises) — for
  consequential disputed factual premises.

<a id="model-requirements-when-requested"></a>
### 4. Model requirements and domain meaning

During Draft and substantive Revise, apply [modelling guidance](references/models.md) and its
[question-to-technique aid](references/models.md#choose-a-technique-for-the-question) to include
the smallest set of materially distinct views (including settled rules; simple isolated rules may
need only a boundary example), placed beside their owning rules. Selected state-transition views
follow [state-transition guidance](references/models.md#state-transitions). Review, Validate, and
`"Suggest where modelling would help"` stay read-only.

## Finish the requested operation

- **Draft or substantive Revise:** Complete [independent challenge](../../shared/independent-review.md)
  (report honestly if unavailable). Run [model coverage checks](references/models.md#verify-and-report),
  [consistency comparison](../../shared/principles.md#compare-related-representations), and—for
  requirements—[requirement-boundary and ID checks](references/requirements.md#check-requirement-boundaries-and-identifiers)
  across changed/affected obligations. Confirm semantic accuracy, terminology fit, visible proposed
  status/uncertainty, and standalone usability without this conversation.
- **Review or Validate (read-only):** For general Review, apply broad judgment over the concern
  without editing; for bounded Validate (including `"Validate consistency"`), test named properties
  and directly affected consequences. Use [requirements review](references/requirements.md#review-requirements)
  and [consistency comparison](../../shared/principles.md#compare-related-representations) within scope.
- **Return the result:** Deliver the artifact or findings, actionable open decisions, what can
  proceed, and lead handoff details via [execution handoff](../../shared/execution-handoff.md)
  without starting a second coordinator or claiming acceptance without authority.
