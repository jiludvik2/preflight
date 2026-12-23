# Architectural decisions

Keep repository ADR locations, IDs, metadata, and lifecycle conventions. Use the required [section structure](#the-whole-adr) for new ADRs and substantive revisions of unaccepted proposals. Report a conflicting governing repository format before you draft, instead of departing from either silently. Meaning-preserving edits need no format migration, and accepted ADR history is immutable.

Before you allocate an ADR ID, state the decision question and credible alternatives. Propose a new ADR sparingly, only when three conditions hold (unless repository policy, explicit user request, or historical recovery requires one).

1. The choice is hard to reverse.
2. The choice would surprise a future reader without context.
3. The choice is a real trade-off between credible alternatives.

Group commitments that jointly establish one choice under one ADR. Keep independently decidable choices separate.

A direct Draft may record an already settled choice without reopening option analysis. Selecting a bundled or hedged option in chat does not exempt a draft from ADR atomicity, non-decision, or exclusion-weakening checks. Split independently decidable choices and resolve or reject optional hedges before you author. For an unsettled choice, frame the question, criteria, credible alternatives, evidence, and trade-offs, and recommend without accepting. Persist detailed assessments in supporting files linked from the ADR instead of copying them inline.

Follow [artifact conventions](../../../shared/artifacts.md) for ADR identity and immutability. Revise unaccepted proposals under their existing ID. When you replace an accepted ADR, carry all retained settled commitments into the replacement (without burying design-level side notes in the ADR) or cite a continuing authority. Citing the superseded ADR alone does not keep its rules active. ADRs drive designs, never the reverse. Do not let a current design constrain an architectural decision. Check accepted ADRs for contradictions and downstream designs for staleness before you finish. Distinguish historical evidence (prototypes, designs considered) from governing dependencies. Implementing designs cite the ADR instead of requiring the ADR to list them.

## Technology authority

Follow repository ADR policy first. Otherwise, a main technology is a runtime, framework, storage or processing engine, parser, validation system, or acquisition, browser, build, or deployment tool. It counts when it supplies a material capability or operating constraint, including consequential production fallbacks. Test-only tools, transitive dependencies, incidental helpers, unadopted experiments, and routine upgrades do not automatically require ADRs.

For each new or materially changed main technology role, verify coverage by mapping technology, role, and scope to the governing ADR. Search ADRs by name, capability, role, and scope. A new role is not covered merely because the package name matches. Missing or still-proposed required ADR coverage blocks dependent implementation, not proposal work. An accepted design never substitutes for a required ADR.

When a repository maintains a persistent technology-to-ADR index, place it in the ADR index (for example `docs/decisions/README.md` or `adr/README.md`), never inside `ARCH-NNN`. Link technology roles to governing ADR IDs without duplicating lifecycle statuses (`proposed`, `accepted`, `superseded`) already tracked in ADR front matter or the repository's ADR index table.

Distinguish adoption evidence from rationale.

- "Not adopted" means absent from inspected production scope.
- "Rejected" requires a recorded decision.
- "Replaced" requires a successor in that role.
- "Abandoned" requires evidence that work stopped.
- "Experimental" means limited to that scope.

Omit exact versions from ADRs unless they are architecturally relevant.

## Recover an earlier decision

Separate evidence of adoption from evidence of why it happened. Preserve attributable reasoning, label supported reconstruction, and leave undocumented rationale and excluded alternatives unknown. An implementation feature proves adoption, not selection criteria. Do not reopen option analysis, invent verification rules, or backdate a present decision to retain or replace the choice.

## Choose which rules belong in a present proposal

Apply this ownership test when you propose a new or changed governing decision, including a present decision to retain an existing approach.

| What a statement decides | Normal owner |
| --- | --- |
| Required user-visible outcome | Requirements |
| Business meaning, identity, grain, or lifecycle meaning | Domain definition |
| Authority for a named result | ADR, result authority |
| Component ownership, dependency direction, or trust boundary | ADR, component boundary (contested, hard-to-reverse choices meeting the three-part admission bar. `ARCH-NNN` owns the complete integrated decomposition map.) |
| System-wide operating model or architectural consistency guarantee | ADR, operating model |
| Foundational technology and its role | ADR, technology role |
| Cross-boundary interface, persisted schema, externally observable algorithm, or recovery invariant | Technical design |
| HTTP operation, wire schema, status, error, or compatibility detail | API contract |
| Encapsulated module structure, private helpers, delivery order, migration execution, or test paths | Pre-code sketch, plan, or code |

Write one independently assessable obligation per statement and cite existing accepted owners instead of reissuing their rules. Before you admit a rule into `## Decision`, establish five facts. State its ADR category, selected property and scope, a concrete excluded alternative, why it belongs to the same approval decision, and whether it is new or inherited. If you cannot establish those facts, route the rule to its owner or leave it unresolved.

Test each admitted rule against the choice. Route a rule to its owner if it can change while the choice, role, scope, and outcome remain intact. Keep a commitment only if omitting it could defeat the architectural outcome while other rules hold. Route replaceable cross-boundary contracts to design and encapsulated internal mechanics to pre-code sketches or code. Apply the same split test to any secondary capability, optional backend, or sub-decision. If it can be rejected, deferred, or redesigned independently, split it into its own ADR with its own `## Alternatives` table and do-nothing baseline. Importance, security, reliability, or change cost alone do not admit a rule into an ADR. On Draft and substantive Revise, record the obligation-routing check briefly in working output or the operation result.

## Boundary examples

- Selecting a PDF parser for local conversion can preserve local execution, without deciding admission policy, parser-result fields, or provider ownership.
- Selecting atomic all-or-nothing publication is an operating-model decision. Persisted checkpoint schemas and crash-recovery invariants belong in technical design. Single-writer staging names and retry commands stay in pre-code sketches, code, or runbooks.
- Selecting an authentication authority or API versioning strategy can be architectural. Routes, schemas, and error bodies stay in the API contract.
- Selecting a provider's evidence as authority for a scoped result can be architectural. Exact predicates, unknown handling, and timestamps remain domain or design concerns.

## The whole ADR

Use these exact eight level-two headings in this order. Keep every section. Subsections are allowed, but additional level-two sections are not.

| Heading | Purpose |
| --- | --- |
| `## Context` | Explain the problem, scope, existing constraints, and concepts needed to understand the choice. Note a triggering earlier decision (distinct from superseding it) and, on a superseding ADR, state why the prior choice was overturned. |
| `## Requirements` | State supported, solution-independent selection criteria. Cite existing requirements instead of redefining them or importing nearby workflow policy. |
| `## Alternatives` | Explain credible options and compare their relevant capabilities, costs, and limitations against the requirements. Distinguish incumbent or user-nominated options from agent-proposed options when provenance matters. |
| `## Decision` | State the proposed or accepted architectural choice, its role, and its scope. |
| `## Justification` | Explain why the selected option fits the requirements better than the alternatives. Distinguish evidence, assumptions, and unresolved limitations. Keep recommendation provenance separate from acceptance authority. |
| `## Consequences` | Explain the benefits, costs, limitations, and follow-up created by the choice. Do not introduce unrelated authority or additional decisions. |
| `## Verification` | State what observations establish implementation of the admitted decision commitments and when verification is needed. |
| `## References` | Identify load-bearing premises separately from incidental background links or benchmarks. |

`## Alternatives` explains the options and `## Justification` explains the selection. Nominating options is itself a framing choice, so distinguish incumbent or user-nominated options from agent-proposed options in `## Alternatives` when provenance matters so reviewers scrutinise the choice set as well as the winning rationale. Keep recommendation provenance distinct from acceptance authority (optionally recording `recommended_by` in front matter without treating it as approval). When an earlier decision occasioned this choice (without being overturned by it), add a short `## Context` line (for example, *"Triggered by `ADR-NNN`..."*); note that `check_artifact.py --cross-check` will flag that body citation as stale if the triggering ADR is later superseded, prompting an impact check. On a superseding ADR, state plainly in `## Context` whether the prior choice was overturned due to a **flawed premise or scrutiny gap** versus **changed requirements or external constraints** (`supersession_reason` is valid only on the old `status: superseded` ADR). In `## References`, separate **load-bearing premises** (earlier decisions or unchallenged preconditions taken as given without re-checking; optionally list governing IDs or paths in front-matter `premises` for `--cross-check` gating) from background reading or benchmarks, and quarantine any still-`proposed` upstream decision premise in front-matter `open_questions` so the ADR cannot be accepted before its premise settles. For technology choices, explain what each named option does in this decision. When an option combines libraries, explain their roles and why they form a credible candidate set. A package list alone is neither a comparison nor a justification. Compare what each option actually delivers on tested evidence. Do not override a benchmark winner with hypothetical custom code you have not built. Do not mandate a dependency without proving a concrete capability gap over existing tools.

Make a real, self-contained decision in `## Decision`. State what is decided directly in domain or architectural terms, never as amending, narrowing, or refining another ADR or requirement. Place cross-ADR modifications, narrowings, supersessions, and downstream impacts strictly in `## Consequences`. Reject future-tense escape clauses that pre-authorise alternative libraries or adapters ("or Y later if needed"). Reject present-tense "optional just-in-case" non-decisions (optional package extras, secondary fallback backends, runtime precedence ladders, or host-dependent modes that lack a concrete failing caller requirement). Weakening an explicit upstream exclusion requires its own dedicated ADR weighed directly against keeping the exclusion intact. If a later check exposes a genuine capability gap, block on it or open a new or superseding ADR. Never copy structure from legacy sibling ADRs without passing `check_artifact.py`. Start from the minimal atomic skeleton below.

```markdown
---
type: adr
id: ADR-NNNN
status: proposed
---
# <Decision problem and scope>
## Context
<Problem, constraints, and scope of this single choice.>
## Requirements
<Solution-independent selection criteria.>
## Alternatives
| Option | Summary | Main trade-offs |
| --- | --- | --- |
| 1. <Selected option> | ... | ... |
| 2. <Keep status quo / do nothing> | ... | ... |
## Decision
`ADR-NNNN-D1` MUST: **<Direct statement of what is decided and its exact scope boundary.>**
## Justification
<Why Option 1 beats Option 2 on demonstrated evidence.>
## Consequences
- <Modifications, narrowings, or supersessions of prior ADRs and downstream model or design impacts.>
## Verification
- <Observation proving the decision holds and when it runs.>
## References
- <Load-bearing premises (and optional front-matter `premises` IDs/paths), separated from background reading.>
```

Optional ADR front-matter keys `premises` (nonempty list of governing document IDs or paths), `recommended_by` (scalar string; never acceptance authority), and `supersedes` follow [default front matter](../../../shared/artifacts.md#default-front-matter).

For [historical recovery](#recover-an-earlier-decision), retain the headings and state evidence gaps without inventing alternatives or rationale. A settled choice does not need new option analysis merely to fill the sections.

In `## Verification`, state what observation proves each admitted `## Decision` commitment and when checking runs (once, on relevant change, before release, during operation, or at a review interval). Verification must not invent `## Decision` commitments or smuggle removed rules back in. Test paths, commands, and owners belong in execution records. For technology choices, verify that the technology performs its stated role instead of checking only manifest presence.

## Review

Apply these ADR-specific checks inside Playbook 1 Step 2 (alongside the six probes, where Probe 5 covers single-decision atomicity and sibling contradictions) or directly in Playbook 2.

- **Structure and ownership.** Verify the eight required H2 headings and their exact order. Keep each statement within the ADR's own approval decision. State what is decided directly in `## Decision`. Place cross-ADR or requirement amendments, narrowings, and supersessions in `## Consequences`. Route cross-boundary schemas, contracts, and wire details to design or API specs, and route encapsulated internals, rollout, and test gates to pre-code sketches, plans, or code.
- **Evidence-backed selection.** Trace that `## Context` and `## Requirements` support `## Alternatives`, that `## Justification` supports `## Decision` on demonstrated evidence (not unbuilt hypotheticals), and that `## Consequences` and `## Verification` stay inside the chosen decision. Confirm `## Alternatives` compares at least two credible options (including a status-quo or do-nothing baseline) and distinguishes genuine incumbent or user-nominated options from agent-proposed options rather than strawmen, unless historical recovery leaves alternatives unknown.
- **Premises and reversal cause.** Confirm `## References` separates load-bearing premises from background reading, any still-`proposed` upstream decision premise is quarantined in front-matter `open_questions` (never left unconfirmed on an `accepted` ADR), and any omitted optional `premises` front matter does not hide a cyclic, superseded, or unconfirmed dependency. On superseding ADRs, verify `## Context` states whether the reversal stems from a flawed premise or scrutiny gap versus changed requirements or external constraints.
- **Non-decisions and exclusion weakening.** Flag future-tense escape clauses and present-tense optional "just-in-case" hedges. Also flag any hidden weakening of an explicit upstream exclusion inside a broader ADR (which requires a dedicated ADR weighed against preserving the exclusion).
- **Supersession retention.** Verify that superseding ADRs carry forward all continuing settled commitments (or cite a continuing authority) and flag stale downstream designs.
- **Technology authority coverage.** Confirm every new or materially changed main technology role maps to a governing ADR by capability, role, and scope, not package name alone. Flag missing or still-proposed required ADR coverage as blocking dependent implementation, because an accepted design never substitutes. Keep any persistent technology-to-ADR index in the ADR index rather than `ARCH-NNN`, without duplicating ADR lifecycle statuses.
