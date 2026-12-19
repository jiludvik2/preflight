# Domain meaning

Describe the real practitioner activity before inventing a model: what objects, events, relationships, and decisions matter and why. An existing route, table, job, or status column shows implementation representation, not business concepts. Distinguish observed representations from proposed meanings when governing definitions are absent.

Establish the rules, identity, and grain needed by the current concern. Explain central concepts through purpose, participants, and a representative scenario before formal structure. Reuse established project and specialist terminology; surface conflicts with practitioner usage without silently overriding accepted project meaning.

Before introducing or renaming a material concept, identify its closest existing meaning and the concrete distinction requiring a new term ("more precise" or "cross-cutting" is insufficient). When concepts appear to overlap, sharpen their distinct definitions before proposing identity merges or splits. Check phrases as well as capitalized names so the model does not invent unnecessary categories. Keep product users, document readers, and business decision authorities distinct, and scope terms to their specialism rather than imposing a universal vocabulary.

## Concepts and operational terms

For material terms that could be confused, state subject, identity or grain, scope, and role in a representative case. Apply the **1:1 native external-grain test** to every proposed canonical entity. Each instance must map 1:1 to a real-world record, actor, agreement, or event at its external grain, never a downstream join or projection. Distinguish entities and relationships from attributes, assessments, conditions, states, and events (a reporting event is not a lifecycle state; an assessment is not the input assessed). Keep state and closure-code naming conventions consistent across sibling entity lifecycles (do not model closure reasons as states in one entity and as completion codes in another). Keep only concepts needed to explain the outcome or a governing rule. Use [state-transition guidance](models.md#state-transitions) before formalizing lifecycles.

Give relational terms an explicit referent: independent of what, prerequisite for which step, accepted for which revision. Preserve distinctions such as necessary prerequisites versus sufficient permission.

## Contexts and relationships

A bounded context is a scope where a domain model, its terms, and its rules apply consistently. Analyze contexts whenever differences in meaning, policy, ownership, permitted information, or translation affect the outcome, especially information restrictions across boundaries. Reuse accepted contexts; a naming or team difference prompts analysis, not an automatic split. Do not equate bounded contexts with services, components, aggregates, or departments.

For each consequential relationship, establish:

- Which context supplies meaning, which consumes it, and who owns the decisions.
- Dependency direction and whether the consumer translates, adopts, or shares the meaning.
- What information may cross the boundary and which distinctions change or disappear.
- Who participates when supplied or shared meanings change.

Supplying a fact never confers ownership of a consumer's derived classification or action. Test translations with a revealing scenario; if permitted information cannot distinguish states needed for a decision, report the missing distinction and decision needed rather than leaking prohibited data or shifting ownership.

During Draft and substantive Revise, include a context map ([modelling guidance](models.md#context-maps)) when material meaning boundaries, translations, or information restrictions need that view. Keep local rules in owning models, put cross-context relationships in the shared view, and hand semantic constraints to `design-solution` without choosing technical mechanisms. For non-trivial translations or restricted fields, you can optionally check translation sufficiency with `elinvar` under [structural modeling patterns](../../../shared/diagramming.md#structural-modeling-patterns).

<a id="model-boundaries"></a>
## Consistency boundaries

Use aggregates and invariants as candidate consistency boundaries to show what must change together versus reconcile later, leaving technical deployment and storage choices to `design-solution`. Establish command purpose and decision authority independently of current UI actions or service seams. Report unsettled domain decisions that change required outcomes before designing dependent mechanisms.

Keep scoped models as owners of rules and examples, with overviews and glossaries linking to them. Follow [artifact conventions](../../../shared/artifacts.md) for placement and baselines; accepting a brief never implicitly amends a linked domain model or glossary.

## Review

Compare material rules against governing sources for actor, object, population, conditions, exceptions, prohibitions, quantities, and timing. Preserve necessary versus sufficient conditions and never treat missing applicability evidence as permission or prohibition. When wording permits multiple interpretations, test a boundary case allowed by other governing rules: if existing rules settle it, state that scoped conclusion; if outcomes differ materially, report the uncertainty with the distinguishing case.

Check contextual relationships for meaning, decision ownership, information restrictions, translation fidelity, and change participation. Assess semantics, terminology (existing term, justified local term, conflict, or unnecessary invention), and cold-reader comprehension separately. Awkward wording alone is not an implementation blocker.
