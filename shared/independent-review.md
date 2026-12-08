# Independent challenge

For a new governing Draft or substantive Revise, run fresh-context independent challenge before reporting preparation complete. Start before authoring so the reviewer frames the concern from sources before seeing the candidate.

## Select the review scope

- **Requires challenge:** New governing requirements, domain models, architecture, ADRs, technical contracts (including complete chat proposals), substantive as-built recovery, or revisions changing outcomes, boundaries, guarantees, or verification obligations.
- **Exempt:** Meaning-preserving editorial edits, small scoped clarifications that leave other clauses unchanged, exploratory discussion, and standalone Review or Validate (never recursively delegate).
- Review one coherent concern or bundle rather than each file separately. In combined requirements and design work, review requirements before freezing the design baseline.

## Assign responsibilities and dispatch

- The existing lead coordinates scope, permissions, dispatch, and handoff (and may also draft). Keep one writer per candidate and freeze content during review.
- The **reviewer** is a separate fresh context that did not author or edit the candidate. It runs the owning skill's read-only Review guidance and never edits, accepts business decisions, or spawns sub-reviews.
- Apply [model assignments](model-selection.md) (honoring explicit user choices and host support); the same model in a fresh context is valid. Use native fresh-context agent creation (for example `spawn_agent` with `fork_turns="none"`), passing project rules, permissions, and exclusions explicitly.

## Three-step exchange

1. **Source-only framing (before seeing the candidate):** Give the reviewer the user request, governing sources and revisions, accepted decisions, evidence, exclusions, and uncertainties while withholding the candidate and author narrative (name withheld paths in a shared checkout). Ask for a short framing note naming required outcomes, constraints, unresolved decisions, and ways a plausible draft could fail. Pass useful source questions to the drafter.
2. **Candidate challenge (with five mandatory probes):** Send the exact candidate (including uncommitted state), referenced sources, and bounded review scope to the reviewer. Before issuing a verdict, require the reviewer to report five brief `pass`, `fail`, or `n/a` probes with one-line evidence, plus any material findings (location, revealing case, consequence, and bounded fix or decision needed; emit a material finding for every failed probe and pass all material findings to the drafter):
   - **Real-input dry run:** Trace one or two real, non-synthetic examples through the proposed rules or algorithm to confirm they produce the intended result.
   - **Limits and scope honesty:** Flag any numeric cap, gate, or synthetic edge case lacking a measurement or hardware basis, accurate component scope, or real-data prevalence.
   - **Agent-executability and completeness:** Check whether two implementers could make different choices on a branching or budgeted step, or treat an inline enum subset as the complete allowed set.
   - **Required and rendered views:** Name which priority-table views triggered, flag missing views or branches hidden in vague boxes, and confirm whether rendered visual inspection ran.
   - **Cross-artifact and sibling parity:** Check sibling ADRs for contradictions, sibling state models for consistent state versus closure-code conventions, and downstream designs or upstream requirements for staleness.
3. **Dispositions and focused correction check:** The drafter returns final content marking each material finding `corrected` (with actual change), `rejected` (with source-backed reasoning), or `unresolved` (with affected work and next action). The lead resolves disputes by governing sources, keeping unresolved business choices visible. If content changed substantively or material dispositions remain unchecked, send the final artifact and dispositions back to the same reviewer for one focused correction check.

## Limits and reporting

Default to one framing, one challenge, and one correction check; further rounds need a named remaining defect, material change, or user request. Reuse a qualifying review when content and sources still match. If no fresh reviewer is available or delegation is disallowed, return the work explicitly as unreviewed (never self-certify or install helpers) and keep any required review gate closed. State reviewer, model, inspected revision, probe outcomes, coverage, and limits in the operation result without creating a separate ledger.
