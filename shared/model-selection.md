# Model routing

Use these settings for Preflight delegation, including [independent challenge](independent-review.md) for Draft and substantive Revise. Routing never launches agents or changes edit, acceptance, or review permissions.

**Precedence:**
1. Explicit user assignment for the task.
2. `<target-project>/.preflight/model-roles.yaml`, if present.
3. `~/.config/preflight/model-roles.yaml`, if present.
4. Shipped [default configuration](../config/model-roles.default.yaml).

Keep serial authoring in the current session and report a material model mismatch rather than adding an extra author. Other workflows retain their own execution and panel settings.

## Activities and presets

| Skill | Activity key | Roles |
| --- | --- | --- |
| define-change | `requirements` | `author`, `reviewer` |
| define-change | `domain` | `author`, `reviewer` |
| design-solution | `architecture` | `author`, `reviewer` |
| design-solution | `decision` | `analyst`, `author`, `reviewer` |
| design-solution | `design` | `author`, `reviewer` |
| design-solution | `api` | `author`, `reviewer` |

Use `author` for Draft and substantive Revise, `reviewer` for Review and semantic Validate, and `analyst` for framing architectural options (use scripts for deterministic checks). Classify the assigned task as `routine` (settled meaning and authority), `complex` (interacting concerns, conflicting evidence, or new boundaries), or `high-risk` (consequential authority, trust, compatibility, irreversible migration, or recovery uncertainty). Use the base assignment when complexity is unsettled. Both `baseline` (default) and `optimised` profiles are supported; shipped selectors are initial defaults, not a guarantee every recipient has access to them.

## Configure your environment

Use [configure_models.py](configure_models.py) (Python 3.10+ and PyYAML) to discover available models, preview all 104 effective assignments, and write a reviewed override with automatic backup. It changes only Preflight config, never credentials or host settings:

```sh
# Codex: discover installed runtime catalog (starts no model thread)
python3 shared/configure_models.py discover --runtime codex --output catalog.json

# Preview and write explicit alias overrides (project or user scope)
python3 shared/configure_models.py preview --catalog catalog.json --repo /path/to/project \
  --scope project --model standard=YOUR_STANDARD_SELECTOR \
  --model judgment=YOUR_JUDGMENT_SELECTOR --plan model-plan.json
python3 shared/configure_models.py write --plan model-plan.json --catalog catalog.json
```

For runtimes without automatic discovery (such as Claude Code), confirm selectors and efforts via `/model` and supply a user-confirmed JSON catalog (`version: 1`, `runtime: "claude-code"`, `observed_at` UTC RFC3339, `provenance: "user-confirmed"`, `models: [{"selector": "...", "supported_reasoning_efforts": ["medium", "high"]}]`). Unknown selectors and unsupported efforts block writing. Keep catalogs and plans private.

## Resolve an assignment

Run [resolve_model.py](resolve_model.py) against the target project root before a configured dispatch (`../../shared/resolve_model.py` from a linked skill; `references/_shared/resolve_model.py` in a snapshot):

```sh
python3 shared/resolve_model.py --repo /path/to/project \
  --workflow domain --role author --complexity complex
```

At most one external override file applies (project overrides user without merging; creating a project file via `configure_models.py` inherits user customizations first). Merge order within the selected file is shipped common, shipped profile, external common, external profile, then defaults, role, complexity. Invalid files, unknown keys, undefined aliases, and invalid inactive profiles fail closed.

## Use the result honestly

The resolver reports profile, activity, role, complexity, model selector, effort, and config source; it does not launch a model or prove live availability. Check the dispatch tool's supported models and efforts. Never silently substitute an unavailable model, raise spend, or claim an unperformed review. Keep author and reviewer in separate fresh contexts even when they share a model. If PyYAML or catalog access is absent, report the limit without auto-installing (serial work may continue). Record selected and actual models in the result or delegation message.

Provider references: [Codex app-server](https://developers.openai.com/codex/app-server) and [Claude Code model configuration](https://code.claude.com/docs/en/model-config).
