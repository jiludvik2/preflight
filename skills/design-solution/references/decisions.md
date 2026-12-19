# Architectural decisions

Keep repository ADR locations, IDs, metadata, and lifecycle conventions. Use the required [section structure](#the-whole-adr) for new ADRs and substantive revisions of unaccepted proposals. Report a conflicting governing repository format before drafting instead of departing from either silently. Meaning-preserving edits need no format migration, and accepted ADR history is immutable.

Before allocating an ADR ID, state the decision question and credible alternatives. Propose a new ADR sparingly, only when the choice is (1) hard to reverse, (2) surprising without context to a future reader, and (3) a real tradeoff between credible alternatives (unless repository policy, explicit user request, or historical recovery requires one). Group commitments that jointly establish one choice under one ADR, and keep independently decidable choices separate.

A direct Draft may record an already settled choice without reopening option analysis, and selecting a bundled or hedged option in chat does not exempt a draft from ADR atomicity, non-decision, or exclusion-weakening checks: split independently decidable choices and resolve or reject optional hedges before authoring. For an unsettled choice, frame the question, criteria, credible alternatives, evidence, and tradeoffs, and recommend without accepting. Persist detailed assessments in supporting files linked from the ADR rather than copying them inline.

Follow [artifact conventions](../../../shared/artifacts.md) for ADR identity and immutability. Revise unaccepted proposals under their existing ID. When replacing an accepted ADR, carry all retained settled commitments into the replacement (without burying design-level side notes in the ADR) or cite a continuing authority; citing the superseded ADR alone does not keep its rules active. ADRs drive designs, never the reverse: do not let a current design constrain an architectural decision, and check accepted ADRs for contradictions and downstream designs for staleness before finishing. Distinguish historical evidence (prototypes, designs considered) from governing dependencies; implementing designs cite the ADR rather than requiring the ADR to list them.

## Recover an earlier decision

Separate evidence of adoption from evidence of why it happened. Preserve attributable reasoning, label supported reconstruction, and leave undocumented rationale and excluded alternatives unknown. An implementation feature proves adoption, not selection criteria. Do not reopen option analysis, invent verification rules, or backdate a present decision to retain or replace the choice.

## Choose which rules belong in a present proposal

Apply this ownership test when proposing a new or changed governing decision (including a present decision to retain an existing approach):

| What a statement decides | Normal owner |
| --- | --- |
| Required user-visible outcome | Requirements |
| Business meaning, identity, grain, or lifecycle meaning | Domain definition |
| Authority for a named result | ADR, result authority |
| Component ownership, dependency direction, or trust boundary | ADR, component boundary |
| System-wide operating model or architectural consistency guarantee | ADR, operating model |
| Foundational technology and its role | ADR, technology role |
| Algorithm, representation, persistence, transition, or recovery mechanism | Technical design |
| HTTP operation, wire schema, status, error, or compatibility detail | API contract |
| Delivery order, migration execution, readiness gate, or completion proof | Plan or runbook |

Write one independently assessable obligation per statement and cite existing accepted owners instead of reissuing their rules. Before admitting a rule into `## Decision`, establish its ADR category, selected property and scope, a concrete excluded alternative, why it belongs to the same approval decision, and whether it is new or inherited. If those cannot be established, route the rule to its owner or leave it unresolved.

Test each admitted rule against the choice. Route a rule to its owner if it can change while the choice, role, scope, and outcome remain intact. Keep a commitment only if omitting it could defeat the architectural outcome while other rules hold, routing replaceable mechanics to design. Apply the same split test to any secondary capability, optional backend, or sub-decision: if it can be rejected, deferred, or redesigned independently, split it into its own ADR with its own `## Alternatives` table and do-nothing baseline. Importance, security, reliability, or change cost alone do not admit a rule into an ADR. On Draft and substantive Revise, record the obligation-routing check briefly in working output or the operation result.

## The whole ADR

Use these exact eight level-two headings in this order. Keep every section. Subsections are allowed, but additional level-two sections are not.

| Heading | Purpose |
| --- | --- |
| `## Context` | Explain the problem, scope, existing constraints, and concepts needed to understand the choice. |
| `## Requirements` | State supported, solution-independent selection criteria. Cite existing requirements rather than redefine them or import nearby workflow policy. |
| `## Alternatives` | Explain credible options and compare their relevant capabilities, costs, and limitations against the requirements. |
| `## Decision` | State the proposed or accepted architectural choice, its role, and its scope. |
| `## Justification` | Explain why the selected option fits the requirements better than the alternatives. Distinguish evidence, assumptions, and unresolved limitations. |
| `## Consequences` | Explain the benefits, costs, limitations, and follow-up created by the choice. Do not introduce unrelated authority or additional decisions. |
| `## Verification` | State what observations establish implementation of the admitted decision commitments and when verification is needed. |
| `## References` | Identify the governing sources and supporting evidence used for the decision. |

`## Alternatives` explains the options and `## Justification` explains the selection. For technology choices, explain what each named option does in this decision; when an option combines libraries, explain their roles and why they form a credible candidate set. A package list alone is neither a comparison nor a justification. Compare what each option actually delivers on tested evidence: do not override a benchmark winner with hypothetical custom code you have not built, and do not mandate a dependency without proving a concrete capability gap over existing tools.

Make a real, self-contained decision in `## Decision`. State what is decided directly in domain or architectural terms, never as amending, narrowing, or refining another ADR or requirement; place cross-ADR modifications, narrowings, supersessions, and downstream impacts strictly in `## Consequences`. Reject future-tense escape clauses pre-authorizing alternative libraries or adapters ("or Y later if needed"). Reject present-tense "optional just-in-case" non-decisions (optional package extras, secondary fallback backends, runtime precedence ladders, or host-dependent modes lacking a concrete failing caller requirement). Weakening an explicit upstream exclusion requires its own dedicated ADR weighed directly against keeping the exclusion intact. If a later check exposes a genuine capability gap, block on it or open a new or superseding ADR. Never copy structure from legacy sibling ADRs without passing `check_artifact.py` on `status: proposed`; start from the minimal atomic skeleton below:

```markdown
---
type: adr
id: ADR-NNNN
status: proposed
---
# <Concrete architectural choice>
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
- <Governing sources and supporting evidence.>
```

For [historical recovery](#recover-an-earlier-decision), retain the headings and state evidence gaps without inventing alternatives or rationale. A settled choice does not need new option analysis merely to fill the sections.

In `## Verification`, state what observation proves each admitted `## Decision` commitment and when checking runs (once, on relevant change, before release, during operation, or at a review interval). Verification must not invent `## Decision` commitments or smuggle removed rules back in; test paths, commands, and owners belong in execution records. For technology choices, verify the technology performs its stated role rather than only checking manifest presence.

### Review an ADR

Check the eight required headings and their order, then apply the ownership, split, and admission rules above to each section. Trace whether `## Context` and `## Requirements` support `## Alternatives`, whether `## Justification` supports `## Decision` on demonstrated evidence, and whether `## Consequences` and `## Verification` stay within that choice. Flag three primary failures:

- **ADR atomicity:** Bundled independently decidable choices or secondary capabilities lacking their own `## Alternatives` and do-nothing baseline, even when picked together in chat.
- **Non-decisions:** Future-tense escape clauses or present-tense optional "just-in-case" hedges (optional extras, fallback backends, precedence ladders, or host-divergent modes without a failing caller requirement).
- **Hidden exclusion weakening:** Weakening an explicit upstream exclusion inside a broader ADR.

Also check sibling ADRs for contradictions, verify superseding ADRs retain settled commitments, and flag unsupported criteria, unexplained options, misplaced implementation detail, and stale downstream designs. Bounded Validate checks only the named properties and direct consequences.

## Boundary examples

- Selecting a PDF parser for local conversion can preserve local execution, without deciding admission policy, parser-result fields, or provider ownership.
- Selecting atomic all-or-nothing publication is an operating-model decision; staging names, compare-and-swap, checkpoint fields, and retry commands stay in design or execution.
- Selecting an authentication authority or API versioning strategy can be architectural; routes, schemas, and error bodies stay in the API contract.
- Selecting a provider's evidence as authority for a scoped result can be architectural; exact predicates, unknown handling, and timestamps remain domain or design concerns.
