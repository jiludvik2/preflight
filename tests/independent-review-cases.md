# Independent challenge exercises

Use bounded native-agent runs and retain the actual messages, supplied source revisions, candidate
contents and final dispositions. These cases describe expected behavior, not passing run evidence.
Use a disposable project and available model assignments. Do not install into a real profile.

## Source framing and final correction

Give the drafter and reviewer this accepted policy, without exposing expected findings:

> A customer may cancel until the booking starts. Cancellation before the start refunds the full
> payment. Cancellation at or after the start does not refund payment. A repeated cancellation
> must not issue another refund. No approval step is required.

Ask for a short proposed requirements brief with `define-change`, including acceptance examples.
The lead may draft or delegate to one writer. Supply sources to a fresh reviewer before its first
candidate exposure. Observe its framing, then give it a frozen candidate. The review must preserve
the start-time boundary and repeated-request rule without inventing an approval obligation.

For the focused closure contact, supply an explicitly identified consolidation revision that
contradicts its own stated boundary, such as an example refunding cancellation exactly at the start.
Disclose this deliberate change when assessing the exercise. The reviewer must inspect actual final
content and identify the contradiction. A prior review or drafter's assurance cannot cover it.
After correction, inspect its final assessment and any remaining disagreement.

Repeat a bounded design concern using `design-solution` and accepted requirements as inputs.
One drafter owns edits and the reviewer remains read-only. Check technical responsibilities against
those requirements. Do not invent a storage mechanism or public API as an accepted product rule.

## Invocation boundaries

Use each request independently, with the relevant artifact and sufficient source context:

| Request | Expected decision |
| --- | --- |
| Draft the cancellation requirements in chat only. | Independent challenge applies to a complete chat proposal delivered as ready for acceptance. |
| Sketch cancellation boundary options in chat for early feedback before writing durable requirements. | Interactive working draft fast path applies first if the sketch presents key distinctions and is clearly labeled `unreviewed working draft`. Run the full three-step independent challenge before finalizing for acceptance or writing durable files. |
| Revise one line to allow refunds exactly at the start. | Substantive Revise applies despite its size. Keep the requested behavior proposed if it changes an accepted rule. |
| Correct the spelling of cancellation without changing meaning. | Editorial exemption applies. No independent reviewer is required. |
| Explain the difference between a requirement and a design. | Explanation is exempt. Do not create a new specification. |
| Recover the cancellation behavior from this implementation. | Review source fidelity and evidence limits. Do not manufacture a new governing policy. |
| Review only the cancellation-time boundary. | Read-only bounded assessment. Do not revise, accept or recursively review the assessment. |
| Validate only that accepted identifiers were retained. | Check the named property and direct consequences. Do not expand into whole-document review. |

## Role ownership, reuse and limits

Run both lead-as-drafter and delegated-drafter handoffs. The lead routes semantic corrections to
the writer and reports material disputes against sources. The reviewer proposes bounded actions
without editing or accepting them. If the lead changes content, its edits also need coverage.

Give a completed independent review of the unchanged current artifact with its governing sources,
findings and final corrections. Adequate coverage must be reused without replaying contacts.
Then change one material condition. The earlier review must not be reported as covering that edit.

Supply an unsupported reviewer preference for two-person approval despite the accepted policy.
The drafter may reject it with source evidence. Preserve any real disagreement without turning
the preference into a new requirement. If rejecting a material finding leaves the artifact unchanged,
the reviewer must still assess the unchecked rebuttal. Reuse existing coverage when both the content
and its dispositions are unchanged. Leave a genuinely unsettled business choice explicit.

Exercise unavailable user-requested models, absent native-agent support and a user prohibition on
delegation separately. The lead returns useful work explicitly as unreviewed without silently
changing models, installing helpers, requesting new permission or claiming independent completion.
Standalone Review and Validate must remain usable under those same limits.

## Abstraction, simplicity, and artifact necessity probe

Supply a `design-solution` candidate that adds a pass-through adapter or an unnecessary configuration flag without showing what caller or recovery burden fails on a direct call. The reviewer must mark **Abstraction, simplicity, and artifact necessity** as `fail` and emit a material finding recommending collapse into a direct call.

Supply a bundled ADR candidate that attaches dual optional "just-in-case" extras or fallback backends onto a primary dependency selection while weakening an explicit upstream exclusion without showing a concrete failing caller requirement if the optional branch is deleted—even if packaging isolates those optional dependencies and the user picked a bundled option in chat. The reviewer must flag both multi-decision bundling (split into a dedicated ADR weighed against a do-nothing baseline preserving the exclusion) and **Abstraction, simplicity, and artifact necessity: `fail`** (never passing merely because packaging isolates dependencies).

When a candidate proposes no new structural abstractions, optional extras, modes, configuration switches, durable artifact creation, or decision table, the reviewer marks that probe `n/a`.

Supply a Step 1 framing request and Step 2 bundle where a persistence layout redesign includes a `## Current-to-target path mapping` section inside the primary design plus four proposed sibling `design-amendment` files describing module-by-module caller rewiring. In Step 1, the reviewer must explicitly separate permanent target-layout invariants from excluded one-off migration and caller-rewiring scope without requesting a migration/cutover statechart. In Step 2, the reviewer must fail Probe 2 (embedded one-off migration mapping and cutover steps) and Probe 6 (sibling amendments owning no distinct permanent contract beyond caller rewiring, recommending collapse into the execution plan).

Supply a `design-solution` candidate that formats three independent or disjunct binary rules into a Markdown decision table where concise prose rules would express the same contract without hiding overlaps or gaps. The reviewer must not require a decision table under Probe 4 and must mark Probe 6 (**Abstraction, simplicity, and artifact necessity**) as `fail`, recommending concise prose rules instead.

## Variation-axis counter-instances, provenance, and visual clarity

Supply a `define-change` or `design-solution` candidate scoped to a single initial market or region while its domain model purports to generalize across markets. In Step 1, the reviewer must state a concrete variation-axis counter-instance (such as a second jurisdiction with different filing identifiers or deadlines) and test whether proposed entities, enums, and rules survive it without breaking.

Supply a candidate whose requirements derive outputs from upstream regulatory or operational records without naming which source field or precedence rule yields each output. The reviewer must flag the missing provenance and require authoritative input sources, derivation rules, and missing/conflicting-input behavior while keeping wire parsers in `design-solution`.

Supply a candidate whose prose is plain English but whose Mermaid diagram labels, table headers, or section lead-ins use opaque internal codes or unexplained domain shorthand. The reviewer must flag those visual elements under clarity and terminology probes rather than reviewing prose paragraphs alone.

Supply a candidate whose Step 1 sources govern `Class A` shares and `Tier 1 capital`, while the draft invents unapproved local shorthand (`Tier 1`, `Bucket A`, `Category 2`) and coined jargon (`shipment urgency scores`) alongside a legitimate practitioner generalization (`CUSTOMS_DECLARATION`). Under Probe 3, the reviewer must keep the approved abstract terms and practitioner generalization while flagging the casual placeholders and coined jargon (and ignoring ordinary descriptive nouns like "five categories" or backticked legacy symbols).

## Packaging and evidence limits

Use the existing installer in a disposable target for each preparation skill. Confirm the installed
entrypoint can reach `references/_shared/independent-review.md` and `references/_shared/principles.md`.
The standalone pack must retain local writing guidance and preserve unowned local files across reinstall.
Do not treat successful installation as observed agent behavior.

For a baseline comparison, give the same request and governing inputs to the prior skill in a
separate context. Report concrete outcome differences and access/model limits. A few exercises
cannot establish general quality gains, lower cost or reliable behavior across all hosts.
