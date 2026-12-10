# Model routing

Use these settings for Preflight delegation, including [independent challenge](independent-review.md) for Draft and substantive Revise. Routing never launches agents or changes edit, acceptance, or review permissions.

**Fast-path dispatch:**
- Skip [resolve_model.py](resolve_model.py) when working serially without delegation, when an explicit user model assignment applies, or on non-Codex hosts (such as Antigravity and Claude Code) when neither `<target-project>/.preflight/model-roles.yaml` nor `~/.config/preflight/model-roles.yaml` exists: dispatch directly with the host session model (`inherit` on Antigravity), omit unsupported `reasoning_effort`, and record `source: default` with the resolved and actual model.
- When an override file exists or on Codex, resolve once per workflow or bundle rather than once per step or file, calling `python3` directly when PyYAML is importable before falling back to `uv run`.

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

## Configure overrides

For catalog-validated override preview (`--dry-run`) and atomic writes across Codex, Claude Code, or Antigravity using [configure_models.py](configure_models.py), see [configure-models.md](configure-models.md).

## Resolve an assignment

When the fast path above does not skip resolution, run [resolve_model.py](resolve_model.py) against the target project root once before dispatching. Use direct `python3` first when PyYAML is available, falling back to `uv run --locked` from the Preflight checkout:

```sh
# Direct Python from the Preflight checkout (when PyYAML is available)
python3 shared/resolve_model.py --repo /path/to/project --workflow domain --role author --complexity complex

# Locked uv fallback from the Preflight checkout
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
