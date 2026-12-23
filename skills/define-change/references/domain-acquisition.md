# Acquire and approve domain input

Load this guide when accepted authority in the repository or user prompt does not settle the domain concepts, external source semantics, or business rules needed for the request. Ground domain facts from local and primary external sources before you ask the user for decisions, and keep unverified assumptions explicit until cleared.

## Detect an unknown domain

Pause for one Gate 1 framing turn before Playbook 1 formalisation (`REQUIREMENTS-NNN`, formal models, and Step 1 blind review) when any of three conditions holds. Check these conditions even inside an established repository.

1. **Unmapped external authority or open-world data.** Required rules depend on external regulations, standards, public feeds, vendor semantics, or real-world records not yet mapped into accepted repository documents or prompt-supplied sources.
2. **Unsettled core grain or multi-concept model.** Neither accepted repository documents, prompt-supplied governing policies, nor existing code establish canonical 1:1 entities, context boundaries, or the governing domain question. Exclude self-contained internal software mechanics whose actors, inputs, and outcomes the request already specifies.
3. **Delegated domain framing.** The user starts from a rough objective, constraint, or sample records and relies on external research or specialist framing to define domain rules.

Skip the Gate 1 pause (while keeping provenance rules) in four cases.

- Pure as-built recovery of settled code.
- A single localised rule with no external-source or cross-concept ambiguity.
- An explicit user request for a one-pass `status: proposed` draft.
- Non-interactive or autonomous delegated runs, where undelegated product choices block or remain quarantined in front-matter `open_questions`.

When primary sources or records are blocked (login, paywall, dynamic table) or open-world data feasibility is unproven, deliver the Gate 1 domain sketch with anchored cases or a spike prompt. Then stop under [admission and durable scope](../../../shared/principles.md#admission-and-durable-scope). Never author durable requirements on blind model memory when real-data feasibility is unverified.

## Collect domain input in evidence order

Separate facts from decisions. Finding facts is the agent's job, never the user's. Collect missing domain input in strict order before asking the user to decide.

1. **Inspect local reality first.** Read existing code, non-retired sample records, user-supplied files or URLs, and explicit vocabulary-register limits (for example data engineering versus finance terminology). Cross-reference stated rules against code and call out contradictions directly.
2. **Research verifiable public facts second.** Use permitted read-only retrieval tools. Prefer official primary sources (statutes, standards bodies, official vendor documentation) over secondary write-ups. For multi-source research, dispatch a fresh-context background subagent when delegation is permitted so raw source dumps stay out of the main thread. Let factual research finish before framing decisions that depend on it. Record authority, title, version or effective date, jurisdiction or scope, URL, retrieval date, and negative coverage limits (what the source does not prove or cover). **Only cite URLs opened and inspected in the current session.** Keep sampling read-only (local fixtures or one or two permitted public records). Never write scrapers or bulk downloads inside `define-change`. Route dataset sampling to an early prototype spike. When automation is blocked, ask the user for one targeted check of a single live record, or offer a focused external research prompt.
3. **Apply specialist framing third.** Propose concrete 1:1 entities, plain-English definitions, rejected synonyms (`_Avoid_` lists), typical edge cases, and opinionated recommendations with their supporting basis and falsification conditions. Label unverified model knowledge explicitly as an assumption, never as verified fact.
4. **Persist reusable research factually.** Keep single-artifact lookups in the framing brief and durable `## References` once adopted. For substantial multi-source research reused across specifications or sessions, write a non-governing evidence record in `docs/domain/supporting/research-<scope>.md` ([artifact conventions](../../../shared/artifacts.md#locations-and-identities)). Write it only when repository writes are authorised and after Step 1 blind framing returns (or on explicit request). Store only dated source metadata, negative coverage limits, and observed record samples. Never store normative rules or open-decision ledgers there. Do not pass untyped evidence records as explicit typed-artifact file arguments to `check_artifact.py` without `--allow-untyped-markdown`.

## Run a contextualised framing turn (Gate 1)

Run Gate 1 as a single **Fast path. Early chat shaping** turn labelled `unreviewed working draft` with zero repository disk writes. Use plain chat prose. Never use structured multiple-choice picker widgets, which push opaque pre-baked choices.

Build a compact domain sketch targeting at most 400 words, excluding one short real-record excerpt.

- State purpose and vocabulary register in two or three plain-English sentences. Define every non-obvious term inline. Never assume the user remembers acronyms, internal names, or prior document numbers. Refer to concepts and rules by plain-English name rather than bare IDs.
- Walk through one or two real examples or records end-to-end. Show what arrives, what happens, and where ambiguity bites.
- Include one tight concept and "terms that must stay separate" table. Pick one canonical term and list rejected `_Avoid_` synonyms. Summarise external sources and negative coverage limits in two to four bullets. Use a small Source and Coverage table only when two or more competing external authorities apply.
- Add a small Mermaid sketch only when a multi-actor handoff or loop is unclear from the walkthrough.

Keep decisions frontier-only (zero to three per round, and zero is valid). Put opinionated specialist defaults straight into the sketch so the user can poke holes directly. Ask a decision question only for genuine business or product trade-offs on the frontier (decisions whose prerequisites are already settled). Park downstream fog (areas that cannot yet be phrased sharply because they depend on unsettled answers) as two or three coarse "Not yet specified" lines instead of pre-slicing premature sub-questions. Never ask mechanical questions, factual questions answerable from sources, or `design-solution` storage, wire, or retry mechanics. Anchor each asked decision in a one-line concrete scenario showing observable consequences under each option. Word each recommendation so "yes" accepts it. Explain why the choice matters inside the scenario body without metadata badges or scores.

Revise on pushback or confusion. When the user challenges a premise, term, or governing question, update the underlying model directly. Do not defend the old framing or re-ask the same binary choice. When the user signals confusion, stop adding abstraction and re-pitch immediately in simplified plain English using canonical glossary terms and one concrete example.

## Settle inputs and enforce cross-session approval (Gate 1 and Gate 2)

- **Gate 1 framing settlement (single pause, no second confirmation turn).** Once the user responds to the domain sketch (unless they redirect premises for another shaping pass), open the Playbook 1 drafting turn with a five-to-eight-line **Settled input summary**. Separate adopted external authorities (version and jurisdiction), user-decided business rules, and still-unverified external facts or deferred items. Enter Playbook 1 Step 2 immediately. Approving a chat sketch settles user-owned business choices for drafting. It never verifies an external factual claim or accepts the final artifact.
- **Protect blind Step 1 framing.** Pass Step 1 ([independent challenge](../../../shared/independent-review.md)) only the original user request, explicit user-settled decisions and exclusions, accepted local governing sources, and raw retrieved external source citations or excerpts (labelled candidate external references). Withhold the Gate 1 specialist strawman narrative and hypothesis notes. The Step 1 reviewer must still derive taxonomies and counter-instances independently.
- **Gate 2 durable quarantine and acceptance gate.** Keep normative `REQ-*` clauses and adopted `## References` (authority, version or effective date, jurisdiction, and URL) clean, with zero inline provenance tags. While a draft remains `status: proposed`, record every remaining unverified external factual assumption or deferred choice as quoted items in front-matter `open_questions`. Name each affected obligation and the consequence if wrong. Transitioning `proposed` to `accepted` (even in a fresh session via the lifecycle fast path under [artifact lifecycle](../../../shared/artifacts.md#lifecycle)) requires clearing `open_questions`. `check_artifact.py` rejects `open_questions` on `accepted`, `incorporated`, and `superseded` artifacts. If clearing it alters, narrows, or removes any normative clause, model, or acceptance criterion (including scoping deferred items out), run Playbook 1 review on the `proposed` draft first. Only when normative content stays unchanged (verified facts confirm the drafted rule, or `acceptance_ref` records explicit provisional-policy acceptance) may the lifecycle fast path remove `open_questions` and accept directly.
