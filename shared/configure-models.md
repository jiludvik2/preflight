# Configure Preflight models

Use [configure_models.py](configure_models.py) (Python 3.10+ and PyYAML) to discover available models, preview all 52 effective assignments, and write a reviewed override with automatic backup for [model routing](model-selection.md). It changes only Preflight config, never credentials or host settings:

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
