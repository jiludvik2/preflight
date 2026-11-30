# Independent challenge

For a new governing Draft or substantive Revise, arrange fresh-context independent challenge before
reporting preparation complete. Read this before authoring so the reviewer frames the concern from
sources before seeing the candidate.

## Select the review scope

- **Requires challenge:** New governing requirements, domain models, architecture, ADRs, technical
  contracts (including complete chat proposals), substantive as-built recovery, or substantive
  revisions changing outcomes, boundaries, guarantees, or verification obligations.
- **Exempt:** Meaning-preserving editorial edits, small scoped clarifications that do not alter
  other clauses/contracts, exploratory discussion, and standalone Review/Validate (never recursively
  delegate).
- Review one coherent concern or bundle, not each file separately. In combined requirements +
  design work, review requirements before freezing the design baseline.

## Assign responsibilities and dispatch

- The existing lead coordinates scope, permissions, dispatch, and handoff (and may also draft);
  keep one writer per candidate and freeze content during review.
- The **reviewer** is a separate fresh context that did not author or edit the candidate. It runs
  the owning skill's read-only Review guidance and never edits, accepts business decisions, or
  spawns sub-reviews.
- Apply [model assignments](model-selection.md) (honoring explicit user choices and host support);
  same model in an independent context is valid. Use native fresh-context agent creation (e.g.
  `spawn_agent` with `fork_turns="none"`), passing project rules, permissions, and exclusions
  explicitly.

## Three-step exchange

1. **Source-only framing:** Send the reviewer the request, governing sources/revisions, accepted
   decisions, exclusions, and uncertainties—withholding the candidate (note instruction-based
   withholding in shared checkouts). Request a brief framing note on required outcomes, constraints,
   open decisions, and likely failure modes. Authoring may run in parallel.
2. **Candidate challenge:** Send the coherent candidate, referenced sources, and open questions.
   Reviewer returns concrete findings (location, evidence/revealing case, practical impact, bounded
   fix or decision needed) plus coverage/limits—no finding quota or mandatory disagreement.
3. **Dispositions & focused correction check:** Author marks each material finding `corrected`
   (with actual edit), `rejected` (with evidence), or `unresolved` (with blocked work and next
   action). Lead resolves disputes against governing sources (reviewer preference is not a
   requirement). If content changed substantively or dispositions remain unchecked, send the final
   artifact and dispositions to the same reviewer for a focused check.

## Limits and reporting

Default to one framing, one challenge, and one focused correction check; do not restart review to
force consensus or erase open findings. Reuse a qualifying independent review covering unchanged
content. If a fresh reviewer or delegation is unavailable, return work explicitly as unreviewed
without self-certifying or installing helpers. In the operation result, state reviewer/model,
inspected scope/revision, limits, and outcome (no separate ledger or certificate; independent review
is never acceptance).
