# Architecture and decomposition

Start from required outcomes, domain responsibilities, and material constraints. Use aggregates, invariants, and business capabilities as candidate boundaries. Test them against coupling, consistency, failure isolation, security, and change needs. Domain boundaries inform components without requiring one service per context. Preserve context relationships, decision ownership, and information restrictions from `define-change`, and return missing semantic decisions upstream.

Keep the system of interest, logical responsibility boundaries, runtime processes, storage ownership, and deployment units distinct. Explain where boundaries coincide and why. Existing code structure establishes the current implementation, not a target deployment requirement. Separate substantial current and target architectures during migration. Use [purpose and maintenance guidance](../../../shared/artifacts.md#purpose-and-maintenance) for as-built recovery. Keep file catalogues, function signatures, and commands out of architecture unless they explain an architectural choice.

## System context

Every architecture document you create or revise must include a "System context" section near the beginning. Embed an editable diagram and a brief scope statement. A link alone is insufficient. Reuse an authoritative view by embedding its relevant diagram and citing its source.

Use Mermaid `C4Context` to show the system of interest, people or roles, consuming applications, and external systems with purposeful, unidirectional relationship labels (never bare "Uses" or "Calls" labels, and never bidirectional `BiRel` arrows). Show evidenced paths (for example operator to application to library, never an unsupported direct link). Label a library's logical boundary without implying a deployed service. Keep internal components and deployment details out of this view.

Distinguish current, proposed, and unresolved relationships with labels or a legend. Check the view against boundaries, responsibilities, and a representative path. Apply [connector-layout checks](../../../shared/diagramming.md#keep-connectors-traceable) to the rendered diagram, preferring `UpdateLayoutConfig` and declaration order over pixel offsets for native C4 layout. When target viewers lack `C4Context` support, use [the C4 compatibility fallback](models.md#choose-the-semantic-view) to preserve C4 context semantics without deleting relationships.

Example (logical, non-deployed library boundary):

```mermaid
C4Context
	Person(planner, "Planner")
	System_Ext(scheduling, "Scheduling application", "Consumes the capacity library")
	System(capacity, "Capacity library", "System of interest; logical, non-deployed boundary")
	Rel(planner, scheduling, "Prepares schedule")
	Rel(scheduling, capacity, "Calculates capacity")
```

## Responsibilities and decomposition

For each necessary component, state its responsibility as owned behaviours and decisions (never an inventory of managed data), owned information, provided and required interfaces, dependency direction, and trust crossings. `ARCH-NNN` owns the complete integrated decomposition map. Cite structural or boundary ADRs inline where they govern a component boundary, dependency direction, or trust crossing. Do not duplicate ADR decisions, maintain per-library technology inventories, or mirror ADR lifecycle statuses (`proposed`, `accepted`, `superseded`) inside `ARCH-NNN`. ADR front matter and the ADR index own lifecycle status and technology-to-ADR coverage ([decisions.md](decisions.md#technology-authority)). Derive target functional boundaries from governing requirements before you map existing skills, modules, or tools so current packaging does not anchor the decomposition. Inspect target platform native capabilities (such as built-in checklists, workflows, or queues) before you design custom adapters. Distinguish existing elements, proposed changes, and assumptions.

When you propose or materially change a consequential boundary, compare credible alternatives by tracing the same representative workflow through each. Cover inputs, completion, retained state, recovery after interruption or partial failure, and operating burden (configuration, credentials, deployment, monitoring, and restoration). When keeping an existing boundary forces awkward indirection, propose a cleaner boundary change as an explicit option instead of working around the old split. Compare total burden inside components, across boundaries, and during recovery. Fewer boxes or shorter local code alone does not prove simplicity. Under the symmetric deletion-first test, every proposed layer, wrapper, or component must name what caller or recovery invariant breaks if you collapse it into a direct call. Check whether interfaces offer complete operations instead of making callers coordinate internal steps. Justify independent hosting through evidenced isolation, access, resource, availability, or change needs.

Cite governing requirements, domain meanings, and structural or boundary ADRs without cataloguing downstream designs, tests, or per-library technology stacks. A private module change within an accepted architectural responsibility needs no architectural revision. A library, parser, or codec ADR changing between `proposed`, `accepted`, and `superseded` also needs no `ARCH-NNN` revision when system context, component boundaries, interfaces, and trust crossings stay unchanged. A change to accepted responsibility ownership, permitted dependencies, public behaviour, compatibility, security, or governing verification must be assessed in the owning architecture or contract, and rechecked against the system context.

When the user requests decomposition into increments, prioritise authority and correctness first, then a coherent usable outcome, then independence. State real contract, shared-state, and migration dependencies instead of inferring parallelism from filenames. Leave scheduling to the execution lead.

## Review

Apply these architecture-specific checks inside Playbook 1 Step 2 (alongside the six probes) or directly in Playbook 2.

- **System context.** Embedded editable `C4Context` diagram near the top showing evidenced paths, logical boundaries, current versus proposed relationships, and purposeful unidirectional relationship labels (no bare "Uses", "Calls", or `BiRel`). Flag missing or inaccurate context diagrams.
- **Component responsibilities.** Owned behaviours, interfaces, dependency direction, trust crossings, and container or process boundary hygiene (no central message-bus hub boxes masking producer-to-consumer coupling) derived from governing requirements instead of current packaging. Check that component flowcharts draw persistent data stores (databases, indexes, and file or object stores) as Mermaid cylinders (`id[("...")]`), keep runtime elements as rectangles (`id["..."]`), and declare one arrow-direction convention outside the fence without mixing dependency or invocation arrows and reversed data-flow read arrows.
- **Bounded-context alignment and structural ADR citations.** Bounded-context relationships, decision ownership, and information restrictions from `define-change` stay intact. Verify that `ARCH-NNN` cites structural or boundary ADRs inline without duplicating ADR decisions. Flag embedded per-library technology inventories, Technology authority tables, or mirrored ADR lifecycle statuses (`proposed`, `accepted`, `superseded`) inside `ARCH-NNN`, and do not require them here. Route main technology ADR coverage and persistent technology-to-ADR indexes to [decisions.md](decisions.md#technology-authority).
