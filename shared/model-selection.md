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

Use `author` for Draft and substantive Revise, `reviewer` for Review and semantic Validate, and `analyst` for framing architectural options (use scripts for deterministic checks). Classify the assigned task as `routine` (settled meaning and authority), `complex` (interacting concerns, conflicting evidence, or new boundaries), or `high-risk` (consequential authority, trust, compatibility, irreversible migration, or recovery uncertainty). Use the base assignment when complexity is unsettled. Shipped selectors are initial defaults, not a guarantee every recipient has access to them.

## Configure your environment

Use [configure_models.py](configure_models.py) (Python 3.10+ and PyYAML) to discover available models, preview all 52 effective assignments, and write a reviewed override with automatic backup. It changes only Preflight config, never credentials or host settings:

```sh
# Codex: discover installed runtime catalog (starts no model thread)
python3 shared/configure_models.py discover --runtime codex --output catalog.json

# Preview and write explicit alias overrides (project or user scope)
python3 shared/configure_models.py preview --catalog catalog.json --repo /path/to/project \
  --scope project --model standard=YOUR_STANDARD_SELECTOR \
  --model judgment=YOUR_JUDGMENT_SELECTOR --plan model-plan.json
python3 shared/configure_models.py write --plan model-plan.json --catalog catalog.json
```

For Claude Code and other runtimes without automatic discovery, confirm selectors and efforts via `/model`. Supply a user-confirmed JSON catalog with `version: 1`, `runtime`, a UTC RFC3339 `observed_at`, `provenance: "user-confirmed"`, and `models` entries such as `{"selector": "...", "supported_reasoning_efforts": ["medium", "high"]}`.

For Antigravity, automatic discovery is unavailable because subagent calls accept tier selectors such as `inherit`, `pro`, `flash`, and `flash_lite` without a `reasoning_effort` parameter. Confirm the supported tiers with the user, then supply a catalog with `version: 1`, `runtime: "antigravity"`, a UTC RFC3339 `observed_at`, `provenance: "user-confirmed"`, and `models` entries such as `{"selector": "inherit", "reasoning_effort_unsupported": true}`. Omit `supported_reasoning_efforts` or set it to `[]` when `reasoning_effort_unsupported` is `true`. When `preview` validates that catalog, it warns that dispatch omits `reasoning_effort`.

Unknown selectors and unsupported efforts block writing. Keep catalogs and plans private.

## Resolve an assignment

Run [resolve_model.py](resolve_model.py) against the target project root before a configured dispatch. From the Preflight checkout, invoke it with `uv`. From a linked skill, resolve `../../shared/resolve_model.py` relative to the skill realpath. From an installed `--target` snapshot, run `python3` inside the skill directory:

```sh
# Preflight checkout
uv run --locked python shared/resolve_model.py \
  --repo /path/to/project --workflow domain --role author --complexity complex

# Installed snapshot (from the skill directory)
python3 references/_shared/resolve_model.py \
  --repo /path/to/project --workflow domain --role author --complexity complex
```

Portable `--target` snapshots embed `resolve_model.py` without `pyproject.toml`, so snapshot runs require an existing Python interpreter with PyYAML. If PyYAML is absent, report the limit without auto-installing and continue serial work honestly.

At most one external override file applies (project overrides user without merging; creating a project file via `configure_models.py` inherits user customizations first). Merge order is shipped defaults, external override, then defaults, role, complexity. Invalid files, unknown keys, and undefined aliases fail closed.

## Use the result honestly

The resolver reports activity, role, complexity, model selector, effort, and config source. It does not launch a model or prove live availability. Check the dispatch tool's supported models and efforts before launching an agent.

Handle selector or effort mismatches according to `source`:

- If `source` is `override`, an explicit project or user configuration exists. Fail closed on an unavailable model selector. When the dispatch tool accepts a `reasoning_effort` parameter, also fail closed on an unsupported effort value. On tier-only runtimes whose dispatch tool has no `reasoning_effort` parameter, such as Antigravity, apply the configured model selector, omit `reasoning_effort`, and record both resolved and actual settings. Never silently substitute another model or raise spend.
- If `source` is `default`, no Preflight override exists and the shipped defaults use the Codex selectors `gpt-6.1-sol` and `gpt-6-astra`. If the active host runtime, such as Antigravity or Claude Code, rejects those selectors, do not block independent review. Dispatch the fresh subagent on the host's default or session model, such as `inherit` on Antigravity, and omit unsupported `reasoning_effort`. Record both the resolved and actual models in the result.

Keep author and reviewer in separate fresh contexts even when they share a model. If PyYAML is absent, report the limit without installing packages automatically. Serial work may continue. Record selected and actual models in the result or delegation message, and never claim an unperformed review.

Provider references: [Codex app-server](https://developers.openai.com/codex/app-server) and [Claude Code model configuration](https://code.claude.com/docs/en/model-config).
