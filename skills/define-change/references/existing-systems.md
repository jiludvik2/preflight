# Existing systems and experimental work

Inspect the executable path rather than relying on reports about it: code, tests, build and deployment entry points, configuration, stored examples, operator steps, and local changes. Follow dependencies across prototypes. Record what was inspected, what was run, what remains inferred, and which activities within recovery scope are covered or unexamined.

Apply [evidence guidance](../../../shared/principles.md#proof-proportional-to-the-claim) and choose the [document purpose](../../../shared/artifacts.md#purpose-and-maintenance). Retain links to supporting code or run evidence for recovered rules, label inferred user purpose as proposed, and route inferred obligations through [requirements guidance](requirements.md). Never present extrapolated user journeys or synthetic assumptions as observed domain discovery, and never invent historical reasons for implementation choices.

Distinguish reusable tested capability from experiment-only orchestration, diagnostics, and manual human judgment. For each capability, state whether the proposal reuses, extracts, adapts, replaces, or leaves it experimental, preferring tested code over unexplained rewrites. Ask the user when the production boundary is unclear.

Capture material transfer obligations (dependency setup, configuration, production entry point, recovery, offline replay) when they affect scope or proof. Retain representative inputs, outputs, and provenance for semantic comparison, explaining deliberate corrections. When work is already in flight, read [execution handoff](../../../shared/execution-handoff.md) and never erase progress or rely on another worktree's uncommitted state.
