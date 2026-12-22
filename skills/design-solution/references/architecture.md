# Architecture and decomposition

Start from required outcomes, domain responsibilities, and material constraints. Use aggregates, invariants, and business capabilities as candidate boundaries. Test them against coupling, consistency, failure isolation, security, and change needs. Domain boundaries inform components without requiring one service per context. Preserve context relationships, decision ownership, and information restrictions from `define-change`, and return missing semantic decisions upstream.

Keep the system of interest, logical responsibility boundaries, runtime processes, storage ownership, and deployment units distinct. Explain where boundaries coincide and why. Existing code structure establishes the current implementation, not a target deployment requirement. Separate substantial current and target architectures during migration. Use [purpose and maintenance guidance](../../../shared/artifacts.md#purpose-and-maintenance) for as-built recovery. Keep file catalogues, function signatures, and commands out of architecture unless they explain an architectural choice.

## System context

Every architecture document you create or revise must include a "System context" section near the beginning. Embed an editable diagram and a brief scope statement. A link alone is insufficient. Reuse an authoritative view by embedding its relevant diagram and citing its source.

Use Mermaid `C4Context` to show the system of interest, people or roles, consuming applications, and external systems with purposeful, directed relationships. Show evidenced paths (for example operator to application to library, never an unsupported direct link). Label a library's logical boundary without implying a deployed service. Keep internal components and deployment details out of this view.

Distinguish current, proposed, and unresolved relationships with labels or a legend. Check the view against boundaries, responsibilities, and a representative path. Apply [connector-layout checks](../../../shared/diagramming.md#keep-connectors-traceable) to the rendered diagram. When target viewers lack `C4Context` support, use [the C4 compatibility fallback](models.md#choose-the-semantic-view) to preserve C4 context semantics without deleting relationships.

Example (logical, non-deployed library boundary):

```mermaid
C4Context
	Person(planner, "Planner")
	System_Ext(scheduling, "Scheduling application", "Consumes the capacity library")
	System(capacity, "Capacity library", "System of interest; logical, non-deployed boundary")
	Rel(planner, scheduling, "Prepares schedule")
	Rel(scheduling, capacity, "Calculates capacity")
	UpdateRelStyle(planner, scheduling, $offsetX="-25", $offsetY="-75")
```

## Responsibilities and decomposition

For each necessary component, state its responsibility as owned behaviours and decisions (never an inventory of managed data), owned information, provided and required interfaces, dependency direction, and trust crossings. `ARCH-NNN` owns the complete integrated decomposition map. Cite governing boundary ADRs for contested, hard-to-reverse boundary or trust choices instead of duplicating ADR decisions. Derive target functional boundaries from governing requirements before you map existing skills, modules, or tools so current packaging does not anchor the decomposition. Inspect target platform native capabilities (such as built-in checklists, workflows, or queues) before you design custom adapters. Distinguish existing elements, proposed changes, and assumptions.

When you propose or materially change a consequential boundary, compare credible alternatives by tracing the same representative workflow through each. Cover inputs, completion, retained state, recovery after interruption or partial failure, and operating burden (configuration, credentials, deployment, monitoring, and restoration). When keeping an existing boundary forces awkward indirection, propose a cleaner boundary change as an explicit option instead of working around the old split. Compare total burden inside components, across boundaries, and during recovery. Fewer boxes or shorter local code alone does not prove simplicity. Under the symmetric deletion-first test, every proposed layer, wrapper, or component must name what caller or recovery invariant breaks if you collapse it into a direct call. Check whether interfaces offer complete operations instead of making callers coordinate internal steps. Justify independent hosting through evidenced isolation, access, resource, availability, or change needs.

Cite governing requirements, domain meanings, and accepted ADRs without cataloguing every downstream design or test. A private module change within an accepted architectural responsibility needs no architectural revision. A change to accepted responsibility ownership, permitted dependencies, public behaviour, compatibility, security, or governing verification must be assessed in the owning architecture or contract, and rechecked against the system context.

When the user requests decomposition into increments, prioritise authority and correctness first, then a coherent usable outcome, then independence. State real contract, shared-state, and migration dependencies instead of inferring parallelism from filenames. Leave scheduling to the execution lead.

## Technology authority

Follow repository ADR policy first. Otherwise, a main technology is a runtime, framework, storage or processing engine, parser, validation system, or acquisition, browser, build, or deployment tool. It counts when it supplies a material capability or operating constraint (including consequential production fallbacks). Test-only tools, transitive dependencies, incidental helpers, unadopted experiments, and routine upgrades do not automatically require ADRs.

For each new or materially changed main technology role, map technology, role, and scope to the governing ADR and status. Search ADRs by name, capability, role, and scope. A new role is not covered merely because the package name matches. Missing or proposed required ADR coverage blocks dependent implementation, not proposal work. An accepted design never substitutes for a required ADR.

Distinguish adoption evidence from rationale.

- "Not adopted" means absent from inspected production scope.
- "Rejected" requires a recorded decision.
- "Replaced" requires a successor in that role.
- "Abandoned" requires evidence that work stopped.
- "Experimental" means limited to that scope.

Omit exact versions from ADRs unless they are architecturally relevant.

## Review

Apply these architecture-specific checks inside Playbook 1 Step 2 (alongside the six probes) or directly in Playbook 2.

- **System context.** Embedded editable `C4Context` diagram near the top showing evidenced paths, logical boundaries, and current versus proposed relationships. Flag missing or inaccurate context diagrams.
- **Component responsibilities.** Owned behaviours, interfaces, dependency direction, and trust crossings derived from governing requirements instead of current packaging.
- **Domain and technology ADR alignment.** Bounded-context relationships, decision ownership, and information restrictions from `define-change` stay intact. Every new or materially changed main technology role maps to a governing ADR (missing or proposed ADR coverage blocks dependent implementation).
