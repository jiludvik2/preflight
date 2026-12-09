# Independent challenge

Before you write durable governing files, make substantive revisions, or deliver a complete chat proposal as ready for acceptance, run a fresh-context independent challenge. Start the challenge before you author final content so the reviewer frames the concern from sources first. When shaping requirements, domain meanings, or design options in chat, you may present key distinctions and a concise `unreviewed working draft` first to gather user direction.

## Select the review scope

- **Requires challenge:** Durable governing `Draft` or substantive `Revise` files and complete chat proposals delivered as ready for acceptance. Challenge applies to requirements, domain models, architecture, ADRs, technical contracts, substantive as-built recovery, and revisions that change outcomes, boundaries, guarantees, or verification obligations.
- **Interactive working draft fast path:** You may shape requirements, domain meanings, or design options interactively in chat before writing durable governing files or presenting a proposal ready for acceptance. Present key distinctions and a concise working draft labeled `unreviewed working draft` first to gather user direction. Run the full three-step independent challenge before you write or update durable governing files, or deliver a complete chat proposal as ready for acceptance.
- **Exempt:** Meaning-preserving editorial edits, small scoped clarifications that leave other clauses unchanged, exploratory discussion, and standalone Review or Validate. Standalone Review and Validate never recursively delegate.
- Review one coherent concern or bundle rather than each file separately. In combined requirements and design work, review requirements before freezing the design baseline.

## Assign responsibilities and dispatch

- The existing lead coordinates scope, permissions, dispatch, and handoff (and may also draft). Keep one writer per candidate and freeze content during review.
- **Overlap Step 1 with drafting and reuse the reviewer:** Launch the fresh reviewer for Step 1 source-only framing as drafting starts (while withholding candidate paths/text), then keep that same live reviewer conversation across Steps 1 to 3 (`send_message` in Antigravity, `send_input` in Codex, resume in Claude Code) instead of cold-starting a second reviewer.
- **Pre-bundle context and keep reviewer reads lean:** Pass exact governing source paths/revisions, bounded review scope, candidate diff or path in Step 2, and deterministic script results ([check_artifact.py](check_artifact.py), [check_mermaid.py](check_mermaid.py), [check_decision_table.py](check_decision_table.py)). Instruct the reviewer to load only `independent-review.md#three-step-exchange`, the single owning review checklist section, and the supplied files (skipping `model-selection.md`, `execution-handoff.md`, and `artifacts.md` examples).
- The **reviewer** is a separate fresh context that did not author or edit the candidate. It runs the owning skill's read-only Review guidance and never edits, accepts business decisions, or spawns sub-reviews.
- Apply [model routing](model-selection.md) (including its fast path), honoring explicit user choices and host support. The same model in a fresh context is valid. Pass project rules, permissions, and exclusions explicitly when creating the fresh reviewer:
  - In Codex, call `spawn_agent` with `fork_turns="none"`.
  - In Antigravity, call `invoke_subagent` with `TypeName: "research"`, or use read-only `"self"` when shell checks are needed.
  - In Claude Code, call `Agent`.

## Three-step exchange

1. **Source-only framing (overlap with drafting):** Give the reviewer the user request, governing sources and revisions, accepted decisions, evidence, exclusions, and uncertainties while withholding the candidate and author narrative (name withheld paths in a shared checkout). Ask for a short framing note naming required outcomes, constraints, unresolved decisions, and ways a plausible draft could fail. Reconcile useful source questions into the draft before freezing for Step 2.
2. **Candidate challenge (with six mandatory probes):** Send the exact frozen candidate (including uncommitted state), deterministic checker outputs, and bounded review scope to the same reviewer. Before issuing a verdict, require six brief `pass`, `fail`, or `n/a` probes with one-line evidence, plus any material findings (location, revealing case, consequence, and bounded fix or decision needed; emit a material finding for every failed probe):
   - **Real-input dry run:** Trace one or two real, non-synthetic examples through the proposed rules or algorithm to confirm the intended result.
   - **Limits and scope honesty:** Flag any numeric cap, gate, or synthetic edge case without a measurement or hardware basis, accurate component scope, or real-data prevalence.
   - **Agent-executability and completeness:** Check whether two implementers could make different choices on a branching or budgeted step, or treat an inline enum subset as the complete allowed set.
   - **Required and rendered views:** Name which priority-table views triggered. Flag missing views or vague boxes under [independent model-coverage inspection](diagramming.md#independent-model-coverage-inspection), report whether Layer 3 visual layout inspection ran, and confirm invoked [deterministic or Elinvar/Z3 checks](diagramming.md#relational-and-numeric-model-checks) report real bounds, vacuity or unknown status, and availability honestly.
   - **Cross-artifact and sibling parity:** Run [consistency comparison](principles.md#compare-related-representations) across related artifacts. Check sibling ADRs for contradictions, sibling state models for consistent state versus closure-code conventions, and downstream designs or upstream requirements for staleness.
   - **Abstraction and simplicity justification:** For each proposed layer, component, adapter, mode, or configuration flag, ask what concrete caller or recovery burden fails if you delete it or collapse it into a direct call. Emit `fail` when an abstraction adds indirection without owning distinct invariants, failure isolation, or caller relief, and `n/a` when the candidate proposes no new structural abstractions.
3. **Dispositions and conditional closure check:** Return final content marking each material finding `corrected`, `rejected` (with source-backed reasoning), or `unresolved` (with affected work and next action), resolving disputes by governing sources. **Skip the Step 3 reviewer round** when Step 2 returns zero material findings or only mechanical/editorial fixes leaving obligations, boundaries, and dispositions unchanged; otherwise send final content and dispositions back to the same reviewer for one focused closure check.

## Limits and reporting

Default to one framing, one challenge, and one correction check; further rounds need a named remaining defect, material change, or user request. Reuse a qualifying review when content and sources still match. If no fresh reviewer is available or delegation is disallowed, return the work explicitly as unreviewed (never self-certify or install helpers) and keep any required review gate closed. State reviewer, model, inspected revision, probe outcomes, coverage, and limits in the operation result without creating a separate ledger.
