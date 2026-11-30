# Model routing

Use these settings for Preflight delegation, including the required
[independent challenge](independent-review.md) for Draft and substantive Revise. Routing never
launches agents or alters edit, acceptance, or review permissions.

**Precedence:**
1. Explicit user assignment for the task.
2. `<target-project>/.preflight/model-roles.yaml`, if present.
3. `~/.config/preflight/model-roles.yaml`, if present.
4. Shipped [default configuration](../config/model-roles.default.yaml).

Keep serial authoring in the current session and report a material model mismatch (do not add an
extra author merely to match a preset). Other workflows retain their own execution and panel
settings.

## Activities and presets

| Skill | Activity key | Roles |
| --- | --- | --- |
| define-change | `requirements` | `author`, `reviewer` |
| define-change | `domain` | `author`, `reviewer` |
| design-solution | `architecture` | `author`, `reviewer` |
| design-solution | `decision` | `analyst`, `author`, `reviewer` |
| design-solution | `design` | `author`, `reviewer` |
| design-solution | `api` | `author`, `reviewer` |

Use `author` for Draft/substantive Revise, `reviewer` for Review/semantic Validate, and `analyst`
for framing architectural options (use scripts for deterministic checks). Classify the assigned
work—not the whole project—as `routine` (settled meaning/authority), `complex` (interacting
concerns, conflicting evidence, new boundaries/options), or `high-risk` (consequential authority,
trust, compatibility, irreversible migration, or recovery uncertainty). Use the base assignment
when complexity is unsettled; never pick a routine writing slot to bypass consequential judgment.

Both `baseline` (default) and `optimised` profiles are retained (`optimised` switches complex
domain authoring to `standard` at `high` effort). Shipped selectors are initial GPT choices, not a
guarantee every recipient has access to them.

## Configure your environment

Use [configure_models.py](configure_models.py) (Python 3.10+ and PyYAML, beside `resolve_model.py`
in source and installed snapshots) to discover available models, preview all 104 effective
assignments, and write a reviewed override with automatic backup—changing only Preflight config,
never credentials or host settings:

```sh
# Codex: discover installed runtime catalog (no model thread or turn started)
python3 shared/configure_models.py discover --runtime codex --output catalog.json

# Preview and write explicit alias overrides (project or user scope)
python3 shared/configure_models.py preview --catalog catalog.json --repo /path/to/project \
  --scope project --model standard=YOUR_STANDARD_SELECTOR \
  --model judgment=YOUR_JUDGMENT_SELECTOR --plan model-plan.json
python3 shared/configure_models.py write --plan model-plan.json --catalog catalog.json
```

For Claude Code (automatic discovery is unavailable), confirm selectors and efforts via `/model`
and supply a user-confirmed JSON catalog (`version: 1`, `runtime: "claude-code"`, `observed_at` UTC
RFC3339, `provenance: "user-confirmed"`, `models: [{"selector": "...",
"supported_reasoning_efforts": ["medium", "high"]}]`). Unknown selectors and unsupported efforts
block writing; leaf effort changes use repeated `--effort`. Keep catalogs and plans private.

## Resolve an assignment

Run [resolve_model.py](resolve_model.py) against the target project root before a configured
dispatch (`../../shared/resolve_model.py` from a linked skill; `references/_shared/resolve_model.py`
in a self-contained snapshot):

```sh
python3 shared/resolve_model.py --repo /path/to/project \
  --workflow domain --role author --complexity complex
```

Select at most one external override file (project overrides user without merging them; creating a
new project file via `configure_models.py` inherits current user customizations before applying
requested edits). Within the selected file, merge shipped common → shipped profile → external
common → external profile, then defaults → role → complexity. Invalid files, unknown keys,
undefined aliases, and invalid inactive profiles fail closed without falling back.

## Use the result honestly

The resolver reports profile, activity, role, complexity, model selector, effort, and config source
—it does not launch a model or prove live availability. Check the dispatch tool's actual supported
models/efforts; never silently substitute an unavailable model, raise spend, or claim an
unperformed review. Keep author and reviewer in separate fresh contexts even when they share a
model. If PyYAML or catalog access is unavailable, report the limit without auto-installing (serial
work may continue). Record selected and actual models (including overrides or mismatches) in the
existing result or delegation message.

Provider references: [Codex app-server](https://developers.openai.com/codex/app-server) and
[Claude Code model configuration](https://code.claude.com/docs/en/model-config).
