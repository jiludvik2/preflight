# Working principles

Use the smallest set of explanations, decisions, and contracts that lets the next person or agent
act correctly without turning a bounded change into a document-production exercise.

## Writing skills

Apply the local [writing guidance](writing.md) when authoring or reviewing prose, requirements,
domain models, architecture, designs, contracts, and inquiry results. It is bundled in this package
and requires no separate writing skill. Preserve repository formats, technical meaning, permission
boundaries, and evidence limits; writing review adds no separate document or approval round.

## Investigate disputed premises

For a consequential disputed factual premise, inspect existing sources and use permitted read-only
research tools (no specific provider or helper skill is required; never install a service or
disclose private evidence merely to fill a gap). State the claim, compare credible explanations,
apply [evidence rules](#proof-proportional-to-the-claim), keep unsupported claims unresolved with
their dependent conclusions named, and continue independent preparation without inventing facts.

## Meaning and authority

Start from the problem, concrete activities, and intended outcome. Inspect governing sources, their
status, and exclusions; resolve conflicts by authority (never newest or easiest). Keep observed
behavior, intended behavior, proposals, and accepted commitments strictly distinct—implementation
evidence, reviews, or downstream use never grant acceptance. New governing artifacts and
substantive changes remain `proposed` until explicitly approved (or covered by explicit delegated
acceptance; permission to work autonomously does not delegate acceptance).

Keep one owner per obligation and cite rather than restate:
- Requirements → required outcomes
- Domain definitions → business meaning
- ADRs → architectural choices
- Designs & API contracts → technical behavior
- Execution plans → delivery order and proof

## Useful explanations

Explain what a central concept does, why it exists, who uses it, and which outcome it enables
before its mechanics or schemas. Reuse established practitioner terminology; justify any material
new or renamed term against the closest existing concept. When handing off work, carry governing
terms, scoped meanings, links, and open wording questions in the existing task record or operation
result (no second glossary). Code or wire names may differ when mapped clearly—never rename
silently to force agreement.

## Actions, questions and scope

For every material unresolved finding, state: uncertainty, evidence, affected work, next action,
and what settles it—distinguishing confirmed blockers from unverified risks and non-blocking notes.
Perform authorized repository inspection and proposal drafting before asking user questions; genuine
questions supply context, options, consequences, and a supported recommendation.

Respect the requested operation:
- **Draft / Revise:** edit only within authorized scope (identifying an owning artifact does not
  authorize editing it).
- **Review:** broad professional judgment, strictly read-only.
- **Validate:** check named properties and directly affected consequences, strictly read-only.

## Upstream changes and return checks

When downstream work needs an upstream change, send an actionable request (owning artifact,
revision/status, needed change, blocked work, closure condition) to the active lead. The receiving
specialist returns actual changed/proposed content, revision, acceptance status, and remaining
uncertainty—never just "done." Before closing the finding, recheck the returned content against
the original dependency; link results in the existing task record without creating a second tracker.

## Compare related representations

Consolidate source, model, and contract checks into the active operation (no separate stage or
reviewer):
- **Draft:** governing sources, selected views, and materially related views.
- **Substantive Revise:** changed meaning and affected dependencies across the integrated concern.
- **Review / Validate:** read-only within requested scope (`"Validate consistency"` checks supplied
  docs without editing or repairing).
- **Editorial change:** wording/presentation only, without reopening settled semantics.

Steps: (1) establish governing sources, revisions, and status (distinguishing deliberate proposals
from contradictions); (2) compare along shared subjects, rules, interfaces, states, timing, and
boundaries; (3) check internal agreement and faithful cross-level refinement (separating
requirements coverage from internal coherence); (4) trace revealing boundary/exception cases and
report scoped conclusions (`consistent within examined scope`, `inconsistent`, `unresolved`) with
exact locations and owning-source fixes. Reuse valid unchanged checks; never fabricate scores or
certificates.

## Proof proportional to the claim

Distinguish implemented code, test source, recorded execution output, and approved intent (a later
rerun never proves an unrecorded historical run). Record inspected revisions, coverage, and limits.
If code contradicts an accepted governing source, report the discrepancy via the upstream-change
mechanism—never rewrite accepted sources to match code. Check domain-facing docs/code for conflated
concepts, verify every explicit deliverable, and keep review completion, acceptance, and
implementation authority strictly separate.
