# Configure Preflight models

Use [configure_models.py](configure_models.py) (Python 3.11+ and PyYAML) to validate a runtime catalog, preview all 52 effective assignments with `--dry-run`, and write a reviewed override atomically (creating a `.bak.<pid>` backup when modifying an existing file) for [model routing](model-selection.md). It changes only Preflight config, never credentials or host settings:

```sh
# Validate catalog and preview effective assignments without writing
python3 shared/configure_models.py --catalog catalog.json --repo /path/to/project \
  --scope project --model standard=YOUR_STANDARD_SELECTOR \
  --model judgment=YOUR_JUDGMENT_SELECTOR --dry-run

# Apply the validated override atomically (same flags without --dry-run)
python3 shared/configure_models.py --catalog catalog.json --repo /path/to/project \
  --scope project --model standard=YOUR_STANDARD_SELECTOR \
  --model judgment=YOUR_JUDGMENT_SELECTOR
```

Supply a private JSON catalog with `version: 1`, `runtime` (`codex`, `claude-code`, or `antigravity`), a timezone-aware RFC3339 `observed_at` timestamp, `provenance` (`"codex-app-server"` or `"user-confirmed"`), and nonempty `models` entries such as `{"selector": "...", "supported_reasoning_efforts": ["medium", "high"]}` (confirm selectors and efforts with the target runtime first, such as `/model` on Claude Code).

For Antigravity, `provenance` must be `"user-confirmed"`, and subagent calls accept tier selectors such as `inherit`, `pro`, `flash`, and `flash_lite` without a `reasoning_effort` parameter. Supply `models` entries such as `{"selector": "inherit", "reasoning_effort_unsupported": true}` and omit `supported_reasoning_efforts` (or set it to `[]`). When `--dry-run` or `run_configure` validates that catalog, it warns that dispatch omits `reasoning_effort`.

Unknown selectors, duplicate `--model` or `--effort` keys, and unsupported efforts block writing. Keep catalogs private.
