# Independent challenge

Before you write durable governing files, make substantive revisions, or deliver a complete chat proposal as ready for acceptance, run a fresh-context independent challenge. Start the challenge before you author final content so the reviewer frames the concern from sources first. When shaping requirements, domain meanings, or design options in chat, you may present key distinctions and a concise `unreviewed working draft` first to gather user direction.

## Select the review scope

- **Requires challenge:** Durable governing `Draft` or substantive `Revise` files and complete chat proposals delivered as ready for acceptance. Challenge applies to requirements, domain models, architecture, ADRs, technical contracts, substantive as-built recovery, and revisions that change outcomes, boundaries, guarantees, or verification obligations.
- **Interactive working draft fast path:** You may shape requirements, domain meanings, or design options interactively in chat before writing durable governing files or presenting a proposal ready for acceptance. Present key distinctions and a concise working draft labeled `unreviewed working draft` first to gather user direction. Run the full three-step independent challenge before you write or update durable governing files, or deliver a complete chat proposal as ready for acceptance.
- **Exempt:** Meaning-preserving editorial edits, small scoped clarifications that leave other clauses unchanged, exploratory discussion, and standalone Review or Validate. Standalone Review and Validate never recursively delegate.
- Review one coherent concern or bundle rather than each file separately. In combined requirements and design work, review requirements before freezing the design baseline.

## Assign responsibilities and dispatch

- The existing lead coordinates scope, permissions, dispatch, and handoff (and may also draft). Keep one writer per candidate and freeze content during review.
- The **reviewer** is a separate fresh context that did not author or edit the candidate. It runs the owning skill's read-only Review guidance and never edits, accepts business decisions, or spawns sub-reviews.
- Apply [model routing](model-selection.md), honoring explicit user choices and host support. The same model in a fresh context is valid. Pass project rules, permissions, and exclusions explicitly when creating the fresh reviewer:
  - In Codex, call `spawn_agent` with `fork_turns="none"`.
  - In Antigravity, call `invoke_subagent` with `TypeName: "research"`, or use read-only `"self"` when shell checks are needed.
  - In Claude Code, call `Agent`.

## Three-step exchange

1. **Source-only framing (before seeing the candidate):** Give the reviewer the user request, governing sources and revisions, accepted decisions, evidence, exclusions, and uncertainties while withholding the candidate and author narrative (name withheld paths in a shared checkout). Ask for a short framing note naming required outcomes, constraints, unresolved decisions, and ways a plausible draft could fail. Pass useful source questions to the drafter.
2. **Candidate challenge (with five mandatory probes):** Send the exact candidate (including uncommitted state), referenced sources, and bounded review scope to the reviewer. Before issuing a verdict, require the reviewer to report five brief `pass`, `fail`, or `n/a` probes with one-line evidence, plus any material findings (location, revealing case, consequence, and bounded fix or decision needed; emit a material finding for every failed probe and pass all material findings to the drafter):
   - **Real-input dry run:** Trace one or two real, non-synthetic examples through the proposed rules or algorithm to confirm the intended result under `Test representative cases` or `Compose an implementable contract`.
   - **Limits and scope honesty:** Flag any numeric cap, gate, or synthetic edge case without a measurement or hardware basis, accurate component scope, or real-data prevalence under `Compose an implementable contract` or `Test representative cases`.
   - **Agent-executability and completeness:** Check whether two implementers could make different choices on a branching or budgeted step, or treat an inline enum subset as the complete allowed set. Apply `Compose an implementable contract`, `Establish scope and obligations`, or `Check readability and independent comprehension`.
   - **Required and rendered views:** Name which priority-table views triggered in `Choose a technique for the question` or `Choose the semantic view`. Flag missing views or branches hidden in vague boxes under [independent model-coverage inspection](diagramming.md#independent-model-coverage-inspection), confirm whether rendered visual inspection ran under [four-layer diagram verification](diagramming.md#four-layer-diagram-verification), and check that any invoked [Elinvar or Z3 checks](diagramming.md#relational-and-numeric-model-checks) report real bounds, vacuity or unknown status, or unrun availability honestly.
   - **Cross-artifact and sibling parity:** Run [consistency comparison](principles.md#compare-related-representations) across related artifacts. Check sibling ADRs for contradictions under `Review an ADR`, sibling state models for consistent state versus closure-code conventions under `Concepts and operational terms`, and downstream designs or upstream requirements for staleness.
3. **Dispositions and focused correction check:** The drafter returns final content marking each material finding `corrected` (with actual change), `rejected` (with source-backed reasoning), or `unresolved` (with affected work and next action). The lead resolves disputes by governing sources, keeping unresolved business choices visible. If content changed substantively or material dispositions remain unchecked, send the final artifact and dispositions back to the same reviewer for one focused correction check.

## Limits and reporting

Default to one framing, one challenge, and one correction check; further rounds need a named remaining defect, material change, or user request. Reuse a qualifying review when content and sources still match. If no fresh reviewer is available or delegation is disallowed, return the work explicitly as unreviewed (never self-certify or install helpers) and keep any required review gate closed. State reviewer, model, inspected revision, probe outcomes, coverage, and limits in the operation result without creating a separate ledger.
