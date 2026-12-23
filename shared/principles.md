# Working principles

Establish what a change must do and how it works using the fewest cohesive explanations, decisions, and contracts needed. Do not collapse independent concerns into one catch-all artifact.

## Admission and durable scope

- **Unproven-feasibility freeze.** When capability feasibility is unproven and no passing baseline prototype exists, do not author durable requirements, ADRs, designs, or persistence contracts. Start from a hypothesis and anchored cases, or prove feasibility in scratch first. Exemptions cover user overrides, as-built recovery, experiment sketches, and revisions narrowing clauses that real-data baseline evidence proved infeasible.
- **Do not over-trigger.** Answer empirical analysis, parameter sizing, or spike-scoping questions from evidence. Do not run a full contract workflow.
- **Durable-contract admission and two-part split.** Author or revise a durable artifact or amendment only for an unowned or contradicted outcome, domain meaning, component boundary, persisted or wire contract, or mixed-version invariant. Route encapsulated component internals, one-off migrations, path maps, cutover steps, and caller rewiring to a plan and pre-code sketch. Challenge once on implementation-only, duplicate-owner, or migration-only requests, then proceed only on user confirmation.

## Meaning and authority

Inspect governing sources and code directly. Resolve conflicts by authority, not recency or convenience.

- Keep observed behaviour, intended behaviour, proposals, and accepted commitments distinct. Code, tests, and reviews never grant acceptance.
- New governing artifacts and substantive changes need human approval or scoped delegation. Keep unapproved work `proposed`.
- Give each obligation one governing owner and link instead of mirroring. Requirements own outcomes, domain models own meaning, ADRs own architectural choices, designs and APIs own cross-boundary contracts, and plans own delivery and proof.
- Keep durable documents valid after plans archive. Resolve contradicted clauses directly instead of promising deferred amendments. Translate rollout labels into durable scope, keep lifecycle metadata in YAML, state exclusions once, and omit out-of-scope mechanics.
- Never invent defaults, thresholds, business decisions, or acceptance evidence.
- External sources govern only within adopted version and scope. Unverified model knowledge stays an explicit assumption, never evidence.

## Writing skills

Follow [writing guidance](writing.md). Write prose, diagram labels, table headers, and lead-ins in short active sentences. Define terms on first use. Avoid stacked noun strings, invented jargon, and personified tables, dates, or components. Preserve exact domain terms, IDs, authority, and evidence limits. Keep prose sentences outside Markdown tables, code signatures, and YAML or JSON literals at or under 40 words across drafts and post-review fix edits. Split added qualifiers or exception riders into separate short active sentences. Keep space indentation in YAML and lists. Preserve exact typed decision-table headers. Finish prose polishing before freezing diagrams and running checkers.

## Useful explanations

Explain purpose, users, and outcome before schemas or algorithms. Keep practitioner generalisations grounded. Justify new terms against the closest existing concept. Never coin placeholders (`Tier 1`, `Bucket A`, `Category 2`) where a concrete name exists. Carry terms and terminology questions in the handoff instead of a second glossary. Map engineering aliases explicitly without redefining domain meaning.

## Actions, questions and scope

For each material unresolved finding, state uncertainty, evidence, affected work, next action, and what settles it. Separate blockers, risks, and non-blocking items. Investigate repository facts and prepare options with a recommendation before asking decisions. One lead coordinates. Specialists report to that lead, and standalone runs report directly. Revisit work only for new evidence, changed inputs, or defects. Add no extra ledgers or review stages.

## Investigate disputed premises

For a consequential disputed factual premise, inspect permitted read-only sources for discriminating evidence. Keep unsupported claims unresolved and name dependent conclusions.

## Upstream changes and return checks

Return upstream when design exposes boundary, store, retry, or recovery gaps. Also return on translation loss, prohibited-field conflicts, `TechState -> BizState` gaps, falsified 1:1 grain, or missing derivation and degraded-outcome rules. Request changes through the lead with artifact, revision, status, needed change, blocked work, and resolution condition. When the upstream owner returns an update, they must supply actual content, revision, acceptance status, diff, and remaining uncertainty ("done" is insufficient). Recheck affected downstream work before closing.

## Compare related representations

Run bounded consistency checks inside Draft, Revise, Review, or Validate (`"Validate consistency"` runs read-only Validate).

1. Establish governing sources, revisions, and status.
2. Focus on shared subjects, rules, interfaces, and dependencies.
3. Check within-level agreement and cross-level refinement.
4. Trace revealing boundary and exception cases. Report mismatches, owning-source fixes, and conclusion (`consistent within examined scope`, `inconsistent`, or `unresolved`).

Reuse valid evidence when inputs are unchanged. Recheck after edits.

## Proof proportional to the claim

Distinguish code, test source, retained output, and approved documents. Record inspected revisions, coverage, and limits. Report code-and-document contradictions instead of rewriting approved documents to match code.
