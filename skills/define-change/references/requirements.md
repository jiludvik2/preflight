# Requirements

Describe the required outcome independently of a preferred solution. State affected users and activities, observable behaviour, material constraints, exclusions, and concrete examples that distinguish success from failure. Keep rationale and assumptions separate from obligations.

Keep obligations independently verifiable. Separate outcomes that can succeed or fail independently when that clarifies scope and verification. Preserve atomic guarantees that must happen together. Sentence count and the word "and" alone do not decide splits. Write normative `REQ-*` clauses as general predicates. Keep named historical incidents, ticket IDs, and sample counts in non-normative notes or acceptance examples. For every outcome-driving rule, state member, subset, or whole-subject scope so a member change never silently implies a whole-subject effect. When rules claim reuse across a variation axis (providers, jurisdictions, tenants, runtimes, formats, or protocols), dry-run one structurally dissimilar real-world counter-instance before you finalise obligations.

Label code-recovered behaviour as observed behaviour. Inferred intent remains proposed until an approved source or decision supports it. Keep local definitions in the brief, and promote shared business meaning to its domain owner only when other concerns need it. Investigate vague quality terms ("fast", "reliable") only as far as the next decision requires.

Where wording leaves applicability unclear, distinguish a continuing state (while it holds) from a triggering event (when it occurs). Use the [concept and state, event, and closure-code distinctions](domain-meaning.md#concepts-and-operational-terms) when grain or closure codes matter. Name the responsible system and required response, and state what happens on invalid or unwanted conditions. Refine prose, user stories, or Gherkin in place without adding another format. Resolve unclear referents, quantities, units, and time boundaries against governing sources without inventing thresholds.

For new or materially changed scope, check applicable cross-cutting needs from the activities and evidence. Cover security and privacy, accessibility, compliance, performance, reliability, durable data-compatibility or cutover outcomes (not one-off file-cleanup plans), and operational recovery. Do not add boilerplate or invent targets.

Honour requested formats and project conventions. During Draft and substantive Revise, use the [question-to-technique aid](models.md#choose-a-technique-for-the-question) and [requirements modelling](models.md) to select representations for the covered behaviour, including settled rules. API and message schemas belong to `design-solution`. Cite external contracts as constraints instead of designing them here. Do not duplicate typed `PK` or `FK` storage blocks inside `type: requirements` briefs when a domain or logical model owns those entities.

Acceptance examples should cover normal, boundary, and failure cases from the user's or external consumer's perspective while keeping the governing rule explicit. When obligations derive outputs from external or upstream records, name the authoritative input sources, business derivation and precedence rules, and required behaviour on missing or conflicting inputs. Leave wire schemas and parsers to `design-solution`.

For open-world ingestion or classification rules, inspect real source artifacts before you finalise obligations and settle three properties explicitly.

1. Whether decisive facts span multiple dated records over time rather than a single snapshot ([timelines](models.md#time-constraints-and-timelines)).
2. The burden-of-proof direction (whether evidence must prove that the condition holds, or prove an interruption or violation).
3. False-positive versus false-negative tolerance (recall versus precision, plus unknown-versus-false handling in [decision tables](models.md#decisions-and-coverage)).

Gherkin states preconditions, events, and observable outcomes without prescribing UI mechanics unless required. Gherkin text alone does not prove that an executable test exists. Separate inspectable repository facts from open product choices. Propose independently valuable slices only when helpful.

For [upstream boundary changes](../../../shared/principles.md#upstream-changes-and-return-checks), verify whether affected acceptance criteria need updates.

## Existing systems and experimental work

Inspect the executable path instead of reports about it: code, tests, entry points, configuration, stored examples, and local changes. Record what you inspected, what ran, and what remains inferred. Retain links to supporting code or run evidence, label inferred intent as proposed, and never invent historical reasons for implementation choices.

Separate reusable tested capability from experiment-only orchestration and manual judgment. For each capability, state whether the proposal reuses, extracts, adapts, replaces, or leaves it experimental. Capture material transfer obligations (setup, configuration, production entry point, recovery, and offline replay) and representative inputs and outputs when they affect scope or proof. When work is in flight, read [execution handoff](../../../shared/execution-handoff.md) and never rely on another worktree's uncommitted state.

## Durable identity

Use [artifact conventions](../../../shared/artifacts.md) and existing repository IDs. Otherwise, a durable brief is `REQUIREMENTS-NNN` in `requirements-NNN-<scope>.md`, and its requirements are `REQ-NNN-001`, `REQ-NNN-002`, and so on. Transient conversation needs no IDs.

Candidate IDs may change before initial acceptance. After acceptance, keep an ID when the same obligation survives clarification. Assign a new local number to a genuinely new or replacement obligation. Record replacement, split, merge, and withdrawal links without recycling accepted IDs. Substantive revisions of an accepted brief keep the accepted file governing and use an adjacent `.draft.md` or the repository's review mechanism.

## Quality of the result

Apply the decision-completeness checks below and the objective-support and requirement-boundary checks in [Review](#review) while you form obligations. Test overall sufficiency with a revealing case before you elaborate the catalogue. Trace supported obligations to evidence, name affected unknowns explicitly, and give the reader enough context to act or decide.

### Check decision completeness against the objective

For each required outcome, check only the aspects where a missing distinction could change the result or an obligation.

| Aspect | Required check |
| --- | --- |
| Subjects and relationships | Check member, subset, and whole-subject scope plus cardinalities that change required behaviour. |
| Inputs and evidence | Identify required inputs and required responses to missing, ambiguous, or contradictory information. |
| Conditions and outcomes | Check that conditions distinguish required outcomes, exceptions, and boundaries. Preserve necessary versus sufficient conditions. |
| Interacting rules | Find reachable cases where multiple rules apply and verify precedence or conflict resolution. |
| Timing | Check triggers, effective time, ordering, and inclusive or exclusive interval boundaries. |
| Responsibilities | Establish who performs the activity, supplies information, or makes the decision. |
| Failure and incomplete work | Distinguish failed, deferred, and incomplete processing from completed business outcomes where relevant. |
| Overall sufficiency | Test with a concrete case whether all requirements could hold while the objective still fails. |

Inspect governing definitions and accepted decisions before you report a gap. When a gap remains, build a realistic case showing how plausible interpretations produce different outcomes. Separate factual questions (investigate) from business choices (ask for an authorised decision).

## Review

Apply these requirements-specific checks inside Playbook 1 Step 2 (alongside the six probes) or directly in Playbook 2.

- **Bidirectional objective support.** Verify that each requirement protects an accepted objective or constraint (ask what fails if removed, and flag unnecessary implementation prescriptions). Confirm that the general-predicate and non-normative split above holds. Test with a concrete counterexample whether every requirement could pass while an accepted objective still fails. Distinguish necessary, conditional, unknown-justification (not permission to delete), and demonstrably excessive obligations. Flag any normative requirement relying on unverified external facts or out-of-scope citations unless quarantined in front-matter `open_questions`.
- **Requirement boundaries, scope, and IDs.** Inspect observable obligations across numbered statements, lists, tables, and unnumbered prose. Test whether multi-effect clauses can hold or fail independently. Split them into separate IDs only when no other requirement owns the rule, while keeping coupled atomic guarantees together. Preserve [durable identity](#durable-identity), verify that acceptance criteria cite the requirements they test, and recheck the member, subset, and whole-subject scope rule above.
- **Coverage map (Playbook 2 deep audits only).** In standalone Playbook 2 whole-brief coverage audits (not routine Playbook 1 drafts), include a compact grouped table. Map reviewed statements and normative tables to obligations, owning locations, and boundary conclusions.
