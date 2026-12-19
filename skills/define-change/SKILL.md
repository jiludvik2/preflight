---
name: define-change
description: Establish or revise the intended behavior and domain meaning of a bounded product change, including recovering requirements and domain models from an existing system. Use for requirements briefs, domain models and context relationships, their assessment, and requirements and domain visualisations. Not for free-form exploration, implementation planning, or technical design.
metadata:
  version: "0.8.0"
---

# Define change

Help the user and implementer agree what should happen and what it means in the domain, starting from a problem, objective, or concrete examples. *(When installed as a symlink under `~/.agents/skills/`, resolve `../../shared/` links relative to this skill's realpath, not the symlink directory.)*

Load [working principles](../../shared/principles.md) on every invocation (including its bundled [writing guidance](../../shared/writing.md)). Start independent challenge early for durable files and complete chat proposals ready for acceptance, so the reviewer frames the concern from sources first. Meaning-preserving edits and small scoped clarifications are exempt. Interactive `unreviewed working draft` chat sketches defer independent challenge until you finalize for acceptance or write durable files, and standalone Review and Validate never recursively delegate.

Load references lazily in one parallel read batch by operation:

| Request type | Read now (parallel batch) | Defer or skip |
| --- | --- | --- |
| Editorial fix, explanation, or `unreviewed working draft` sketch | [working principles](../../shared/principles.md) and one owning reference if needed. | Defer [artifacts.md](../../shared/artifacts.md), [model-selection.md](../../shared/model-selection.md), and [independent-review.md](../../shared/independent-review.md) until finalizing. |
| Read-only `Review` or `Validate` | [working principles](../../shared/principles.md) and the single owning reference (plus [diagramming](../../shared/diagramming.md) only if models/tables apply). | Skip `model-selection.md`, `independent-review.md`, and `artifacts.md` unless checking front matter. |
| Durable `Draft` or substantive `Revise` | [working principles](../../shared/principles.md), [writing guidance](../../shared/writing.md), [independent challenge](../../shared/independent-review.md), and the needed owning reference(s). | Load [artifacts.md](../../shared/artifacts.md) only for front-matter files; load [model-selection.md](../../shared/model-selection.md) only when delegating with overrides or on Codex; run the [writing rewrite check](../../shared/principles.md#writing-skills) before freezing prose. |

## Approach

### 1. Understand scope, authority, and early-prototype exemption

Inspect governing sources and their authority before treating current code as a requirement; for as-built recovery, keep observed behavior separate from proposals. Establish the intended outcome and representative activities before listing obligations, applying [objective-support and obligation-boundary checks](references/requirements.md#quality-of-the-result). Investigate repository facts before asking product questions.

**Early-prototype exemption.** For an unproven capability lacking a working end-to-end baseline, do not block prototyping on durable requirements formalization. Start from a concise working hypothesis and anchored example cases, and formalize durable requirements only after empirical runs show what real data can decide. Otherwise settle uncertain intended behavior and domain meaning here before methods or metrics are chosen, reusing accepted meanings when they already settle the question.

**Durable-contract admission.** Before creating a new durable requirements brief or domain model, confirm what lasting user-visible outcome or business meaning survives once the triggering change lands. Pure code refactoring, storage consolidation, legacy cleanup, or one-off migration checklists with no new durable product obligation belong in an execution plan rather than a permanent `REQUIREMENTS-NNN` brief.

### 2. Choose the smallest output and supporting guidance

Use a requirements brief for intended behavior and acceptance examples, and a domain model for reusable business meaning and rules (use both only when both have distinct work; neither owns UI, components, DB schemas, or delivery plans). Read only the needed references:

- [Requirements](references/requirements.md) for outcomes, real-data decidability, acceptance criteria, scope, and IDs.
- [Domain meaning](references/domain-meaning.md) for concepts, rules, terminology, and [context analysis](references/domain-meaning.md#contexts-and-relationships) whenever contextual boundaries or information restrictions affect the outcome.
- [Existing systems](references/requirements.md#existing-systems-and-experimental-work) when code, experiments, or prior delivery are inputs.
- [Execution handoff](../../shared/execution-handoff.md) when handing work to an execution lead or changing in-flight work.
- [Investigation guidance](../../shared/principles.md#investigate-disputed-premises) for consequential disputed factual premises.

<a id="model-requirements-when-requested"></a>
### 3. Model requirements and domain meaning proportionately

During Draft and substantive Revise, use the [question-to-technique aid](references/models.md#choose-a-technique-for-the-question) and [modelling guidance](references/models.md) to include the smallest set of views that explains materially distinct rules (simple isolated rules need only a boundary example; place views beside their owning rules, not in a separate portfolio). State-transition views where event effects depend on state use [state-transition guidance](references/models.md#state-transitions). Mermaid diagrams can run [deterministic diagram checks](references/models.md#verify-and-report) (`check_mermaid.py`), and non-trivial relational invariants may add optional Elinvar checks when on `PATH`. *"Suggest where modelling would help"* returns recommendations only; Review and Validate assess adequacy read-only.

### 4. Develop in focused rounds

Draft a coherent account sufficient to test the outcome while overlapping Step 1 source-only framing in parallel where fresh challenge applies, then refine only for concrete defects, new evidence, or user input. During interactive chat shaping, you may present key distinctions and a concise `unreviewed working draft` first without waiting on the three-step independent challenge. In autonomous runs, continue authorized drafting and block only work that depends on undelegated product choices. Run the full [independent challenge](../../shared/independent-review.md) before authoring durable `Draft` or substantive `Revise` files, or reporting a complete chat proposal as ready for acceptance. Apply feedback at its owning source and reconcile affected rules and models via [consistency comparison](../../shared/principles.md#compare-related-representations).

## Finish the requested operation

- **Draft or substantive Revise:** Complete the [writing-guidance rewrite check](../../shared/principles.md#writing-skills) before freezing durable prose. When [default front matter](../../shared/artifacts.md#default-front-matter) or Mermaid diagrams apply, run [check_artifact.py](../../shared/check_artifact.py) (`--cross-check` for bundles) and [check_mermaid.py](../../shared/check_mermaid.py) together in one combined shell command so mechanical defects are cleared before Step 2 challenge, then finish [independent challenge](../../shared/independent-review.md) including its six mandatory probes (report honestly if unavailable). Verify [model coverage](references/models.md#verify-and-report), [consistency comparison](../../shared/principles.md#compare-related-representations), and [requirement-boundary and ID check](references/requirements.md#check-requirement-boundaries-and-identifiers) on changed obligations, owners, and criteria.
- **Review or Validate (read-only):** For general Review, apply broad judgment without editing; for bounded Validate (including `"Validate consistency"`), check named properties and directly affected consequences. Use the [requirements review protocol](references/requirements.md#review-requirements) and [consistency comparison](../../shared/principles.md#compare-related-representations) within scope, running read-only [check_artifact.py](../../shared/check_artifact.py) or [check_mermaid.py](../../shared/check_mermaid.py) in one shell call when relevant.
- **Return the result:** Deliver the artifact or findings, actionable unresolved items, what can proceed, and whether user action is needed, preserving accepted IDs and baselines and passing lead handoff context via [execution handoff](../../shared/execution-handoff.md) without starting a second coordinator or claiming acceptance.
