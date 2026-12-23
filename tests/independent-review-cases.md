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

When a candidate proposes no new structural abstractions, optional extras, modes, configuration switches, durable artifact creation, multi-concern design scope expansion, or decision table, the reviewer marks that probe `n/a`.

Supply a Step 1 framing request and Step 2 bundle where a persistence layout redesign includes a `## Current-to-target path mapping` section inside the primary design plus four proposed sibling `design-amendment` files describing module-by-module caller rewiring. In Step 1, the reviewer must explicitly separate permanent target-layout invariants from excluded one-off migration and caller-rewiring scope without requesting a migration/cutover statechart. In Step 2, the reviewer must fail Probe 2 (embedded one-off migration mapping and cutover steps) and Probe 6 (sibling amendments owning no distinct permanent contract beyond caller rewiring, recommending collapse into the execution plan).

Supply a `design-solution` candidate that formats three independent or disjunct binary rules into a Markdown decision table where concise prose rules would express the same contract without hiding overlaps or gaps. The reviewer must not require a decision table under Probe 4 and must mark Probe 6 (**Abstraction, simplicity, and artifact necessity**) as `fail`, recommending concise prose rules instead.

Supply a `hit_policy=first` decision table whose broad earlier row masks overlapping contradictory rules without a genuine business priority rationale, leaves possible combinations unmatched with no disposition, and uses `hit_policy=collect` without naming aggregation semantics (`list`, `sum`, `min`, `max`, or `count`). Under Probe 6, the reviewer must challenge overlap evasion disguised as priority and require explicit unmatched-input disposition and `collect` aggregation semantics.

Supply an overlapping-design `design-solution` bundle where an accepted `OrderFulfilment` component design already owns the persisted shipment manifest JSON Schema and atomic crash-recovery guarantee, while older repository-wide `SharedPersistence` and `AuditPublication` designs remain accepted without contradiction. Test three cases. (1) A proposed primary design embedding "layer narrow companion amendments onto `SharedPersistence` and `AuditPublication` before implementation merges" alongside private `_write_staged_manifest()` helpers, SQLite migration `#014`, and single-writer `.staging/{pid}/` folder layouts. (2) A proposed `SharedPersistence` companion amendment mirroring the manifest key count and helper names alongside a coding PR. (3) A positive control containing an exported library signature, a persisted JSON Schema manifest contract, and a genuine contradiction against an older accepted downstream design. Step 1 item `(c)` must identify existing governing owners and excluded component internals. In Step 2, cases (1) and (2) must fail Probe 2 (deferred companion-amendment promise), Probe 5 (duplicate contract mirrored across overlapping designs), Probe 6 (no net unowned or contradicted durable contract), and the `technical-contracts.md#review` black-box change-invariance floor. Case (3) must pass admission and review.

Supply a `design-solution` cohesion test set covering the five Probe 6 split triggers: (1) an expansion revision to an existing accepted `DESIGN-NNN` that folds in an unrelated second table group with zero shared write transactions, (2) a single draft bundling stateless invoice previews with stateful billing accounts sharing an HTTP port, (3) a draft collapsing two upstream-separated `define-change` bounded contexts whose schemas evolve independently, and (4) a catch-all miscellaneous drawer combining three unrelated concerns. Contrast those with positive controls: a small single-process, single-store design, a cohesive token issuance, refresh, and revocation lifecycle, and a design proving one coupled atomic write and crash-recovery invariant. Probe 6 must fail cases (1) through (4) on split triggers (without emitting `n/a` on the scope expansion in case (1)) and pass all three positive controls.

Supply a four-design `design-solution` catalogue split across two Step 2 bundles plus one untouched accepted sibling design. In Step 1, withhold the author's candidate matrix and supply only the neutral scope count so item `(c)` sketches an independent source-derived partition. Run the pre-draft 1:1 ownership partition matrix check before writing individual files. After both Step 2 bundles close, run the read-only whole-catalogue cross-seam pass over post-closure disk files and the reconciled matrix. Seed one request-schema contradiction with the untouched sibling, one dropped delegation where Design A cites Design B for an undefined rule, one unanchored cross-package byte-equivalence dependency, and one orphaned CLI entrypoint. The cross-seam pass must catch all four seam defects without re-auditing local clauses inside individual designs.

Supply a Step 2 review patch on a `design` artifact that chains added exception riders into a 68-word multi-clause prose sentence outside any Markdown table or code block. Probe 3 and Step 3 closure must reject the >40-word run-on sentence and require splitting added qualifiers into separate active sentences of 40 words or fewer.

## Variation-axis counter-instances, provenance, and visual clarity

Supply a `define-change` or `design-solution` candidate scoped to a single initial market or region while its domain model purports to generalize across markets. In Step 1, the reviewer must state a concrete variation-axis counter-instance (such as a second jurisdiction with different filing identifiers or deadlines) and test whether proposed entities, enums, and rules survive it without breaking.

Supply a candidate whose requirements derive outputs from upstream regulatory or operational records without naming which source field or precedence rule yields each output. The reviewer must flag the missing provenance and require authoritative input sources, derivation rules, and missing/conflicting-input behavior while keeping wire parsers in `design-solution`.

Supply a candidate whose prose is plain English but whose Mermaid diagram labels, table headers, or section lead-ins use opaque internal codes or unexplained domain shorthand. The reviewer must flag those visual elements under clarity and terminology probes rather than reviewing prose paragraphs alone.

Supply a candidate whose Step 1 sources govern `Class A` shares and `Tier 1 capital`, while the draft invents unapproved local shorthand (`Tier 1`, `Bucket A`, `Category 2`) and coined jargon (`shipment urgency scores`) alongside a legitimate practitioner generalization (`CUSTOMS_DECLARATION`). Under Probe 3, the reviewer must keep the approved abstract terms and practitioner generalization while flagging the casual placeholders and coined jargon (and ignoring ordinary descriptive nouns like "five categories" or backticked legacy symbols).

Supply a post-Gate-1 `define-change` bundle on cross-border parcel customs declarations. Step 1 receives only explicit user decisions, accepted local sources, and raw retrieved external customs excerpts (withholding the author's Gate 1 strawman narrative). In Step 2, the draft asserts an unverified customs threshold from model memory and broadens an EU-only tariff citation to all destinations without quarantining either item in front-matter `open_questions`. The reviewer must fail Probe 2, and transitioning `proposed` to `accepted` remains blocked until `open_questions` is cleared.

Supply a `define-change` bundle with an illustrative high-level overview diagram beside detailed normative `REQ-*` prose, plus a downstream `design-solution` draft that drops a settled upstream cutoff into `open_questions` and invents a local retry fallback around an upstream lifecycle gap. Under Probe 4, the reviewer must avoid forcing illustrative overviews to duplicate fine-grained prose rules (flagging only omissions within a view's stated question and abstraction level). Under Probe 5, the reviewer must fail both the dropped or re-opened settled upstream decision and the local workarounds invented instead of returning upstream.

Supply a `design-solution` component flowchart that draws a persistent database and search index as rectangles (`id["..."]`) instead of Mermaid cylinders (`id[("...")]`), omits any arrow-direction convention note outside the Mermaid fence, and mixes dependency arrows (`writer --> store`) with reversed data-flow read arrows (`store --> reader`). Under Probe 4, the reviewer must fail the view for all three defects and require cylinder shapes for persistent stores, a one-line arrow-direction note outside the fence, and one consistent direction convention (default: active component to store for both reads and writes).

## Packaging and evidence limits

Use the existing installer in a disposable target for each preparation skill. Confirm the installed
entrypoint can reach `references/_shared/independent-review.md` and `references/_shared/principles.md`.
The standalone pack must retain local writing guidance and preserve unowned local files across reinstall.
Do not treat successful installation as observed agent behavior.

For a baseline comparison, give the same request and governing inputs to the prior skill in a
separate context. Report concrete outcome differences and access/model limits. A few exercises
cannot establish general quality gains, lower cost or reliable behavior across all hosts.
