"""Regression tests for unapproved placeholder-label linting in check_artifact.py."""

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


class CheckArtifactPlaceholderTests(unittest.TestCase):
    def test_unapproved_placeholder_labels_and_approved_term_paths(self) -> None:
        bad_design = _doc(
            "type: design\nid: DESIGN-026\nstatus: proposed",
            (
                "\n## Design\n\n"
                "Route Tier 1 receipts into Bucket A and apply Category 2 rules.\n"
            ),
        )
        rep_bad = check_artifact.check_text(bad_design, path="design.md")
        self.assertEqual(3, len(rep_bad.findings), rep_bad.findings)
        joined = "\n".join(f.message for f in rep_bad.findings)
        for lbl in ("Tier 1", "Bucket A", "Category 2"):
            self.assertIn(lbl, joined)

        exempt_contexts = _doc(
            "type: design\nid: DESIGN-026\nstatus: proposed",
            (
                "\n## Design\n\n"
                "We group a set of five categories and track a request for ISO Tariff Category.\n"
                "Legacy columns `Tier 1`, `bucket_a`, and `Category 2` stay backticked.\n\n"
                "```text\nTier 1 and Bucket A inside fenced block.\n```\n\n"
                "## Alternatives\n\n- Compare Category 1 vs Category 2 options.\n\n"
                "## As-built baseline\n\nObserved Bucket A and Tier 1 in legacy store.\n\n"
                "## References\n\n- Wave 1 roadmap note.\n"
            ),
        )
        self.assertEqual(
            (), check_artifact.check_text(exempt_contexts, path="design.md").findings
        )

        accepted_legacy = _doc(
            "type: design\nid: DESIGN-026\nstatus: accepted\nrevision: 1\n"
            'accepted_on: "2026-12-18"\nacceptance_ref: operator',
            "\n## Design\n\nLegacy Tier 1 behavior.\n",
        )
        self.assertEqual(
            (), check_artifact.check_text(accepted_legacy, path="legacy.md").findings
        )
        rep_strict = check_artifact.check_text(
            accepted_legacy, path="legacy.md", strict_historical=True
        )
        self.assertEqual(1, len(rep_strict.findings), rep_strict.findings)
        self.assertIn("Tier 1", rep_strict.findings[0].message)

        inline_approved = _doc(
            "type: design\nid: DESIGN-026\nstatus: proposed",
            (
                "\n<!-- preflight:approved-terms Tier 1 capital, Category A; source=Basel-III -->\n"
                "## Design\n\n"
                "Measure Tier 1 capital under Category A rules, not Tier 1 receipts.\n"
            ),
        )
        rep_inline = check_artifact.check_text(inline_approved, path="design.md")
        self.assertEqual(1, len(rep_inline.findings), rep_inline.findings)
        self.assertIn("Tier 1", rep_inline.findings[0].message)

        unsourced_marker = _doc(
            "type: design\nid: DESIGN-026\nstatus: proposed",
            (
                "\n<!-- preflight:approved-terms Bucket A -->\n"
                "## Design\n\nSplit into Bucket A.\n"
            ),
        )
        rep_unsourced = check_artifact.check_text(unsourced_marker, path="design.md")
        self.assertEqual(1, len(rep_unsourced.findings), rep_unsourced.findings)

    def test_glossary_cli_and_cross_check_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            glossary = tmp_path / "glossary.md"
            glossary.write_text(
                "# Glossary\n\n- Tier 1 capital: core regulatory capital under Basel III.\n"
                "- Category 2: secondary statutory class.\n",
                encoding="utf-8",
            )
            prop = tmp_path / "design-026.md"
            prop.write_text(
                _doc(
                    "type: design\nid: DESIGN-026\nstatus: proposed",
                    "\n## Design\n\nUse Tier 1 capital and Category 2 rules.\n",
                ),
                encoding="utf-8",
            )
            cli_glossary = subprocess.run(
                [sys.executable, str(SCRIPT), "--glossary", str(glossary), str(prop)],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(
                0, cli_glossary.returncode, cli_glossary.stdout + cli_glossary.stderr
            )

            # Multi-word glossary entry must NOT whitelist bare Tier 1 receipts
            bare_prop = tmp_path / "design-027.md"
            bare_prop.write_text(
                _doc(
                    "type: design\nid: DESIGN-027\nstatus: proposed",
                    "\n## Design\n\nRoute Tier 1 receipts into settlement.\n",
                ),
                encoding="utf-8",
            )
            cli_bare = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--glossary",
                    str(glossary),
                    str(bare_prop),
                ],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(1, cli_bare.returncode, cli_bare.stdout + cli_bare.stderr)
            self.assertIn("Tier 1", cli_bare.stdout)

            # Programmatic check_file parity with approved_terms
            rep_file_ok = check_artifact.check_file(
                prop, approved_terms=frozenset({"tier 1 capital", "category 2"})
            )
            self.assertEqual((), rep_file_ok.findings)

            # Repeated --glossary flags combine terms
            glossary2 = tmp_path / "glossary2.md"
            glossary2.write_text(
                "## Common Equity Tier 1 (CET1)\n\n| Additional Tier 1 | Hybrid capital |\n",
                encoding="utf-8",
            )
            multi_prop = tmp_path / "design-028.md"
            multi_prop.write_text(
                _doc(
                    "type: design\nid: DESIGN-028\nstatus: proposed",
                    "\n## Design\n\nCompute Common  Equity  Tier  1, Additional Tier 1, and Tier  1  capital.\n",
                ),
                encoding="utf-8",
            )
            cli_multi = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--glossary",
                    str(glossary),
                    "--glossary",
                    str(glossary2),
                    str(multi_prop),
                ],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(
                0, cli_multi.returncode, cli_multi.stdout + cli_multi.stderr
            )

            # --glossary error paths exit 2 (missing, symlink, non-UTF8)
            missing_glos = tmp_path / "missing.md"
            symlink_glos = tmp_path / "link.md"
            symlink_glos.symlink_to(glossary)
            bad_utf8_glos = tmp_path / "bad.md"
            bad_utf8_glos.write_bytes(b"\xff\xfe\x00")
            for bad_g in (missing_glos, symlink_glos, bad_utf8_glos):
                res_err = subprocess.run(
                    [sys.executable, str(SCRIPT), "--glossary", str(bad_g), str(prop)],
                    capture_output=True,
                    text=True,
                    env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                )
                self.assertEqual(2, res_err.returncode, f"{bad_g}: {res_err.stderr}")

            # --cross-check harvests glossary / approved-terms from accepted docs
            # without collapsing multi-word phrases or leaking fences/skipped sections
            accepted_gov = tmp_path / "req-001.md"
            accepted_gov.write_text(
                _doc(
                    "type: requirements\nid: REQUIREMENTS-001\nstatus: accepted\n"
                    'revision: 1\naccepted_on: "2026-12-18"\nacceptance_ref: op',
                    (
                        "\n## Glossary\n\n"
                        "- Tier 1 capital: Basel III core capital.\n"
                        "- Category 2: statutory filing category.\n\n"
                        "## As-built: legacy baseline\n\n"
                        "- Bucket A: legacy bucket label.\n\n"
                        "## References\n\n"
                        "- Wave 1 roadmap.\n\n"
                        "## Requirements\n\n"
                        "- REQ-001-001: Support Tier 1 capital and `Batch 3`.\n\n"
                        "```sql\nSELECT 'Lane 2' AS label;\n```\n"
                    ),
                ),
                encoding="utf-8",
            )
            cli_cross = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cross-check",
                    str(prop),
                    str(accepted_gov),
                ],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(
                0, cli_cross.returncode, cli_cross.stdout + cli_cross.stderr
            )

            leak_prop = tmp_path / "design-029.md"
            leak_prop.write_text(
                _doc(
                    "type: design\nid: DESIGN-029\nstatus: proposed",
                    (
                        "\n## Design\n\n"
                        "Route Tier 1 receipts into Bucket A for Wave 1 via Lane 2 and Batch 3.\n"
                    ),
                ),
                encoding="utf-8",
            )
            cli_leak = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cross-check",
                    str(leak_prop),
                    str(accepted_gov),
                ],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(1, cli_leak.returncode, cli_leak.stdout + cli_leak.stderr)
            for leaked in ("Tier 1", "Bucket A", "Wave 1", "Lane 2", "Batch 3"):
                self.assertIn(leaked, cli_leak.stdout)

    def test_placeholder_edge_cases_prefix_headings_comments_and_zero(self) -> None:
        # Prefix-qualified terms, double spaces, and underscore non-boundary
        prefix_doc = _doc(
            "type: design\nid: DESIGN-030\nstatus: proposed",
            (
                "\n<!-- preflight:approved-terms Common Equity Tier 1, Additional Tier 1, "
                "Tier 1 capital; source=Basel-III -->\n"
                "## Design\n\n"
                "Compute Common Equity Tier 1 and Additional  Tier  1 ratios.\n"
                "Reject Tier 1 capital_x.\n"
                "Reject x_Common Equity Tier 1.\n"
            ),
        )
        rep_pref = check_artifact.check_text(prefix_doc, path="prefix.md")
        self.assertEqual(2, len(rep_pref.findings), rep_pref.findings)

        # H2 headings checked unless skipped (including colon headings) + zero-indexed labels
        h2_doc = _doc(
            "type: design\nid: DESIGN-031\nstatus: proposed",
            (
                "\n## Tier 1 ingestion pipeline\n\n"
                "Use Tier 0 fallback when feeds fail.\n\n"
                "## As-built: Tier 2 legacy store\n\n"
                "Legacy Bucket A records.\n\n"
                "## Observed: Wave 0 snapshot\n\n"
                "Observed Group B output.\n"
            ),
        )
        rep_h2 = check_artifact.check_text(h2_doc, path="h2.md")
        self.assertEqual(2, len(rep_h2.findings), rep_h2.findings)
        joined_h2 = "\n".join(f.message for f in rep_h2.findings)
        self.assertIn("Tier 1", joined_h2)
        self.assertIn("Tier 0", joined_h2)

        # Inline HTML comments, trailing text after -->, and backticked marker examples
        comment_doc = _doc(
            "type: design\nid: DESIGN-032\nstatus: proposed",
            (
                "\n## Design\n\n"
                "<!-- note --> Route Tier 1 receipts.\n"
                "Process items <!-- Tier 2 legacy note --> now.\n"
                "<!-- multi-line\nBucket B inside comment\n--> Handle Category 3 output.\n"
                "Example syntax `<!-- preflight:approved-terms Bucket A; source=x -->` "
                "must not approve Bucket A.\n"
            ),
        )
        rep_cmt = check_artifact.check_text(comment_doc, path="cmt.md")
        self.assertEqual(3, len(rep_cmt.findings), rep_cmt.findings)
        joined_cmt = "\n".join(f.message for f in rep_cmt.findings)
        for lbl in ("Tier 1", "Category 3", "Bucket A"):
            self.assertIn(lbl, joined_cmt)
        self.assertNotIn("Tier 2", joined_cmt)
        self.assertNotIn("Bucket B", joined_cmt)

    def test_h3_as_built_exemption_and_accepted_glossary_isolation(self) -> None:
        adr_with_h3 = _doc(
            "type: adr\nid: ADR-009\nstatus: proposed",
            (
                "\n## Context\n\n"
                "### As-built observations\n\n"
                "Observed Tier 1 and Bucket A in legacy records.\n\n"
                "### Target behavior\n\n"
                "Route requests under Category 2.\n\n"
                "## Requirements\n\n- REQ-001-001: Keep customer labels explicit.\n\n"
                "## Alternatives\n\n- Keep legacy labels.\n- Introduce explicit segments.\n\n"
                "## Decision\n\nUse explicit customer segments.\n\n"
                "## Justification\n\nAvoids ambiguous opaque codes.\n\n"
                "## Consequences\n\nClearer reporting.\n\n"
                "## Verification\n\nReview exported reports.\n\n"
                "## References\n\n- None.\n"
            ),
        )
        rep_adr = check_artifact.check_text(adr_with_h3, path="adr-009.md")
        self.assertEqual(1, len(rep_adr.findings), rep_adr.findings)
        self.assertIn("Category 2", rep_adr.findings[0].message)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            accepted_req = tmp_path / "req-001.md"
            accepted_req.write_text(
                _doc(
                    "type: requirements\nid: REQUIREMENTS-001\nstatus: accepted\n"
                    'revision: 1\naccepted_on: "2026-12-18"\nacceptance_ref: op',
                    (
                        "\n## Glossary\n\n"
                        "- Tier 1 capital: core regulatory capital.\n\n"
                        "### Common Equity Tier 1 (CET1)\n\n"
                        "Core equity tier defined under Basel III.\n\n"
                        "### As-built legacy labels\n\n"
                        "- Bucket A: retired bucket name.\n"
                    ),
                ),
                encoding="utf-8",
            )
            accepted_adr = tmp_path / "adr-001.md"
            accepted_adr.write_text(
                _doc(
                    "type: adr\nid: ADR-001\nstatus: accepted\n"
                    'accepted_on: "2026-12-18"\nacceptance_ref: op',
                    (
                        "\n## Context\n\n"
                        "### Terminology\n\n"
                        "- Category 2: statutory tariff class.\n\n"
                        "## Requirements\n\n- REQ-001-002: Preserve tariff codes.\n\n"
                        "## Alternatives\n\n- Custom labels.\n- Statutory classes.\n\n"
                        "## Decision\n\nAdopt statutory tariff classes.\n\n"
                        "## Justification\n\nAligns with external filings.\n\n"
                        "## Consequences\n\nConsistent filings.\n\n"
                        "## Verification\n\nValidate filing exports.\n\n"
                        "## References\n\n- None.\n"
                    ),
                ),
                encoding="utf-8",
            )
            ok_prop = tmp_path / "design-010.md"
            ok_prop.write_text(
                _doc(
                    "type: design\nid: DESIGN-010\nstatus: proposed",
                    "\n## Design\n\nMeasure Common Equity Tier 1 and Tier 1 capital under Category 2 rules.\n",
                ),
                encoding="utf-8",
            )
            res_ok = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cross-check",
                    str(ok_prop),
                    str(accepted_req),
                    str(accepted_adr),
                ],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)

            leak_prop = tmp_path / "design-011.md"
            leak_prop.write_text(
                _doc(
                    "type: design\nid: DESIGN-011\nstatus: proposed",
                    "\n## Design\n\nRoute Bucket A into Tier 1 capital.\n",
                ),
                encoding="utf-8",
            )
            res_leak = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cross-check",
                    str(leak_prop),
                    str(accepted_req),
                    str(accepted_adr),
                ],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(1, res_leak.returncode, res_leak.stdout + res_leak.stderr)
            self.assertIn("Bucket A", res_leak.stdout)

    def test_bold_period_glossary_leadins_and_non_term_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            glossary = tmp_path / "glossary.md"
            glossary.write_text(
                (
                    "# Glossary\n\n"
                    "- **Tier 1 capital.** Core equity under Basel III: common shares and retained earnings.\n"
                    "- **Category 2**. Secondary statutory class — requires dual review.\n"
                    "- **Bucket A.** High-priority queue (SLA - 5 seconds).\n"
                    "- **Note.** Tier 1: forbidden.\n"
                    "- **Note: Never use Tier 1.**\n"
                ),
                encoding="utf-8",
            )
            prop = tmp_path / "design-030.md"
            prop.write_text(
                _doc(
                    "type: design\nid: DESIGN-030\nstatus: proposed",
                    "\n## Design\n\nApply Tier 1 capital, Category 2, and Bucket A rules.\n",
                ),
                encoding="utf-8",
            )
            res_ok = subprocess.run(
                [sys.executable, str(SCRIPT), "--glossary", str(glossary), str(prop)],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)

            bare = tmp_path / "design-031.md"
            bare.write_text(
                _doc(
                    "type: design\nid: DESIGN-031\nstatus: proposed",
                    "\n## Design\n\nRoute Tier 1 receipts.\n",
                ),
                encoding="utf-8",
            )
            res_bare = subprocess.run(
                [sys.executable, str(SCRIPT), "--glossary", str(glossary), str(bare)],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(1, res_bare.returncode, res_bare.stdout + res_bare.stderr)
            self.assertIn("Tier 1", res_bare.stdout)

            accepted_req = tmp_path / "req-030.md"
            accepted_req.write_text(
                _doc(
                    "type: requirements\n"
                    "id: REQUIREMENTS-030\n"
                    "status: accepted\n"
                    "revision: 1\n"
                    'accepted_on: "2026-12-10"\n'
                    'acceptance_ref: "PR #30"',
                    (
                        "\n## Glossary\n\n"
                        "- **Tier 1 capital.** Core equity: common shares.\n"
                        "- **Category 2**. Secondary class — dual review.\n"
                        "- **Bucket A.** High-priority queue (SLA - 5 seconds).\n"
                        "- **Note.** Tier 1: forbidden.\n"
                        "- **Note: Never use Tier 1.**\n"
                    ),
                ),
                encoding="utf-8",
            )
            res_cross_ok = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cross-check",
                    str(prop),
                    str(accepted_req),
                ],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(
                0, res_cross_ok.returncode, res_cross_ok.stdout + res_cross_ok.stderr
            )
            res_cross_bare = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cross-check",
                    str(bare),
                    str(accepted_req),
                ],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(
                1,
                res_cross_bare.returncode,
                res_cross_bare.stdout + res_cross_bare.stderr,
            )
            self.assertIn("Tier 1", res_cross_bare.stdout)


if __name__ == "__main__":
    unittest.main()
