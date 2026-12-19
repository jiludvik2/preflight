# Working principles

Preflight establishes what a change must do and how it will work using the smallest set of explanations, decisions, and contracts that lets the next person or agent act correctly.

## Writing skills

When authoring durable governing `Draft` or substantive `Revise` documents (or complete document-shaped proposals ready for acceptance), load the bundled [writing guidance](writing.md) before drafting so prose, diagram nodes, table headers, and lead-ins start in short active sentences with terms defined on first use and no stacked noun strings or invented jargon. Run a structural rewrite check against [writing.md](writing.md) before freezing content for mechanical checks and Step 2 review, eliminating personified dates, tables, or components. Preserve exact domain meanings, IDs, authority, and evidence limits without writing 40-word multi-clause sentences. Skip this pass on read-only `Review`, `Validate`, or brief interactive sketches. It requires no external writing skill.

## Investigate disputed premises

For a consequential disputed factual premise, inspect existing sources and use permitted read-only research tools (no specific provider or helper skill is required; never install a service or disclose private evidence merely to fill a gap). Compare credible explanations, apply [evidence rules](#proof-proportional-to-the-claim), keep unsupported claims unresolved with their dependent conclusions named, and continue independent preparation without inventing facts.

## Meaning and authority

Start from the problem, concrete activities, and intended outcome. Inspect governing instructions, requirements, domain definitions, ADRs, designs, contracts, and code. Check status and scope, not just citations, and resolve conflicts by authority rather than recency or convenience.

- Keep observed behavior, intended behavior, proposals, and accepted commitments distinct. Code, tests, and reviews never grant product or design acceptance.
- New governing artifacts and substantive changes require explicit human approval or scoped delegation before acceptance (permission to work autonomously does not delegate acceptance). Keep unapproved work `proposed` while independent preparation continues.
- Put each obligation in one owning artifact and link instead of copying it: requirements own outcomes, domain definitions own business meaning, ADRs own architectural choices, designs and API contracts own technical behavior, and execution plans own delivery order and proof.
- Write durable governing documents so they stay valid after the triggering chat and execution plan are archived. Translate prompt and rollout labels into durable domain or technical scope, let YAML front matter own lifecycle metadata instead of echoing it in prose, state each exclusion once in its owning section, and omit out-of-scope mechanics silently rather than adding genre disclaimers.
- Never invent defaults, thresholds, business decisions, or acceptance evidence to make a document appear complete.

## Useful explanations

Explain what a concept does, why it exists, who uses it, and what outcome it enables before giving mechanics or schemas. Keep practitioner-recognized generalizations grounded in sources, justify any proposed new term against its closest existing concept, and never coin numbered or lettered placeholders (`Tier 1`, `Bucket A`, `Category 2`) when a concrete name exists. Carry governing terms, source links, and open terminology questions in the handoff record rather than a second glossary; map engineering names explicitly without letting code redefine domain meaning.

## Actions, questions and scope

For each material unresolved finding, state the uncertainty, evidence, affected work, next action, and what settles it. Distinguish confirmed blockers from unverified risks and non-blocking improvements. Investigate repository facts and prepare concrete options with a recommendation before asking the user a decision question. One lead owns coordination; delegated specialists return findings to that lead, and standalone runs report and ask directly.

| Operation | Scope and limits |
| --- | --- |
| **Draft or Revise** | Edit only within authorized scope. Identifying an owning artifact does not authorize editing it; return proposed content when writes are unauthorized. |
| **Review** | Broad read-only professional judgment. Never silently repair, accept, or expand scope. |
| **Validate** | Bounded read-only check of named properties and directly affected consequences. |

Revisit work only for new evidence, changed inputs, or a concrete defect. Do not create extra ledgers, registries, or review stages beyond the existing operation output.

## Upstream changes and return checks

When an architectural choice introduces a new external boundary or separate persistent store, check whether new observable failure, retry, or recovery edge cases require updating upstream requirements and acceptance criteria rather than assuming they stay unchanged. When downstream work needs an upstream change, send the active lead the owning artifact, revision, status, needed change, blocked work, and resolution condition. The specialist returns actual content or a proposal, revision and acceptance status, what changed, and remaining uncertainty ("done" is insufficient). Before closing the finding, the originator or lead rechecks the returned content against the stated dependency and governing sources and links the result in the existing task record.

## Compare related representations

Run source, model, and contract consistency checks inside the active Draft, Revise, Review, or Validate work (`"Validate consistency"` runs bounded read-only Validate without repairs or a second coordinator):

1. Establish governing sources, revisions, and accepted, proposed, or as-built status.
2. Select comparisons around shared subjects, rules, interfaces, or dependencies rather than every pair.
3. Check agreement within a level and faithful refinement between levels so shared facts never demand incompatible outcomes and technical detail preserves governing constraints.
4. Trace revealing boundary and exception cases across those relationships. Report exact mismatches, impact, and owning-source corrections with a scoped conclusion (`consistent within examined scope`, `inconsistent`, or `unresolved`).

Reuse valid evidence when governing sources and content are unchanged. Recheck affected claims after edits and preserve required syntax, rendering, and reviewer checks.

## Proof proportional to the claim

Distinguish code (implemented logic), test source (defined checks), retained output (historical observations; a later rerun never proves an unrecorded run), and approved documents (intended behavior). Record inspected revisions, local changes, coverage, and limits. When code contradicts an approved source, report the discrepancy instead of rewriting the approved source to match code. Check deliverables against governing meaning, terminology, and a representative scenario. Review, acceptance, and implementation authority remain distinct.
