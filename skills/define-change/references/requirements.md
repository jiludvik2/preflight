# Requirements

Describe the required outcome independently of a preferred solution. State affected users and activities, observable behavior, material constraints, exclusions, and concrete examples that distinguish success from failure. Keep rationale and assumptions separate from obligations.

Keep obligations independently verifiable. Separate outcomes that can succeed or fail independently when that clarifies scope and verification, while preserving atomic guarantees that must happen together. Sentence count and the word "and" alone do not decide splits.

Label code-recovered behavior as observed behavior; inferred intent remains proposed until an approved source or decision supports it. Keep local definitions in the brief and promote shared business meaning to its domain owner only when other concerns need it. Investigate vague quality terms ("fast", "reliable") only as far as the next decision requires.

Where wording leaves applicability unclear, distinguish a continuing state (while it holds) from a triggering event (when it occurs), name the responsible system and required response, and state what happens on invalid or unwanted conditions. Refine prose, user stories, or Gherkin in place without adding another format. Resolve unclear referents, quantities, units, and time boundaries against governing sources without inventing thresholds.

For new or materially changed scope, check applicable cross-cutting needs (security and privacy, accessibility, compliance, performance, reliability, durable data-compatibility or cutover outcomes—not one-off file-cleanup plans—and operational recovery) from the activities and evidence without adding boilerplate or inventing targets.

Honor requested formats and project conventions. During Draft and substantive Revise, use the [question-to-technique aid](models.md#choose-a-technique-for-the-question) and [requirements modelling](models.md) to select representations for the covered behavior, including settled rules. API and message schemas belong to `design-solution`; cite external contracts as constraints rather than designing them here. Do not duplicate typed `PK`/`FK` storage blocks inside `type: requirements` briefs when a domain or logical model owns those entities.

Acceptance examples should cover normal, boundary, and failure cases from the user's or external consumer's perspective while keeping the governing rule explicit. When obligations derive outputs from external or upstream records, name the authoritative input sources, business derivation and precedence rules, and required behavior on missing or conflicting inputs while leaving wire schemas and parsers to `design-solution`. For open-world ingestion or classification rules, inspect real source artifacts before finalizing obligations and settle three properties explicitly: (1) whether decisive facts span multiple dated records over time rather than a single snapshot, (2) the burden-of-proof direction (whether evidence must prove the condition holds or prove an interruption or violation), and (3) false-positive versus false-negative tolerance (recall versus precision). Gherkin states preconditions, events, and observable outcomes without prescribing UI mechanics unless required; Gherkin text alone does not prove an executable test exists. Separate inspectable repository facts from open product choices, and propose independently valuable slices only when helpful.

For [upstream boundary changes](../../../shared/principles.md#upstream-changes-and-return-checks), verify whether affected acceptance criteria need updates.

## Existing systems and experimental work

Inspect the executable path rather than reports about it: code, tests, entry points, configuration, stored examples, and local changes. Record what was inspected, what ran, and what remains inferred. Retain links to supporting code or run evidence, label inferred intent as proposed, and never invent historical reasons for implementation choices.

Separate reusable tested capability from experiment-only orchestration and manual judgment. For each capability, state whether the proposal reuses, extracts, adapts, replaces, or leaves it experimental. Capture material transfer obligations (setup, configuration, production entry point, recovery, offline replay) and representative inputs/outputs when they affect scope or proof. When work is in flight, read [execution handoff](../../../shared/execution-handoff.md) and never rely on another worktree's uncommitted state.

## Durable identity

Use [artifact conventions](../../../shared/artifacts.md) and existing repository IDs. Otherwise a durable brief is `REQUIREMENTS-NNN` in `requirements-NNN-<scope>.md`, and its requirements are `REQ-NNN-001`, `REQ-NNN-002`, and so on. Transient conversation needs no IDs.

Candidate IDs may change before initial acceptance. After acceptance, keep an ID when the same obligation survives clarification, assign a new local number to a genuinely new or replacement obligation, and record replacement, split, merge, and withdrawal links without recycling accepted IDs. Substantive revisions of an accepted brief keep the accepted file governing and use an adjacent `.draft.md` or the repository's review mechanism.

## Quality of the result

Apply the objective-support and requirement-boundary checks below while forming obligations, testing overall sufficiency with a revealing case before elaborating the catalogue. Trace supported obligations to evidence, name affected unknowns explicitly, and give the reader enough context to act or decide. Run the review protocol below on Draft and substantive Revise (meaning-preserving editorial edits are exempt).

## Review requirements

Assess whether requirements specify the intended outcomes, impose proportionate obligations, and read consistently for humans and agents. Keep Review and Validate read-only per [working principles](../../../shared/principles.md#actions-questions-and-scope).

### Establish scope and governing intent

Identify reviewed documents and revisions, users, activities, objectives, constraints, and exclusions independently of the document under review. Keep accepted decisions, proposals, assumptions, and observed behavior distinct. Neither internal consistency nor matching current code proves the document specifies the right outcome.

### Check objective support, necessity and proportionality

Check in both directions:
- **Each requirement:** Name the accepted objective or governing constraint (including legal, contractual, integrity, or operational obligations) it protects, ask what fails if it is removed, and flag unnecessary implementation prescriptions.
- **Collectively:** Test whether every requirement could pass while an accepted objective still fails, using a concrete counterexample to expose the missing obligation. Also flag out-of-scope or disproportionate demands.

Distinguish necessary obligations, conditional obligations, unknown justification (not permission to delete), and demonstrably excessive demands.

### Check requirement boundaries and identifiers

Identify observable obligations across numbered statements, lists, tables, and unnumbered prose. Do not assume headings or existing IDs define clean boundaries.

Make a compact, inspectable working decomposition in the review result mapping reviewed statements and normative tables to their obligations, owning locations (marking missing ownership explicitly), and boundary conclusions. Group simple items where one explanation applies, keeping every reviewed item's coverage visible.

Test whether effects within a clause can hold, fail, or change independently using a concrete case. Split independent obligations into separate IDs only after checking whether another requirement already owns the rule; keep coupled conditions, exceptions, and atomic guarantees together and explain why when a plausible split was retained. Apply [durable identity](#durable-identity) to splits and replacements. Check that acceptance criteria reference the requirements they verify (by ID or clear section). Distinguish mechanical ID/link validity from semantic boundary judgment.

### Check terms and individual obligations

Check outcome-affecting terms against governing glossaries and domain definitions, proposing fixes in the owning location. Check each obligation's actor, object, conditions, exceptions, prohibitions, quantities, units, and time boundaries; preserve permission versus obligation versus prohibition and necessary versus sufficient conditions.

For every outcome-driving rule, check whether it applies to an individual member, a subset, or the whole subject. Test a revealing partial-scope case: never infer a whole-subject effect from a member change unless a governing rule establishes it, and report outcome-changing scope gaps rather than silently qualifying them.

### Check decision completeness against the objective

For each required outcome, check only the aspects where a missing distinction could change the result or an obligation:

| Aspect | Required check |
| --- | --- |
| Subjects and relationships | Check member, subset, and whole-subject scope plus cardinalities that change required behavior. |
| Inputs and evidence | Identify required inputs and required responses to missing, ambiguous, or contradictory information. |
| Conditions and outcomes | Check that conditions distinguish required outcomes, exceptions, and boundaries, preserving necessary versus sufficient conditions. |
| Interacting rules | Find reachable cases where multiple rules apply and verify precedence or conflict resolution. |
| Timing | Check triggers, effective time, ordering, and inclusive or exclusive interval boundaries. |
| Responsibilities | Establish who performs the activity, supplies information, or makes the decision. |
| Failure and incomplete work | Distinguish failed, deferred, and incomplete processing from completed business outcomes where relevant. |
| Overall sufficiency | Test with a concrete case whether all requirements could hold while the objective still fails. |

Inspect governing definitions and accepted decisions before reporting a gap. When a gap remains, construct a realistic case showing how plausible interpretations produce different outcomes. Separate factual questions (investigate) from business choices (ask for an authorized decision).

### Check combined logic

Trace the activity from starting conditions to observable outcomes, checking prerequisites, decisions, exceptions, and truthful reporting of incomplete or failed work. Compare rules acting on the same actors, objects, states, or events; before reporting a contradiction, check source precedence, scope, and explicit exceptions, then cite the conflicting statements and a reachable case. Use [domain-rule review guidance](domain-meaning.md#review) for material ambiguity.

Inspect interacting conditions and lifecycles with the [technique selection aid](models.md#choose-a-technique-for-the-question) (routing state-transition views through [state transitions](models.md#state-transitions) on Draft and Revise). Separate missing behavior from deliberate exclusions and unconstrained behavior; an example per rule never proves overlaps or remaining cases are covered.

### Test representative cases

Apply the rules to small, realistic cases covering normal paths, boundaries, missing or conflicting inputs, exceptions, and recovery, using real source artifacts when available rather than relying only on synthetic examples. Derive expected outcomes from accepted intent or independent governing sources rather than from the wording under test.

### Check readability and independent comprehension

Inspect meaning separately from wording using shared writing guidance: place purpose, scope, and constraints before detail, keep actors and referents concrete, and split reusable domain models or large examples into their owning artifact locations with a short reading route when a single file becomes hard to navigate. Keep short changes together and give each normative rule one owner.

A cold reader with the document and its cited references must be able to explain the objective, identify applicable obligations, and reach a supported result (or name the exact unresolved fact or choice) without this chat or its triggering execution plan.

### Report findings and limits

Use the existing findings format. Prioritize findings by outcome impact, naming location, defect or uncertainty, concrete consequence, affected objective or constraint, and bounded correction (plus options and recommendation for decision gaps). State what was examined, what remains unverified, and which independent work can proceed. Recheck changed rules, boundaries, IDs, and acceptance references after revision.
