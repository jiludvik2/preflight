# Domain meaning

Describe the real practitioner activity before you invent a model: what objects, events, relationships, and decisions matter and why. An existing route, table, job, or status column shows implementation representation, not business concepts. Distinguish observed representations from proposed meanings when governing definitions are absent.

Establish the rules, identity, and grain needed by the current concern. Explain central concepts through purpose, participants, and a representative scenario before formal structure. Reuse established project and specialist terminology. Report conflicts with practitioner usage without silently overriding accepted project meaning.

Before you introduce or rename a material concept, identify its closest existing meaning and the concrete distinction that requires a new term ("more precise" or "cross-cutting" is insufficient). When concepts appear to overlap, sharpen their distinct definitions before you propose identity merges or splits. Check phrases as well as capitalised names so the model does not invent unnecessary categories. Keep product users, document readers, and business decision authorities distinct. Scope terms to their specialism instead of imposing a universal vocabulary.

## Contexts and relationships

A bounded context is a scope where a domain model, its terms, and its rules apply consistently. Analyse contexts whenever differences in meaning, policy, ownership, permitted information, or translation affect the outcome, especially information restrictions across boundaries. Reuse accepted contexts. A naming or team difference prompts analysis, not an automatic split. Do not equate bounded contexts with services, components, aggregates, or departments.

For each consequential relationship, establish these four facts.

- Which context supplies meaning, which consumes it, and who owns the decisions.
- Dependency direction and whether the consumer translates, adopts, or shares the meaning.
- What information may cross the boundary and which distinctions change or disappear.
- Who participates when supplied or shared meanings change.

Supplying a fact never confers ownership of a consumer's derived classification or action. Two source states that require different consumer decisions must not collapse to the same translated boundary value or rely on prohibited fields. Test translations with a revealing scenario. If permitted information cannot distinguish states needed for a decision, report the missing distinction and decision needed. Do not leak prohibited data or shift ownership. Record explicit non-integration when bounded duplication costs less than coupling, and fence inconsistent legacy models behind a translation boundary.

During Draft and substantive Revise, include a context map ([modelling guidance](models.md#context-maps)) when material meaning boundaries, translations, or information restrictions need that view. Keep local rules in owning models, put cross-context relationships in the shared view, and hand semantic constraints to `design-solution` without choosing technical mechanisms. For non-trivial translations or restricted fields, you can optionally check translation sufficiency with `elinvar` under [structural modelling patterns](../../../shared/diagramming.md#structural-modeling-patterns).

## Concepts and operational terms

For material terms that could be confused, state subject, identity or grain, scope, and role in a representative case. Apply the **1:1 native external-grain test** to every proposed canonical entity. Each instance must map 1:1 to a real-world record, actor, agreement, or event at its external grain, never to a downstream join or projection.

Distinguish entities and relationships from attributes, assessments, conditions, states, and events. A reporting event is not a lifecycle state, and an assessment is not the input assessed. Keep state and closure-code naming conventions consistent across sibling entity lifecycles (do not model closure reasons as states in one entity and as completion codes in another). Keep only concepts needed to explain the outcome or a governing rule. Challenge conflicts against the existing glossary, sharpen overloaded nouns, list rejected synonyms under `_Avoid_`, and exclude general programming concepts from the business glossary. Use [state-transition guidance](models.md#state-transitions) before you formalise lifecycles.

Give relational terms an explicit referent: independent of what, prerequisite for which step, accepted for which revision. Preserve distinctions such as necessary prerequisites versus sufficient permission.

<a id="model-boundaries"></a>
## Consistency boundaries

Use aggregates and invariants as candidate consistency boundaries to show what must change together versus reconcile later. Leave technical deployment and storage choices to `design-solution`. Establish command purpose and decision authority independently of current UI actions or service seams. Report unsettled domain decisions that change required outcomes before you design dependent mechanisms.

Hand downstream consumers (`requirements.md`, `models.md`, and `design-solution`) four explicit artifacts.

- Context decision ownership and permitted or prohibited crossing fields.
- 1:1 canonical entities with scoped glossary paths.
- Permanent lifecycle states with sibling-consistent closure codes.
- Candidate atomic versus eventually reconciled invariants.

Keep scoped models as owners of rules and examples, with overviews and glossaries linking to them. Follow [artifact conventions](../../../shared/artifacts.md) for placement and baselines. Accepting a brief never implicitly amends a linked domain model or glossary.

## Review

Apply these domain-meaning checks inside Playbook 1 Step 2 (alongside the six probes) or directly in Playbook 2.

- **Material domain rules.** Check against governing sources for actor, object, population, conditions, exceptions, prohibitions, quantities, timing, and necessary versus sufficient conditions. Never treat missing applicability evidence as permission or prohibition. Verify adopted external-source version, jurisdiction, and coverage limits, and flag any normative rule lacking support in governing sources or user decisions unless quarantined in front-matter `open_questions`. Test a boundary case when wording permits multiple interpretations.
- **Contextual relationships.** Check meaning boundaries, decision ownership, information restrictions, translation fidelity (no lost distinctions or prohibited data leaks), and change participation.
- **Consistency and terminology.** Check consistency boundaries (aggregates and invariants versus eventual reconciliation). Assess semantics, terminology (existing, justified local, conflict, or unnecessary invention), and wording separately. Awkward wording alone is not a blocker.
