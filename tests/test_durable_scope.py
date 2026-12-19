"""Regression tests for durable-contract heading and transient delivery-ID lints."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "shared" / "check_artifact.py"

sys.path.insert(0, str(ROOT / "shared"))
import check_artifact  # noqa: E402


def _doc(frontmatter: str, body: str = "\n# Title\n\nBody.\n") -> str:
    return f"---\n{frontmatter.strip()}\n---\n{body}"


class CheckArtifactDurableScopeTests(unittest.TestCase):
    def test_transient_execution_headings_catch_incidents_and_allow_steady_state(
        self,
    ) -> None:
        bad_headings = (
            "## Current-to-target path mapping",
            "### Legacy to target directory map",
            "## Old-to-new filename mapping",
            "## Implementation plan",
            "## Execution plan",
            "## Delivery units",
            "## Work breakdown",
            "## Rollout schedule",
            "## One-off migration",
            "### Live migration",
            "## Migration steps",
            "### Migration checklist",
            "## Cutover steps",
            "### Cutover gate",
            "## PR landing order",
            "## Ordered PR checklists",
            "## Ordered units",
            "## Clean-room rebuild proof",
            "### 2.1 Clean-room gate",
        )
        body = "\n" + "\n\n".join(f"{h}\n\nDetails." for h in bad_headings) + "\n"
        rep_bad = check_artifact.check_text(
            _doc("type: design\nid: DESIGN-026\nstatus: proposed", body),
            path="design-026.md",
        )
        self.assertEqual(len(bad_headings), len(rep_bad.findings), rep_bad.findings)
        for finding in rep_bad.findings:
            self.assertIn("execution plan", finding.message)

        steady_design = _doc(
            "type: design\nid: DESIGN-003\nstatus: proposed",
            (
                "\n# Target persistence design\n\n"
                "## Implementation scopes\n\n"
                "- artifact-storage\n\n"
                "## Persisted state and schema evolution\n\n"
                "### SQLite migration 32\n\n"
                "Runtime readers open `legacy-locator-map.json` read-only.\n\n"
                "## Backward compatibility\n\n"
                "Dual-read remains active during live multi-version rollout.\n\n"
                "## Rollback and recovery\n\n"
                "Atomic staging preserves prior manifests on crash.\n\n"
                "## Alternatives\n\n"
                "### Option 1: Live migration\n\n"
                "Rejected because offline rebuild is simpler.\n\n"
                "## As-built\n\n"
                "### Current-to-target legacy layout\n\n"
                "Observed historical paths.\n\n"
                "<!-- ## Current-to-target path mapping -->\n\n"
                "```markdown\n## Implementation plan\n```\n"
            ),
        )
        self.assertEqual(
            (), check_artifact.check_text(steady_design, path="steady.md").findings
        )

        # Accepted designs are exempt unless strict_historical=True.
        accepted = _doc(
            "type: design\nid: DESIGN-003\nstatus: accepted\nrevision: 1\n"
            'accepted_on: "2026-12-17"\nacceptance_ref: "PR #1194"',
            "\n## Current-to-target path mapping\n\nLegacy history.\n",
        )
        self.assertEqual(
            (), check_artifact.check_text(accepted, path="accepted.md").findings
        )
        rep_strict = check_artifact.check_text(
            accepted, path="accepted.md", strict_historical=True
        )
        self.assertEqual(1, len(rep_strict.findings), rep_strict.findings)

        # Roadmaps are exempt from durable-contract heading and delivery-ID lints.
        roadmap = _doc(
            "type: roadmap\nid: ROADMAP-001\nstatus: proposed",
            (
                "\n## Implementation plan\n\n"
                "Track PLAN-R03B-P02B, PR #1185, Sprint 4, and Unit 3B.2B-1.\n"
            ),
        )
        self.assertEqual(
            (), check_artifact.check_text(roadmap, path="roadmap.md").findings
        )

    def test_transient_delivery_ids_and_section_skips(self) -> None:
        bad_design = _doc(
            "type: design\nid: DESIGN-003\nstatus: proposed",
            (
                "\n## Purpose and scope\n\n"
                "One-off migration mechanics live in [PLAN-R03B-P02C](../plans/phase-2c.md).\n"
                "Track `PLAN-R03B-P02B` in PR #1194, MR #42, Sprint 12, Unit `3B.2B-1`, and Slice 3B.3D.\n"
            ),
        )
        rep_bad = check_artifact.check_text(bad_design, path="design.md")
        self.assertEqual(7, len(rep_bad.findings), rep_bad.findings)
        joined = "\n".join(f.message for f in rep_bad.findings)
        for token in (
            "PLAN-R03B-P02C",
            "PLAN-R03B-P02B",
            "PR #1194",
            "MR #42",
            "Sprint 12",
            "Unit 3B.2B-1",
            "Slice 3B.3D",
        ):
            self.assertIn(token, joined)

        # Steady-state design matching clean DESIGN-003-AMENDMENT-022 plus public-domain tokens.
        steady = _doc(
            "type: design\nid: DESIGN-003\nstatus: proposed",
            (
                "\n## Target persistence design\n\n"
                "Phase A inspects filings; Phase B writes Silver tables.\n"
                "Keep Phase 1, Stage 1, Step 1, Unit 1, quote unit, and recurring backfill.\n"
                "Minimum tick unit 0.01 USD; CPU slice 0.5s; batch slice 1.5x burst; Unit 0.01; Unit 1.5x.\n"
                "Billing plans `PLAN-PRO`, PLAN-FREE, PLAN-ENTERPRISE, and PLAN-A stay valid.\n"
                "Runtime resolves `legacy-locator-map.json` read-only.\n\n"
                "## References\n\n"
                "- [PLAN-R03B-P02C](../plans/phase-2c.md) and PR #1194.\n\n"
                "## Related authorities\n\n"
                "- Sprint 12 and Unit 3B.2C-1 context.\n\n"
                "## Revision history\n\n"
                "- Landed in PR #1194.\n"
            ),
        )
        self.assertEqual(
            (), check_artifact.check_text(steady, path="steady.md").findings
        )

        # ADRs cannot add custom H2 headings, so H3 As-built / Observed under ## Context must skip.
        adr_with_h3_as_built = _doc(
            "type: adr\nid: ADR-0060\nstatus: proposed",
            (
                "\n# Canonical Bronze ownership\n\n"
                "## Context\n\n"
                "Consolidate read-only storage ownership.\n\n"
                "### As-built observations\n\n"
                "Captured during PR #1185 and PLAN-R03B-P02B audit.\n\n"
                "### Current boundary\n\n"
                "Only one service writes to Bronze.\n\n"
                "## Requirements\n\n"
                "- Single writer per root.\n\n"
                "## Alternatives\n\n"
                "| Option | Summary | Trade-offs |\n"
                "| --- | --- | --- |\n"
                "| 1. Single writer | MarketData owns Bronze | Clean boundary (from PLAN-R03B-P02B) |\n"
                "| 2. Status quo | Dual writes | Duplicate files |\n\n"
                "## Decision\n\n"
                "`ADR-0060-D1` MUST assign canonical Bronze writes solely to MarketData.\n\n"
                "## Justification\n\n"
                "Eliminates duplicate mirrors.\n\n"
                "## Consequences\n\n"
                "- Downstream readers open Bronze read-only.\n\n"
                "## Verification\n\n"
                "- Confirm read-only access succeeds.\n\n"
                "## References\n\n"
                "- PR #1185.\n"
            ),
        )
        self.assertEqual(
            (), check_artifact.check_text(adr_with_h3_as_built, path="adr.md").findings
        )

        # Wave 1 must only emit a single placeholder finding (no duplicate Check 2 finding).
        wave_doc = _doc(
            "type: design\nid: DESIGN-003\nstatus: proposed",
            "\n## Design\n\nDeliver Wave 1 outputs.\n",
        )
        rep_wave = check_artifact.check_text(wave_doc, path="wave.md")
        self.assertEqual(1, len(rep_wave.findings), rep_wave.findings)
        self.assertIn("unapproved placeholder label", rep_wave.findings[0].message)

        # Governed domain terms (e.g. PLAN-100) can be approved via existing comment syntax.
        approved_doc = _doc(
            "type: design\nid: DESIGN-009\nstatus: proposed",
            (
                "\n<!-- preflight:approved-terms PLAN-100; source=billing-glossary.md -->\n"
                "## Billing rules\n\n"
                "Apply `PLAN-100` rate card.\n"
            ),
        )
        self.assertEqual(
            (), check_artifact.check_text(approved_doc, path="approved.md").findings
        )

    def test_design_amendment_checks_and_cross_check_glossary(self) -> None:
        bad_amend = _doc(
            "type: design-amendment\nid: DESIGN-006-AMENDMENT-012\n"
            "design_id: DESIGN-006\nstatus: proposed\n"
            "based_on_revision: 1\nbased_on_ref: " + ("a" * 40) + "\n"
            "affected_scopes: [Publication]",
            (
                "\n## Current-to-target path mapping\n\n"
                "Follow DESIGN-003 for `PLAN-R03B-P02C` in Unit `3B.2C-2`.\n"
            ),
        )
        rep = check_artifact.check_text(bad_amend, path="amend.md")
        self.assertEqual(4, len(rep.findings), rep.findings)
        joined = "\n".join(f.message for f in rep.findings)
        self.assertIn("Follow DESIGN-003", joined)
        self.assertIn("Current-to-target path mapping", joined)
        self.assertIn("PLAN-R03B-P02C", joined)
        self.assertIn("Unit 3B.2C-2", joined)

        # Incorporated historical amendments skip prose-shorthand unless strict_historical=True.
        incorporated_amend = _doc(
            "type: design-amendment\nid: DESIGN-006-AMENDMENT-011\n"
            "design_id: DESIGN-006\nstatus: incorporated\n"
            "based_on_revision: 1\nbased_on_ref: " + ("a" * 40) + "\n"
            "incorporated_revision: 2\n"
            'accepted_on: "2026-12-10"\nacceptance_ref: "PR #10"\n'
            "affected_scopes: [Publication]",
            "\n## Scope\n\nFollow DESIGN-003 for publication formatting.\n",
        )
        self.assertEqual(
            (), check_artifact.check_text(incorporated_amend, path="inc.md").findings
        )
        rep_inc_strict = check_artifact.check_text(
            incorporated_amend, path="inc.md", strict_historical=True
        )
        self.assertEqual(1, len(rep_inc_strict.findings), rep_inc_strict.findings)
        self.assertIn("Follow DESIGN-003", rep_inc_strict.findings[0].message)

        # --cross-check and --glossary honor backticked glossary declarations and skip untyped plans.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            accepted_domain = root / "domain.md"
            accepted_domain.write_text(
                _doc(
                    "type: domain-model\nstatus: accepted\nrevision: 1\n"
                    'accepted_on: "2026-12-10"\nacceptance_ref: "PR #10"',
                    (
                        "\n## Glossary\n\n"
                        "- `PLAN-100`: Standard enterprise tariff.\n"
                        "| `PLAN-200` | Institutional tariff |\n"
                    ),
                ),
                encoding="utf-8",
            )
            proposed_design = root / "design.md"
            proposed_design.write_text(
                _doc(
                    "type: design\nid: DESIGN-001\nstatus: proposed",
                    "\n## Tariff handling\n\nApply `PLAN-100` and `PLAN-200` to eligible accounts.\n",
                ),
                encoding="utf-8",
            )
            untyped_plan = root / "plan.md"
            untyped_plan.write_text(
                "# Execution plan\n\nTrack PLAN-R03B-P02B in Unit `3B.2B-1` and PR #1185.\n",
                encoding="utf-8",
            )
            glossary_file = root / "glossary.md"
            glossary_file.write_text(
                "# Tariff glossary\n\n- `PLAN-100`: Enterprise\n| `PLAN-200` | Institutional |\n",
                encoding="utf-8",
            )
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            proc_cross = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cross-check",
                    str(root),
                ],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(
                0, proc_cross.returncode, proc_cross.stdout + proc_cross.stderr
            )
            proc_glos = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--glossary",
                    str(glossary_file),
                    str(proposed_design),
                ],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(
                0, proc_glos.returncode, proc_glos.stdout + proc_glos.stderr
            )


if __name__ == "__main__":
    unittest.main()
