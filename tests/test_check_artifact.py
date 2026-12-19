import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "shared" / "check_artifact.py"
DEPLOY = ROOT / "deploy.py"

sys.path.insert(0, str(ROOT / "shared"))
import check_artifact  # noqa: E402

ADR_BODY = """
# ADR-001: Example decision

## Context

Context text.

## Requirements

Requirement summary.

## Alternatives

### Option A

Details.

### Option B

Keep status quo.

## Decision

Choose Option A.

## Justification

Evidence.

## Consequences

Tradeoffs.

## Verification

Observed proof.

## References

- [artifacts](artifacts.md)
"""


def doc(frontmatter: str, body: str = "\nBody text.\n") -> str:
    return f"---\n{frontmatter.strip()}\n---\n{body}"


class CheckArtifactMetadataTests(unittest.TestCase):
    def assert_ok(
        self, text: str, *, allow_extra_keys: bool = False
    ) -> check_artifact.FileReport:
        report = check_artifact.check_text(
            text, path="doc.md", allow_extra_keys=allow_extra_keys
        )
        self.assertEqual((), report.findings, report.findings)
        return report

    def assert_fails(
        self, text: str, expected_fragment: str, *, allow_extra_keys: bool = False
    ) -> check_artifact.FileReport:
        report = check_artifact.check_text(
            text, path="doc.md", allow_extra_keys=allow_extra_keys
        )
        self.assertTrue(report.findings, "expected findings but passed")
        joined = "\n".join(f.message for f in report.findings)
        self.assertIn(expected_fragment, joined)
        return report

    def test_all_nine_types_and_seven_lifecycle_situations_pass(self) -> None:
        cases = [
            (
                "requirements_initial",
                doc("type: requirements\nid: REQUIREMENTS-001\nstatus: proposed"),
            ),
            (
                "domain_model_accepted",
                doc(
                    "type: domain-model\nstatus: accepted\nrevision: 1\n"
                    'accepted_on: "2026-12-03"\nacceptance_ref: PR #10'
                ),
            ),
            (
                "domain_workflow_proposed_revision",
                doc(
                    "type: domain-workflow\nstatus: proposed\n"
                    "based_on_revision: 2\nbased_on_ref: 0123456789abcdef"
                ),
            ),
            (
                "architecture_superseded_reason",
                doc(
                    "type: architecture\nid: ARCH-002\nstatus: superseded\nrevision: 3\n"
                    'accepted_on: "2026-11-10"\nacceptance_ref: ADR-001\n'
                    "supersession_reason: Retired single-node topology"
                ),
            ),
            (
                "adr_proposed_replacement",
                doc(
                    "type: adr\nid: ADR-006\nstatus: proposed\nsupersedes: ADR-003",
                    ADR_BODY,
                ),
            ),
            (
                "adr_accepted",
                doc(
                    'type: adr\nid: ADR-001\nstatus: accepted\naccepted_on: "2026-12-03"\n'
                    'acceptance_ref: "#user-approval"',
                    ADR_BODY,
                ),
            ),
            (
                "adr_superseded",
                doc(
                    'type: adr\nid: ADR-003\nstatus: superseded\naccepted_on: "2026-11-01"\n'
                    'acceptance_ref: "commit abc123"\nsuperseded_by:\n  - ADR-006\n  - ADR-007',
                    ADR_BODY,
                ),
            ),
            (
                "design_accepted",
                doc(
                    "type: design\nid: DESIGN-004\nstatus: accepted\nrevision: 2\n"
                    "accepted_on: '2026-11-10'\nacceptance_ref: https://example.com/pr/4#top"
                ),
            ),
            (
                "api_contract_inline_paths",
                doc(
                    "type: api-contract\nid: API-001\nstatus: proposed\n"
                    "contract_paths: [docs/apis/api-001/openapi.yaml, docs/apis/api-001/events.yaml]"
                ),
            ),
            (
                "roadmap_superseded_by_scalar",
                doc(
                    "type: roadmap\nid: ROADMAP-001\nstatus: superseded\nrevision: 1\n"
                    'accepted_on: "2026-12-01"\nacceptance_ref: "meeting notes"\n'
                    "superseded_by: ROADMAP-002\nsupersedes:\n  - docs/roadmaps/roadmap-000.md"
                ),
            ),
            (
                "design_amendment_proposed",
                doc(
                    "type: design-amendment\nid: DESIGN-004-AMENDMENT-001\n"
                    "design_id: DESIGN-004\nstatus: proposed\nbased_on_revision: 2\n"
                    "based_on_ref: deadbeef\naffected_scopes:\n  - Retry recovery"
                ),
            ),
            (
                "design_amendment_rejected",
                doc(
                    "type: design-amendment\nid: DESIGN-004-AMENDMENT-002\n"
                    "design_id: DESIGN-004\nstatus: rejected\nbased_on_revision: 2\n"
                    "based_on_ref: deadbeef\naffected_scopes: [Retry recovery]"
                ),
            ),
            (
                "design_amendment_incorporated",
                doc(
                    "type: design-amendment\nid: DESIGN-004-AMENDMENT-003\n"
                    "design_id: DESIGN-004\nstatus: incorporated\nbased_on_revision: 2\n"
                    "based_on_ref: deadbeef\naffected_scopes:\n  - Retry recovery\n"
                    'incorporated_revision: 3\naccepted_on: "2026-11-10"\n'
                    'acceptance_ref: "PR 42"'
                ),
            ),
        ]
        for label, content in cases:
            with self.subTest(label=label):
                self.assert_ok(content)

    def test_identity_and_type_specific_field_validation(self) -> None:
        self.assert_fails(
            doc("type: unknown\nid: X-001\nstatus: proposed"),
            "invalid document type",
        )
        self.assert_fails(
            doc("type: requirements\nstatus: proposed"),
            "missing required field 'id'",
        )
        self.assert_fails(
            doc("type: requirements\nid: REQUIREMENTS-01\nstatus: proposed"),
            "does not match",
        )
        self.assert_fails(
            doc("type: domain-model\nid: MODEL-001\nstatus: proposed"),
            "forbidden for type 'domain-model'",
        )
        self.assert_fails(
            doc("type: domain-workflow\nid: WF-001\nstatus: proposed"),
            "forbidden for type 'domain-workflow'",
        )
        self.assert_fails(
            doc("type: api-contract\nid: API-001\nstatus: proposed"),
            "missing required field 'contract_paths'",
        )
        self.assert_fails(
            doc(
                "type: api-contract\nid: API-001\nstatus: proposed\ncontract_paths: openapi.yaml"
            ),
            "nonempty list",
        )
        self.assert_fails(
            doc(
                "type: design\nid: DESIGN-001\nstatus: proposed\ncontract_paths:\n  - a.yaml"
            ),
            "forbidden for type 'design'",
        )
        self.assert_fails(
            doc(
                "type: design\nid: DESIGN-001\nstatus: proposed\n"
                "design_id: DESIGN-001\naffected_scopes: [Auth]"
            ),
            "forbidden for type 'design'",
        )
        self.assert_fails(
            doc(
                "type: design-amendment\nid: DESIGN-005-AMENDMENT-001\n"
                "design_id: DESIGN-004\nstatus: proposed\nbased_on_revision: 1\n"
                "based_on_ref: abc\naffected_scopes: [Auth]"
            ),
            "does not match design_id",
        )
        self.assert_fails(
            doc(
                "type: design-amendment\nid: DESIGN-004-AMENDMENT-001\n"
                "design_id: DESIGN-004\nstatus: proposed\nbased_on_revision: 1\n"
                "based_on_ref: abc"
            ),
            "missing required field 'affected_scopes'",
        )

    def test_lifecycle_violations_and_type_specific_exceptions(self) -> None:
        # Proposed with partial baseline fields or forbidden acceptance/revision fields
        self.assert_fails(
            doc("type: design\nid: DESIGN-001\nstatus: proposed\nbased_on_revision: 1"),
            "requires 'based_on_ref'",
        )
        self.assert_fails(
            doc("type: design\nid: DESIGN-001\nstatus: proposed\nbased_on_ref: abc123"),
            "requires 'based_on_revision'",
        )
        self.assert_fails(
            doc("type: design\nid: DESIGN-001\nstatus: proposed\nrevision: 1"),
            "forbidden when status is 'proposed'",
        )

        # ADR forbids revision and baseline fields
        self.assert_fails(
            doc(
                "type: adr\nid: ADR-002\nstatus: proposed\nbased_on_revision: 1\n"
                "based_on_ref: abc123",
                ADR_BODY,
            ),
            "forbidden for type 'adr'",
        )
        self.assert_fails(
            doc(
                "type: adr\nid: ADR-002\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-03"\nacceptance_ref: PR1',
                ADR_BODY,
            ),
            "forbidden for type 'adr'",
        )
        self.assert_fails(
            doc("type: adr\nid: ADR-002\nstatus: rejected", ADR_BODY),
            "invalid status 'rejected'",
        )

        # Accepted / superseded non-ADR checks
        self.assert_fails(
            doc(
                'type: design\nid: DESIGN-001\nstatus: accepted\naccepted_on: "2026-12-03"\n'
                "acceptance_ref: PR1"
            ),
            "missing required field 'revision'",
        )
        self.assert_fails(
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-03"\nacceptance_ref: PR1\nbased_on_revision: 1'
            ),
            "forbidden when status is 'accepted'",
        )
        self.assert_fails(
            doc(
                "type: design\nid: DESIGN-001\nstatus: superseded\nrevision: 1\n"
                'accepted_on: "2026-12-03"\nacceptance_ref: PR1'
            ),
            "requires 'superseded_by' or 'supersession_reason'",
        )
        self.assert_fails(
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-03"\nacceptance_ref: PR1\nsuperseded_by: DESIGN-002'
            ),
            "forbidden when status is 'accepted'",
        )

        # Design amendment rules
        self.assert_fails(
            doc(
                "type: design-amendment\nid: DESIGN-004-AMENDMENT-001\n"
                "design_id: DESIGN-004\nstatus: accepted\nbased_on_revision: 1\n"
                "based_on_ref: abc\naffected_scopes: [Core]"
            ),
            "invalid status 'accepted'",
        )
        self.assert_fails(
            doc(
                "type: design-amendment\nid: DESIGN-004-AMENDMENT-001\n"
                "design_id: DESIGN-004\nstatus: proposed\nbased_on_revision: 1\n"
                "based_on_ref: abc\naffected_scopes: [Core]\nsupersedes: DESIGN-003"
            ),
            "forbidden for type 'design-amendment'",
        )
        self.assert_fails(
            doc(
                "type: design-amendment\nid: DESIGN-004-AMENDMENT-001\n"
                "design_id: DESIGN-004\nstatus: proposed\nbased_on_revision: 1\n"
                "based_on_ref: abc\naffected_scopes: [Core]\nincorporated_revision: 2"
            ),
            "forbidden for design-amendment with status 'proposed'",
        )
        for bad_inc in (1, 2):
            with self.subTest(incorporated_revision=bad_inc):
                self.assert_fails(
                    doc(
                        "type: design-amendment\nid: DESIGN-004-AMENDMENT-001\n"
                        "design_id: DESIGN-004\nstatus: incorporated\nbased_on_revision: 2\n"
                        "based_on_ref: abc\naffected_scopes: [Core]\n"
                        f'incorporated_revision: {bad_inc}\naccepted_on: "2026-12-03"\n'
                        "acceptance_ref: PR1"
                    ),
                    "must exceed 'based_on_revision'",
                )

    def test_dates_integers_placeholders_and_frontmatter_syntax(self) -> None:
        # Unquoted date and invalid calendar dates
        self.assert_fails(
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                "accepted_on: 2026-12-03\nacceptance_ref: PR1"
            ),
            "must be a quoted ISO date",
        )
        for bad_date in ('"2026-02-30"', '"2025-02-29"', '"2026-13-01"', '"20261203"'):
            with self.subTest(bad_date=bad_date):
                self.assert_fails(
                    doc(
                        "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                        f"accepted_on: {bad_date}\nacceptance_ref: PR1"
                    ),
                    "accepted_on",
                )
        self.assert_ok(
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2024-02-29"\nacceptance_ref: PR1'
            )
        )

        # Revision integer checks (bools, strings, <=0, leading zeros)
        for bad_rev in ('"1"', "true", "false", "0", "-2", "1.5", "01"):
            with self.subTest(bad_rev=bad_rev):
                self.assert_fails(
                    doc(
                        f"type: design\nid: DESIGN-001\nstatus: accepted\nrevision: {bad_rev}\n"
                        'accepted_on: "2026-12-03"\nacceptance_ref: PR1'
                    ),
                    "revision",
                )

        # Angle-bracket placeholders in scalars, inline lists, and block lists
        self.assert_fails(
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-03"\nacceptance_ref: "<approval record>"'
            ),
            "unresolved placeholder",
        )
        self.assert_fails(
            doc(
                "type: api-contract\nid: API-001\nstatus: proposed\n"
                "contract_paths: [docs/apis/<name>/openapi.yaml]"
            ),
            "unresolved placeholder",
        )
        self.assert_fails(
            doc(
                "type: api-contract\nid: API-001\nstatus: proposed\n"
                "contract_paths:\n  - docs/apis/<name>/openapi.yaml"
            ),
            "unresolved placeholder",
        )

        # Duplicate keys, missing/unclosed frontmatter, null/empty, nested mappings
        self.assert_fails(
            doc(
                "type: requirements\nid: REQUIREMENTS-001\nid: REQUIREMENTS-002\nstatus: proposed"
            ),
            "duplicate frontmatter key 'id'",
        )
        self.assert_fails(
            doc(
                'type: requirements\n"type": adr\nid: REQUIREMENTS-001\nstatus: proposed'
            ),
            "duplicate frontmatter key 'type'",
        )
        self.assert_fails("# No frontmatter\n", "missing opening frontmatter")
        self.assert_fails("\n---\ntype: adr\n---\n", "missing opening frontmatter")
        self.assert_fails(
            "---\ntype: requirements\nstatus: proposed\n", "unclosed YAML frontmatter"
        )
        for empty_val in ("null", "~", "None", '""', "''", "[]", ""):
            with self.subTest(empty_val=empty_val):
                self.assert_fails(
                    doc(
                        f"type: api-contract\nid: API-001\nstatus: proposed\ncontract_paths: {empty_val}"
                    ),
                    "contract_paths",
                )
        self.assert_fails(
            doc(
                "type: requirements\nid: REQUIREMENTS-001\nstatus: proposed\nextra:\n  nested: 1"
            ),
            "nested mapping",
        )
        self.assert_fails(
            doc(
                "type: requirements\nid: REQUIREMENTS-001\nstatus: proposed\nextra: {a: b}"
            ),
            "unsupported YAML syntax",
        )
        self.assert_fails(
            doc("type: requirements\nid: REQUIREMENTS-001\nstatus: proposed\nbad line"),
            "unsupported YAML syntax",
        )
        self.assert_ok(
            "---\r\ntype: requirements\r\nid: REQUIREMENTS-001\r\nstatus: proposed\r\n---\r\nBody\r\n"
        )


class CheckArtifactBodyTests(unittest.TestCase):
    def _adr(self, body: str) -> str:
        return doc(
            'type: adr\nid: ADR-001\nstatus: accepted\naccepted_on: "2026-12-03"\n'
            'acceptance_ref: "#approval"',
            body,
        )

    def _req(self, body: str) -> str:
        return doc("type: requirements\nid: REQUIREMENTS-001\nstatus: proposed", body)

    def test_adr_headings_exact_order_subsections_and_fences(self) -> None:
        fenced_adr = self._adr(
            ADR_BODY
            + "\n```markdown\n## Fake Inside Backticks\n```\n"
            + "\n~~~~markdown\n```\n## Fake Inside Tildes\n```\n~~~~\n"
            + "\n````markdown\n```\n## Fake Nested Fence\n```\n````\n"
            + "\n### Additional subsection is allowed\n"
        )
        report = check_artifact.check_text(fenced_adr, path="adr.md")
        self.assertEqual((), report.findings, report.findings)

        closing_hash_adr = self._adr(ADR_BODY.replace("## Context", "## Context ##"))
        self.assertEqual((), check_artifact.check_text(closing_hash_adr).findings)

    def test_adr_headings_missing_extra_duplicate_and_out_of_order(self) -> None:
        missing = self._adr(
            ADR_BODY.replace("## Verification\n\nObserved proof.\n", "")
        )
        report = check_artifact.check_text(missing, path="adr.md")
        self.assertIn(
            "missing required ADR level-two heading 'Verification'",
            report.findings[0].message,
        )

        extra = self._adr(ADR_BODY + "\n## Notes\n\nExtra section.\n")
        report = check_artifact.check_text(extra, path="adr.md")
        self.assertEqual(1, len(report.findings))
        self.assertIn(
            "unexpected ADR level-two heading 'Notes'", report.findings[0].message
        )
        self.assertIsNotNone(report.findings[0].line)

        dup = self._adr(ADR_BODY + "\n## Context\n\nAgain.\n")
        report = check_artifact.check_text(dup, path="adr.md")
        self.assertEqual(1, len(report.findings))
        self.assertIn(
            "duplicate ADR level-two heading 'Context'", report.findings[0].message
        )

        reordered = self._adr(
            "# ADR-001\n\n"
            "## Context\n\n## Requirements\n\n## Decision\n\n## Alternatives\n\n"
            "## Justification\n\n## Consequences\n\n## Verification\n\n## References\n"
        )
        report = check_artifact.check_text(reordered, path="adr.md")
        self.assertEqual(1, len(report.findings))
        self.assertIn("out-of-order ADR level-two heading", report.findings[0].message)
        self.assertIsNotNone(report.findings[0].line)

    def test_requirements_duplicate_definitions_vs_cross_references_and_fences(
        self,
    ) -> None:
        valid_req = self._req(
            "\n## Obligations\n\n"
            "### REQ-001-001: Validate input\n\nMust validate input.\n\n"
            "- REQ-001-002: Reject invalid input cleanly.\n"
            "- **REQ-001-003:** Emit status code 1.\n\n"
            "## Acceptance criteria\n\n"
            "- AC-1: verifies REQ-001-001 and REQ-001-002.\n"
            "Prose mentioning REQ-001-001: REQ-001-003 is also covered.\n\n"
            "```markdown\n"
            "- REQ-001-001: example in fenced code\n"
            "### REQ-001-002: heading in fenced code\n"
            "```\n\n"
            "~~~\n"
            "- REQ-001-003: example in tilde fence\n"
            "~~~\n"
        )
        self.assertEqual(
            (), check_artifact.check_text(valid_req, path="req.md").findings
        )

        dup_req = self._req(
            "\n### REQ-001-001: First definition\n\n"
            "- REQ-001-002: Second requirement\n\n"
            "- **REQ-001-001:** Duplicate bullet definition\n\n"
            "#### REQ-001-002 Duplicate heading definition\n"
        )
        report = check_artifact.check_text(dup_req, path="req.md")
        self.assertEqual(2, len(report.findings))
        self.assertIn("REQ-001-001", report.findings[0].message)
        self.assertIn("first defined at line 7", report.findings[0].message)
        self.assertEqual(11, report.findings[0].line)
        self.assertIn("REQ-001-002", report.findings[1].message)
        self.assertIn("first defined at line 9", report.findings[1].message)
        self.assertEqual(13, report.findings[1].line)


class CheckArtifactCLITests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_cli(
        self,
        *args: str | Path,
        script: Path = SCRIPT,
        cwd: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), *map(str, args)],
            capture_output=True,
            text=True,
            cwd=cwd,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_allow_extra_keys_and_json_and_exit_codes(self) -> None:
        extra_doc = self.root / "extra.md"
        extra_doc.write_text(
            doc(
                "type: requirements\nid: REQUIREMENTS-001\nstatus: proposed\nowner: team-a"
            ),
            encoding="utf-8",
        )
        # Fails without --allow-extra-keys
        res_fail = self.run_cli(extra_doc)
        self.assertEqual(1, res_fail.returncode)
        self.assertIn("unknown frontmatter key 'owner'", res_fail.stdout)

        # Passes with --allow-extra-keys
        res_ok = self.run_cli("--allow-extra-keys", extra_doc)
        self.assertEqual(0, res_ok.returncode, res_ok.stderr)
        self.assertEqual(f"PASS {extra_doc}\n", res_ok.stdout)

        # --allow-extra-keys still rejects type-forbidden Preflight fields
        forbidden_extra = self.root / "forbidden-extra.md"
        forbidden_extra.write_text(
            doc(
                "type: design\nid: DESIGN-001\nstatus: proposed\n"
                "owner: team-a\ncontract_paths: [a.yaml]"
            ),
            encoding="utf-8",
        )
        res_forbidden = self.run_cli("--allow-extra-keys", forbidden_extra)
        self.assertEqual(1, res_forbidden.returncode)
        self.assertIn("forbidden for type 'design'", res_forbidden.stdout)

        # JSON output with one passing and one failing file
        bad_doc = self.root / "bad.md"
        bad_doc.write_text(doc("type: design\nstatus: proposed"), encoding="utf-8")
        res_json = self.run_cli("--json", "--allow-extra-keys", extra_doc, bad_doc)
        self.assertEqual(1, res_json.returncode)
        payload = json.loads(res_json.stdout)
        self.assertIs(payload["ok"], False)
        self.assertEqual(2, len(payload["files"]))
        self.assertEqual([], payload["files"][0]["findings"])
        self.assertEqual("requirements", payload["files"][0]["type"])
        self.assertEqual("proposed", payload["files"][0]["status"])
        self.assertEqual(1, len(payload["files"][1]["findings"]))
        self.assertIsNone(payload["files"][1]["findings"][0]["line"])

        # Text output formatting when line is None vs int
        res_text = self.run_cli(bad_doc)
        self.assertEqual(1, res_text.returncode)
        self.assertIn(f"{bad_doc}: missing required field 'id'", res_text.stdout)

    def test_exit_code_2_on_io_and_encoding_errors(self) -> None:
        missing = self.root / "missing.md"
        self.assertEqual(2, self.run_cli(missing).returncode)

        directory = self.root / "dir"
        directory.mkdir()
        self.assertEqual(2, self.run_cli(directory).returncode)

        target_file = self.root / "real.md"
        target_file.write_text(
            doc("type: requirements\nid: REQUIREMENTS-001\nstatus: proposed"),
            encoding="utf-8",
        )
        link = self.root / "link.md"
        link.symlink_to(target_file)
        res_link = self.run_cli(link)
        self.assertEqual(2, res_link.returncode)
        self.assertIn("symlinks", res_link.stderr)

        bad_utf8 = self.root / "bad_utf8.md"
        bad_utf8.write_bytes(b"\xff\xfe---\n")
        self.assertEqual(2, self.run_cli(bad_utf8).returncode)

        oversized = self.root / "oversized.md"
        oversized.write_bytes(
            b"---\ntype: requirements\nid: REQUIREMENTS-001\nstatus: proposed\n---\n"
            + (b"a" * (2 * 1024 * 1024))
        )
        res_big = self.run_cli(oversized)
        self.assertEqual(2, res_big.returncode)
        self.assertIn("exceeds", res_big.stderr)

        if hasattr(os, "mkfifo"):
            fifo = self.root / "pipe.md"
            os.mkfifo(fifo)
            res_fifo = subprocess.run(
                [sys.executable, str(SCRIPT), str(fifo)],
                capture_output=True,
                text=True,
                timeout=5,
            )
            self.assertEqual(2, res_fifo.returncode)
            self.assertIn("regular", res_fifo.stderr)

    def test_sanitized_accepted_adr_passes(self) -> None:
        adr_path = self.root / "adr-001-example-decision.md"
        adr_path.write_text(
            doc(
                'type: adr\nid: ADR-001\nstatus: accepted\naccepted_on: "2026-12-03"\n'
                'acceptance_ref: "PR #1"',
                ADR_BODY,
            ),
            encoding="utf-8",
        )
        result = self.run_cli(adr_path)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual(f"PASS {adr_path}\n", result.stdout)

    def test_isolated_package_install_embeds_and_runs_standalone(self) -> None:
        target = self.root / "installed" / "skills"
        install = subprocess.run(
            [
                sys.executable,
                str(DEPLOY),
                "install",
                "--target",
                str(target),
                "--all",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, install.returncode, install.stderr)

        sample_ok = self.root / "sample-adr.md"
        sample_ok.write_text(
            doc(
                'type: adr\nid: ADR-009\nstatus: accepted\naccepted_on: "2026-12-03"\n'
                'acceptance_ref: "PR #99"',
                ADR_BODY,
            ),
            encoding="utf-8",
        )
        sample_bad = self.root / "sample-bad.md"
        sample_bad.write_text(
            doc("type: adr\nid: ADR-009\nstatus: proposed\nrevision: 1", ADR_BODY),
            encoding="utf-8",
        )

        for skill in ("define-change", "design-solution"):
            with self.subTest(skill=skill):
                checker = (
                    target / skill / "references" / "_shared" / "check_artifact.py"
                )
                self.assertTrue(checker.is_file())
                res_ok = self.run_cli(
                    "--json", sample_ok, script=checker, cwd=self.root
                )
                self.assertEqual(0, res_ok.returncode, res_ok.stderr)
                self.assertIs(json.loads(res_ok.stdout)["ok"], True)

                res_bad = self.run_cli(sample_bad, script=checker, cwd=self.root)
                self.assertEqual(1, res_bad.returncode)
                self.assertIn("forbidden", res_bad.stdout)


class CheckArtifactCrossCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_cli(
        self, *args: str | Path, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            capture_output=True,
            text=True,
            cwd=cwd,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def write(self, rel_path: str, content: str) -> Path:
        path = self.root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def _adr_doc(
        self, frontmatter: str, extra_body: str = "", *, title_id: str | None = None
    ) -> str:
        resolved_id = title_id
        if resolved_id is None:
            for line in frontmatter.splitlines():
                if line.startswith("id:"):
                    resolved_id = line.split(":", 1)[1].strip()
                    break
        body = ADR_BODY.replace("ADR-001", resolved_id or "ADR-001", 1)
        return doc(frontmatter, body + extra_body)

    def _init_git_repo(self) -> tuple[Path, str, str]:
        repo = self.root / "repo"
        repo.mkdir()
        subprocess.run(
            ["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True
        )
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=repo,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=repo,
            check=True,
            capture_output=True,
        )
        contract_dir = repo / "docs" / "apis" / "api-001"
        contract_dir.mkdir(parents=True)
        (contract_dir / "openapi.yaml").write_text("openapi: 3.1.0\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "initial"],
            cwd=repo,
            check=True,
            capture_output=True,
        )
        commit_sha = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        tree_sha = subprocess.run(
            ["git", "rev-parse", "HEAD^{tree}"],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        return repo, commit_sha, tree_sha

    def test_backwards_compat_without_cross_check_and_invalid_repo_root(self) -> None:
        docs_dir = self.root / "docs"
        docs_dir.mkdir()
        adr_file = self.write(
            "docs/adr-001.md",
            self._adr_doc(
                'type: adr\nid: ADR-001\nstatus: accepted\naccepted_on: "2026-12-03"\nacceptance_ref: PR1'
            ),
        )

        res_dir = self.run_cli(docs_dir)
        self.assertEqual(2, res_dir.returncode)
        self.assertIn("not a regular file", res_dir.stderr)

        res_json = self.run_cli("--json", adr_file)
        self.assertEqual(0, res_json.returncode, res_json.stderr)
        payload = json.loads(res_json.stdout)
        self.assertEqual({"ok", "files"}, set(payload.keys()))
        self.assertIs(payload["ok"], True)

        res_missing_root = self.run_cli(
            "--cross-check", "--repo-root", self.root / "missing", docs_dir
        )
        self.assertEqual(2, res_missing_root.returncode)
        self.assertIn("invalid --repo-root", res_missing_root.stderr)

        res_file_root = self.run_cli("--cross-check", "--repo-root", adr_file, docs_dir)
        self.assertEqual(2, res_file_root.returncode)
        self.assertIn("not a directory", res_file_root.stderr)

    def test_directory_scan_skips_non_frontmatter_deduplicates_and_refuses_symlinks(
        self,
    ) -> None:
        docs_dir = self.root / "docs"
        self.write("docs/README.md", "# Docs Index\n\nNo frontmatter here.\n")
        self.write("docs/empty.md", "")
        self.write("docs/notes.txt", "---\nnot markdown\n---\n")
        adr = self.write(
            "docs/decisions/adr-001.md",
            self._adr_doc(
                'type: adr\nid: ADR-001\nstatus: accepted\naccepted_on: "2026-12-03"\nacceptance_ref: PR1'
            ),
        )
        req = self.write(
            "docs/requirements/req-001.md",
            doc(
                "type: requirements\nid: REQUIREMENTS-001\nstatus: proposed",
                "\n- REQ-001-001: Keep logs.\n",
            ),
        )

        res = self.run_cli("--cross-check", "--json", docs_dir, adr)
        self.assertEqual(0, res.returncode, res.stderr + res.stdout)
        payload = json.loads(res.stdout)
        self.assertIs(payload["ok"], True)
        self.assertEqual(2, len(payload["files"]))
        self.assertEqual({str(adr), str(req)}, {f["path"] for f in payload["files"]})
        self.assertEqual([], payload["cross_findings"])

        outside_target = self.root / "outside.md"
        outside_target.write_text(
            "---\ntype: adr\nid: ADR-999\nstatus: proposed\n---\n", encoding="utf-8"
        )
        symlink_md = docs_dir / "linked.md"
        symlink_md.symlink_to(outside_target)
        res_sym = self.run_cli("--cross-check", docs_dir)
        self.assertEqual(2, res_sym.returncode)
        self.assertIn("symlinks", res_sym.stderr)
        symlink_md.unlink()

        broken_md = docs_dir / "broken.md"
        broken_md.symlink_to(self.root / "does-not-exist.md")
        res_broken = self.run_cli("--cross-check", docs_dir)
        self.assertEqual(2, res_broken.returncode)
        self.assertIn("symlinks", res_broken.stderr)
        broken_md.unlink()

        sym_dir = self.root / "docs-link"
        sym_dir.symlink_to(docs_dir)
        res_sym_dir = self.run_cli("--cross-check", sym_dir)
        self.assertEqual(2, res_sym_dir.returncode)
        self.assertIn("symlinks", res_sym_dir.stderr)

        plain_dir = self.root / "plain-only"
        self.write("plain-only/README.md", "# Plain\n")
        res_empty = self.run_cli("--cross-check", "--json", plain_dir)
        self.assertEqual(0, res_empty.returncode, res_empty.stderr)
        empty_payload = json.loads(res_empty.stdout)
        self.assertIs(empty_payload["ok"], True)
        self.assertEqual([], empty_payload["files"])
        self.assertEqual([], empty_payload["cross_findings"])

        unclosed_dir = self.root / "unclosed-dir"
        self.write(
            "unclosed-dir/bad.md", "---\ntype: adr\nid: ADR-010\nstatus: proposed\n"
        )
        res_unclosed = self.run_cli("--cross-check", unclosed_dir)
        self.assertEqual(1, res_unclosed.returncode)
        self.assertIn("unclosed YAML frontmatter", res_unclosed.stdout)

    def test_duplicate_document_ids_and_idless_types(self) -> None:
        a = self.write(
            "docs/adr-a.md",
            self._adr_doc(
                'type: adr\nid: ADR-001\nstatus: accepted\naccepted_on: "2026-12-03"\nacceptance_ref: PR1'
            ),
        )
        b = self.write(
            "docs/adr-b.md",
            self._adr_doc("type: adr\nid: ADR-001\nstatus: proposed"),
        )
        self.write("docs/model-1.md", doc("type: domain-model\nstatus: proposed"))
        self.write("docs/model-2.md", doc("type: domain-model\nstatus: proposed"))

        res = self.run_cli("--cross-check", "--json", self.root / "docs")
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        self.assertIs(payload["ok"], False)
        self.assertEqual(1, len(payload["cross_findings"]))
        cf = payload["cross_findings"][0]
        self.assertEqual(str(b), cf["path"])
        self.assertEqual(3, cf["line"])
        self.assertIn("duplicate document ID 'ADR-001'", cf["message"])
        self.assertIn(str(a), cf["message"])

    def test_supersedes_superseded_by_symmetry_by_id_and_path(self) -> None:
        docs = [
            check_artifact.CrossArtifactDoc(
                path="docs/adr-001.md",
                doc_type="adr",
                doc_id="ADR-001",
                status="superseded",
                superseded_by=("ADR-002",),
            ),
            check_artifact.CrossArtifactDoc(
                path="docs/adr-002.md",
                doc_type="adr",
                doc_id="ADR-002",
                status="accepted",
                supersedes=("ADR-001", "ADR-000"),
            ),
        ]
        self.assertEqual([], check_artifact.check_cross_artifacts(docs))

        mixed = [
            check_artifact.CrossArtifactDoc(
                path=str(self.root / "docs/domain/models/auth-v1.md"),
                doc_type="domain-model",
                doc_id=None,
                status="superseded",
                superseded_by=("./docs/domain/models/auth-v2.md",),
            ),
            check_artifact.CrossArtifactDoc(
                path=str(self.root / "docs/domain/models/auth-v2.md"),
                doc_type="domain-model",
                doc_id=None,
                status="accepted",
                supersedes=("docs/domain/models/auth-v1.md",),
            ),
        ]
        self.assertEqual(
            [], check_artifact.check_cross_artifacts(mixed, repo_root=self.root)
        )

        proposed_replacement = [
            check_artifact.CrossArtifactDoc(
                path="docs/adr-003.md",
                doc_type="adr",
                doc_id="ADR-003",
                status="accepted",
            ),
            check_artifact.CrossArtifactDoc(
                path="docs/adr-006.md",
                doc_type="adr",
                doc_id="ADR-006",
                status="proposed",
                supersedes=("ADR-003",),
            ),
        ]
        self.assertEqual([], check_artifact.check_cross_artifacts(proposed_replacement))

        missing_old_side = [
            check_artifact.CrossArtifactDoc(
                path="docs/adr-001.md",
                doc_type="adr",
                doc_id="ADR-001",
                status="accepted",
            ),
            check_artifact.CrossArtifactDoc(
                path="docs/adr-002.md",
                doc_type="adr",
                doc_id="ADR-002",
                status="accepted",
                supersedes=("ADR-001",),
            ),
        ]
        findings_1 = check_artifact.check_cross_artifacts(missing_old_side)
        self.assertEqual(2, len(findings_1))
        msgs_1 = "\n".join(f.message for f in findings_1)
        self.assertIn("instead of 'superseded'", msgs_1)
        self.assertIn("does not list ADR-002 in 'superseded_by'", msgs_1)

        missing_new_side = [
            check_artifact.CrossArtifactDoc(
                path="docs/adr-001.md",
                doc_type="adr",
                doc_id="ADR-001",
                status="superseded",
                superseded_by=("ADR-002",),
            ),
            check_artifact.CrossArtifactDoc(
                path="docs/adr-002.md",
                doc_type="adr",
                doc_id="ADR-002",
                status="accepted",
            ),
        ]
        findings_2 = check_artifact.check_cross_artifacts(missing_new_side)
        self.assertEqual(1, len(findings_2))
        self.assertEqual("docs/adr-002.md", findings_2[0].path)
        self.assertIn("does not list ADR-001 in 'supersedes'", findings_2[0].message)

    def test_supersession_cycles_and_self_supersession(self) -> None:
        two_cycle = [
            check_artifact.CrossArtifactDoc(
                path="a.md",
                doc_type="adr",
                doc_id="ADR-001",
                status="superseded",
                supersedes=("ADR-002",),
                superseded_by=("ADR-002",),
            ),
            check_artifact.CrossArtifactDoc(
                path="b.md",
                doc_type="adr",
                doc_id="ADR-002",
                status="superseded",
                supersedes=("ADR-001",),
                superseded_by=("ADR-001",),
            ),
        ]
        f_two = check_artifact.check_cross_artifacts(two_cycle)
        self.assertTrue(
            any("ADR-001 -> ADR-002 -> ADR-001" in f.message for f in f_two), f_two
        )

        three_cycle = [
            check_artifact.CrossArtifactDoc(
                path="a.md",
                doc_type="adr",
                doc_id="ADR-001",
                status="superseded",
                supersedes=("ADR-002",),
                superseded_by=("ADR-003",),
            ),
            check_artifact.CrossArtifactDoc(
                path="b.md",
                doc_type="adr",
                doc_id="ADR-002",
                status="superseded",
                supersedes=("ADR-003",),
                superseded_by=("ADR-001",),
            ),
            check_artifact.CrossArtifactDoc(
                path="c.md",
                doc_type="adr",
                doc_id="ADR-003",
                status="superseded",
                supersedes=("ADR-001",),
                superseded_by=("ADR-002",),
            ),
        ]
        f_three = check_artifact.check_cross_artifacts(three_cycle)
        cycle_msgs = [f.message for f in f_three if "supersession cycle" in f.message]
        self.assertEqual(1, len(cycle_msgs))
        self.assertIn("ADR-001 -> ADR-002 -> ADR-003 -> ADR-001", cycle_msgs[0])

        self_doc = self.write(
            "self.md",
            self._adr_doc(
                'type: adr\nid: ADR-009\nstatus: superseded\naccepted_on: "2026-12-03"\n'
                "acceptance_ref: PR1\nsupersedes: ADR-009\nsuperseded_by: ADR-009"
            ),
        )
        res = self.run_cli("--cross-check", self_doc)
        self.assertEqual(1, res.returncode)
        self.assertIn("ADR-009 -> ADR-009", res.stdout)

    def test_stale_references_to_superseded_artifacts_and_exclusions(self) -> None:
        self.write(
            "docs/adr-001.md",
            self._adr_doc(
                'type: adr\nid: ADR-001\nstatus: superseded\naccepted_on: "2026-11-01"\n'
                "acceptance_ref: PR1\nsuperseded_by: ADR-002"
            ),
        )
        self.write(
            "docs/design-004.md",
            doc(
                "type: design\nid: DESIGN-004\nstatus: superseded\nrevision: 1\n"
                'accepted_on: "2026-11-01"\nacceptance_ref: PR2\nsuperseded_by: DESIGN-005',
                "\nOld design.\n",
            ),
        )
        self.write(
            "docs/adr-002.md",
            self._adr_doc(
                'type: adr\nid: ADR-002\nstatus: accepted\naccepted_on: "2026-12-03"\n'
                "acceptance_ref: PR3\nsupersedes: ADR-001",
                "\nReplaces ADR-001.\n",
            ),
        )
        self.write(
            "docs/design-005.md",
            doc(
                "type: design\nid: DESIGN-005\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-03"\nacceptance_ref: PR4\nsupersedes: docs/design-004.md',
                "\nReplaces DESIGN-004.\n",
            ),
        )
        bad_design = self.write(
            "docs/design-006.md",
            doc(
                "type: design\nid: DESIGN-006\nstatus: proposed",
                "\nSee ADR-001 for legacy rule.\n"
                "Historical amendment DESIGN-004-AMENDMENT-001 is safe.\n\n"
                "```markdown\n"
                "Do not flag DESIGN-004 or ADR-001 inside fenced blocks.\n"
                "```\n",
            ),
        )
        self.write(
            "docs/adr-000.md",
            self._adr_doc(
                'type: adr\nid: ADR-000\nstatus: superseded\naccepted_on: "2026-10-01"\n'
                "acceptance_ref: PR0\nsupersession_reason: Retired",
                "\nLinked to DESIGN-004.\n",
            ),
        )

        res = self.run_cli(
            "--cross-check", "--json", "--repo-root", self.root, self.root / "docs"
        )
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        self.assertIs(payload["ok"], False)
        self.assertEqual(1, len(payload["cross_findings"]))
        finding = payload["cross_findings"][0]
        self.assertEqual(str(bad_design), finding["path"])
        self.assertEqual(7, finding["line"])
        self.assertIn("ADR-001", finding["message"])

    def test_requirement_to_acceptance_coverage(self) -> None:
        req_uncovered = self.write(
            "uncovered/req-001.md",
            doc(
                "type: requirements\nid: REQUIREMENTS-001\nstatus: proposed",
                "\n## Obligations\n\n"
                "### REQ-001-001: Validate input\n\n"
                "- REQ-001-002: Audit failures\n\n"
                "## Acceptance Criteria\n\n"
                "- AC-1: checks REQ-001-001.\n\n"
                "```markdown\n"
                "REQ-001-002\n"
                "```\n",
            ),
        )
        res_uncovered = self.run_cli("--cross-check", "--json", req_uncovered)
        self.assertEqual(1, res_uncovered.returncode)
        payload = json.loads(res_uncovered.stdout)
        self.assertIs(payload["ok"], False)
        self.assertEqual(1, len(payload["cross_findings"]))
        self.assertEqual(11, payload["cross_findings"][0]["line"])
        self.assertIn("REQ-001-002", payload["cross_findings"][0]["message"])

        self.write(
            "uncovered/design-001.md",
            doc(
                "type: design\nid: DESIGN-001\nstatus: proposed",
                "\nSatisfies REQ-001-002 via structured audit log.\n",
            ),
        )
        res_covered = self.run_cli("--cross-check", self.root / "uncovered")
        self.assertEqual(
            0, res_covered.returncode, res_covered.stdout + res_covered.stderr
        )

        req_plain = self.write(
            "plain/req-002.md",
            doc(
                "type: requirements\nid: REQUIREMENTS-002\nstatus: proposed",
                "\n### REQ-002-001: Verification of token expiry\n\nMust reject expired tokens.\n",
            ),
        )
        res_plain = self.run_cli("--cross-check", req_plain)
        self.assertEqual(0, res_plain.returncode, res_plain.stdout + res_plain.stderr)

        req_inline_ref = self.write(
            "inline/req-003.md",
            doc(
                "type: requirements\nid: REQUIREMENTS-003\nstatus: proposed",
                "\n- REQ-003-001: First rule\n- REQ-003-002: Second rule\n\n"
                "Traceability note covers REQ-003-001.\n",
            ),
        )
        res_inline = self.run_cli("--cross-check", req_inline_ref)
        self.assertEqual(1, res_inline.returncode)
        self.assertIn("REQ-003-002", res_inline.stdout)
        self.assertNotIn("REQ-003-001", res_inline.stdout)

    def test_repo_grounding_git_refs_and_contract_paths(self) -> None:
        repo, commit_sha, tree_sha = self._init_git_repo()

        design_ok = repo / "docs" / "design-ok.md"
        design_ok.write_text(
            doc(
                "type: design\nid: DESIGN-001\nstatus: proposed\n"
                f"based_on_revision: 1\nbased_on_ref: {commit_sha}"
            ),
            encoding="utf-8",
        )
        api_ok = repo / "docs" / "api-ok.md"
        api_ok.write_text(
            doc(
                "type: api-contract\nid: API-001\nstatus: proposed\n"
                "contract_paths:\n  - docs/apis/api-001/openapi.yaml"
            ),
            encoding="utf-8",
        )
        res_ok = self.run_cli("--cross-check", "--repo-root", repo, design_ok, api_ok)
        self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)
        self.assertIn(f"PASS {design_ok}", res_ok.stdout)
        self.assertIn(f"PASS {api_ok}", res_ok.stdout)

        for label, bad_ref in (
            ("branch", "main"),
            ("head", "HEAD"),
            ("missing_sha", "0000000000000000000000000000000000000000"),
            ("tree_sha", tree_sha),
            ("option_injection", "--help"),
        ):
            with self.subTest(based_on_ref=label):
                bad_doc = self.write(
                    f"refs/{label}.md",
                    doc(
                        f"type: design\nid: DESIGN-010\nstatus: proposed\n"
                        f"based_on_revision: 1\nbased_on_ref: {bad_ref}"
                    ),
                )
                res_bad = self.run_cli("--cross-check", "--repo-root", repo, bad_doc)
                self.assertEqual(1, res_bad.returncode, res_bad.stdout + res_bad.stderr)
                self.assertIn("based_on_ref", res_bad.stdout)

        non_git = self.root / "non-git"
        non_git.mkdir()
        res_nongit = self.run_cli(
            "--cross-check", "--json", "--repo-root", non_git, design_ok
        )
        self.assertEqual(1, res_nongit.returncode)
        nongit_payload = json.loads(res_nongit.stdout)
        self.assertIs(nongit_payload["ok"], False)
        self.assertIn(
            "cannot verify 'based_on_ref'",
            nongit_payload["cross_findings"][0]["message"],
        )

        outside_file = self.root / "secret.yaml"
        outside_file.write_text("secret: true\n", encoding="utf-8")
        sym_file = repo / "docs" / "apis" / "api-001" / "sym.yaml"
        sym_file.symlink_to(outside_file)
        sym_dir = repo / "docs" / "apis" / "linked-dir"
        sym_dir.symlink_to(repo / "docs" / "apis" / "api-001")

        bad_contract_cases = [
            ("missing", "docs/apis/api-001/missing.yaml"),
            ("directory", "docs/apis/api-001"),
            ("absolute", str(repo / "docs/apis/api-001/openapi.yaml")),
            ("escape", "../secret.yaml"),
            ("symlink_file", "docs/apis/api-001/sym.yaml"),
            ("symlink_dir", "docs/apis/linked-dir/openapi.yaml"),
        ]
        for label, bad_path in bad_contract_cases:
            with self.subTest(contract_path=label):
                api_bad = self.write(
                    f"contracts/{label}.md",
                    doc(
                        "type: api-contract\nid: API-002\nstatus: proposed\n"
                        f'contract_paths:\n  - "{bad_path}"'
                    ),
                )
                res_bad_api = self.run_cli(
                    "--cross-check", "--json", "--repo-root", repo, api_bad
                )
                self.assertEqual(1, res_bad_api.returncode)
                bad_payload = json.loads(res_bad_api.stdout)
                self.assertIs(bad_payload["ok"], False)
                self.assertEqual(1, len(bad_payload["cross_findings"]))
                self.assertIn(
                    "contract_paths", bad_payload["cross_findings"][0]["message"]
                )

    def test_cli_text_and_json_output_shape(self) -> None:
        a = self.write(
            "cli/adr-001.md",
            self._adr_doc(
                'type: adr\nid: ADR-001\nstatus: superseded\naccepted_on: "2026-11-01"\n'
                "acceptance_ref: PR1\nsuperseded_by: ADR-002"
            ),
        )
        b = self.write(
            "cli/adr-002.md",
            self._adr_doc(
                'type: adr\nid: ADR-002\nstatus: accepted\naccepted_on: "2026-12-03"\n'
                "acceptance_ref: PR2"
            ),
        )
        res_text = self.run_cli("--cross-check", a, b)
        self.assertEqual(1, res_text.returncode)
        lines = res_text.stdout.splitlines()
        self.assertEqual(f"PASS {a}", lines[0])
        self.assertEqual(f"PASS {b}", lines[1])
        self.assertIn(f"{b}:", lines[2])
        self.assertIn("does not list ADR-001 in 'supersedes'", lines[2])

        res_json = self.run_cli("--cross-check", "--json", a, b)
        self.assertEqual(1, res_json.returncode)
        payload = json.loads(res_json.stdout)
        self.assertEqual({"ok", "files", "cross_findings"}, set(payload.keys()))
        self.assertIs(payload["ok"], False)
        self.assertTrue(all(f["findings"] == [] for f in payload["files"]))
        self.assertEqual(1, len(payload["cross_findings"]))
        self.assertEqual(
            {"path", "line", "message"}, set(payload["cross_findings"][0].keys())
        )

    def test_cross_check_from_subdirectory_with_relative_repo_root(self) -> None:
        repo = self.root / "repo"
        subdir = repo / "subdir"
        subdir.mkdir(parents=True)

        self.write(
            "repo/docs/domain/models/auth-v1.md",
            doc(
                'type: domain-model\nstatus: superseded\nrevision: 1\naccepted_on: "2026-11-01"\n'
                "acceptance_ref: PR1\nsuperseded_by: docs/domain/models/auth-v2.md"
            ),
        )
        self.write(
            "repo/docs/domain/models/auth-v2.md",
            doc(
                'type: domain-model\nstatus: accepted\nrevision: 1\naccepted_on: "2026-12-03"\n'
                "acceptance_ref: PR2"
            ),
        )
        res_asymmetric = self.run_cli(
            "--cross-check", "--json", "--repo-root", "..", "../docs", cwd=subdir
        )
        self.assertEqual(1, res_asymmetric.returncode)
        asymmetric_payload = json.loads(res_asymmetric.stdout)
        self.assertIs(asymmetric_payload["ok"], False)
        self.assertIn(
            "does not list ../docs/domain/models/auth-v1.md in 'supersedes'",
            asymmetric_payload["cross_findings"][0]["message"],
        )

        self.write(
            "repo/docs/decisions/adr-001.md",
            self._adr_doc(
                'type: adr\nid: ADR-001\nstatus: superseded\naccepted_on: "2026-11-01"\n'
                "acceptance_ref: PR1\nsuperseded_by: ADR-002"
            ),
        )
        self.write(
            "repo/docs/decisions/adr-002.md",
            self._adr_doc(
                'type: adr\nid: ADR-002\nstatus: accepted\naccepted_on: "2026-12-03"\n'
                "acceptance_ref: PR2\nsupersedes: docs/decisions/adr-001.md",
                extra_body="\nReplaces ADR-001.\n",
            ),
        )
        res_adr = self.run_cli(
            "--cross-check",
            "--json",
            "--repo-root",
            "..",
            "../docs/decisions",
            cwd=subdir,
        )
        self.assertEqual(0, res_adr.returncode, res_adr.stdout + res_adr.stderr)
        adr_payload = json.loads(res_adr.stdout)
        self.assertIs(adr_payload["ok"], True)
        self.assertEqual([], adr_payload["cross_findings"])

    def test_repo_grounding_caches_repeated_refs_and_contract_paths(self) -> None:
        repo, commit_sha, _ = self._init_git_repo()
        docs_dir = repo / "docs"
        design_ok_a = docs_dir / "design-ok-a.md"
        design_ok_b = docs_dir / "design-ok-b.md"
        design_bad_a = docs_dir / "design-bad-a.md"
        design_bad_b = docs_dir / "design-bad-b.md"
        api_a = docs_dir / "api-a.md"
        api_b = docs_dir / "api-b.md"

        design_ok_a.write_text(
            doc(
                f"type: design\nid: DESIGN-001\nstatus: proposed\n"
                f"based_on_revision: 1\nbased_on_ref: {commit_sha}"
            ),
            encoding="utf-8",
        )
        design_ok_b.write_text(
            doc(
                f"type: design\nid: DESIGN-002\nstatus: proposed\n"
                f"based_on_revision: 1\nbased_on_ref: {commit_sha}"
            ),
            encoding="utf-8",
        )
        design_bad_a.write_text(
            doc(
                "type: design\nid: DESIGN-003\nstatus: proposed\n"
                "based_on_revision: 1\nbased_on_ref: main"
            ),
            encoding="utf-8",
        )
        design_bad_b.write_text(
            doc(
                "type: design\nid: DESIGN-004\nstatus: proposed\n"
                "based_on_revision: 1\nbased_on_ref: main"
            ),
            encoding="utf-8",
        )
        api_a.write_text(
            doc(
                "type: api-contract\nid: API-001\nstatus: proposed\n"
                "contract_paths:\n  - docs/apis/api-001/missing.yaml"
            ),
            encoding="utf-8",
        )
        api_b.write_text(
            doc(
                "type: api-contract\nid: API-002\nstatus: proposed\n"
                "contract_paths:\n  - docs/apis/api-001/missing.yaml"
            ),
            encoding="utf-8",
        )

        orig_ref = check_artifact._validate_git_commit_ref
        orig_path = check_artifact._validate_contract_path
        stdout = io.StringIO()
        with (
            patch.object(
                check_artifact, "_validate_git_commit_ref", side_effect=orig_ref
            ) as spy_ref,
            patch.object(
                check_artifact, "_validate_contract_path", side_effect=orig_path
            ) as spy_path,
            contextlib.redirect_stdout(stdout),
        ):
            rc = check_artifact.main(
                [
                    "--cross-check",
                    "--json",
                    "--repo-root",
                    str(repo),
                    str(design_ok_a),
                    str(design_ok_b),
                    str(design_bad_a),
                    str(design_bad_b),
                    str(api_a),
                    str(api_b),
                ]
            )

        self.assertEqual(1, rc)
        findings = json.loads(stdout.getvalue())["cross_findings"]
        self.assertEqual(2, spy_ref.call_count)
        self.assertEqual(1, spy_path.call_count)
        self.assertEqual(4, len(findings))
        self.assertEqual(
            {
                design_bad_a.resolve(),
                design_bad_b.resolve(),
                api_a.resolve(),
                api_b.resolve(),
            },
            {Path(f["path"]).resolve() for f in findings},
        )


class CheckArtifactBodyLintTests(unittest.TestCase):
    def _adr(
        self,
        *,
        status: str = "proposed",
        decision: str = "`ADR-0061-D1` MUST: Publish standalone read-only streams.",
        alternatives: str = (
            "| Option | Summary |\n| --- | --- |\n"
            "| 1. Standalone stream | Selected |\n| 2. Status quo | Do nothing |"
        ),
    ) -> str:
        fm = f"type: adr\nid: ADR-0061\nstatus: {status}\n" + (
            'accepted_on: "2026-12-18"\nacceptance_ref: operator\n'
            if status == "accepted"
            else ""
        )
        body = f"""
# Example ADR

## Context

Context text.

## Requirements

Criteria.

## Alternatives

{alternatives}

## Decision

{decision}

## Justification

Evidence.

## Consequences

Narrows `ADR-0056-D5`.

## Verification

Observed proof.

## References

- [artifacts](artifacts.md)
"""
        return doc(fm, body)

    def test_adr_decision_purity_and_historical_gating(self) -> None:
        clean = self._adr()
        self.assertEqual((), check_artifact.check_text(clean, path="adr.md").findings)

        bad_patch = self._adr(
            decision=(
                "`ADR-0061-D1` MUST: Make service sole owner, amending `ADR-0055-R1`, "
                "`ADR-0055-R2`, `DESIGN-004-AMENDMENT-002`, and refining `REQUIREMENTS-009`."
            )
        )
        rep = check_artifact.check_text(bad_patch, path="adr.md")
        self.assertEqual(3, len(rep.findings), rep.findings)
        msgs = "\n".join(f.message for f in rep.findings)
        self.assertIn("ADR-0055", msgs)
        self.assertIn("DESIGN-004-AMENDMENT-002", msgs)
        self.assertIn("REQUIREMENTS-009", msgs)
        self.assertIn("## Consequences", msgs)

        accepted_legacy = self._adr(
            status="accepted",
            decision=(
                "`ADR-0061-D1` MUST: Own Bronze, amending `ADR-0055-R1`.\n\n"
                "`ADR-0061-D2` MUST: Export net-new captures, amending `ADR-0055-D2`."
            ),
        )
        self.assertEqual(
            (), check_artifact.check_text(accepted_legacy, path="adr.md").findings
        )
        with tempfile.TemporaryDirectory() as tmp:
            legacy_path = Path(tmp) / "adr-legacy.md"
            legacy_path.write_text(accepted_legacy, encoding="utf-8")
            cli_default = subprocess.run(
                [sys.executable, str(SCRIPT), str(legacy_path)],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(0, cli_default.returncode, cli_default.stdout)
            cli_strict = subprocess.run(
                [sys.executable, str(SCRIPT), "--strict-historical", str(legacy_path)],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(1, cli_strict.returncode, cli_strict.stdout)
            self.assertIn("ADR-0055", cli_strict.stdout)
            self.assertIn("2 separate rules", cli_strict.stdout)

    def test_adr_multi_decision_and_alternatives_minimum(self) -> None:
        bundled = self._adr(
            decision=(
                "`ADR-0061-D1` MUST: Allow register signals.\n\n"
                "`ADR-0061-D2` MUST: Gate on session open.\n\n"
                "`ADR-0061-D3` MUST: Publish standalone streams."
            )
        )
        rep = check_artifact.check_text(bundled, path="adr.md")
        self.assertEqual(1, len(rep.findings), rep.findings)
        self.assertIn("3 separate rules", rep.findings[0].message)

        numbered = self._adr(
            decision="1. Allow register signals.\n2. Publish standalone streams."
        )
        rep_num = check_artifact.check_text(numbered, path="adr.md")
        self.assertEqual(1, len(rep_num.findings), rep_num.findings)
        self.assertIn("2 separate rules", rep_num.findings[0].message)

        h3_split = self._adr(
            decision="### Rule A\n\nKeep streams isolated.\n\n### Rule B\n\nGate on open."
        )
        rep_h3 = check_artifact.check_text(h3_split, path="adr.md")
        self.assertEqual(1, len(rep_h3.findings), rep_h3.findings)
        self.assertIn("2 separate rules", rep_h3.findings[0].message)

        indented_subitems = self._adr(
            decision=(
                "`ADR-0061-D1` MUST: Publish standalone streams with two properties:\n"
                "    1. Immutable per release.\n"
                "    2. Read-only for consumers."
            )
        )
        self.assertEqual(
            (), check_artifact.check_text(indented_subitems, path="adr.md").findings
        )

        approved = self._adr(
            decision=(
                "<!-- preflight:coupled-rules approved_by=lead -->\n"
                "`ADR-0061-D1` MUST: Primary rule.\n\n"
                "`ADR-0061-D2` MUST: Inseparable paired rule."
            )
        )
        self.assertEqual(
            (), check_artifact.check_text(approved, path="adr.md").findings
        )

        one_alt_bullets = self._adr(
            alternatives="### Option A\n\n- Pro: fast.\n- Con: complex."
        )
        rep_alt = check_artifact.check_text(one_alt_bullets, path="adr.md")
        self.assertEqual(1, len(rep_alt.findings), rep_alt.findings)
        self.assertIn("at least 2", rep_alt.findings[0].message)

        historical = self._adr(
            alternatives="Historical recovery: alternatives were unknown at adoption."
        )
        self.assertEqual(
            (), check_artifact.check_text(historical, path="adr.md").findings
        )

    def test_typed_decision_table_contract_and_untyped_markdown(self) -> None:
        valid_table = """# Model

### Eligibility decision table

<!-- decision-table:
  hit_policy=unique;
  inputs=held:enum(YES,NO), valid:enum(YES,NO);
  outputs=action:enum(HOLD,INVALIDATE,BUY,STAY_FLAT)
-->
| held | valid | action |
| --- | --- | --- |
| YES | YES | HOLD |
| YES | NO | INVALIDATE |
| NO | YES | BUY |
| NO | NO | STAY_FLAT |
"""
        with tempfile.TemporaryDirectory() as tmp:
            model_path = Path(tmp) / "model.md"
            model_path.write_text(valid_table, encoding="utf-8")
            cli_ok = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--allow-untyped-markdown",
                    str(model_path),
                ],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(0, cli_ok.returncode, cli_ok.stdout + cli_ok.stderr)

        trivial_table = """# Model

### Small decision table

<!-- decision-table: hit_policy=unique; inputs=held:enum(YES,NO), valid:enum(YES,NO); outputs=action -->
| held | valid | action |
| --- | --- | --- |
| YES | * | HOLD |
| NO | * | STAY_FLAT |
"""
        rep_triv = check_artifact.check_text(
            trivial_table, path="model.md", allow_untyped_markdown=True
        )
        self.assertEqual(1, len(rep_triv.findings), rep_triv.findings)
        self.assertIn("minimum 2 inputs and 4 rows", rep_triv.findings[0].message)

        bool_overlap = """# Model

### Boolean overlap decision table

<!-- decision-table: hit_policy=unique; inputs=a:bool, b:bool; outputs=action -->
| a | b | action |
| --- | --- | --- |
| TRUE | YES | HOLD |
| YES | TRUE | BUY |
| FALSE | YES | SKIP |
| FALSE | NO | FLAT |
"""
        rep_ov = check_artifact.check_text(
            bool_overlap, path="model.md", allow_untyped_markdown=True
        )
        self.assertEqual(1, len(rep_ov.findings), rep_ov.findings)
        self.assertIn("overlapping rows", rep_ov.findings[0].message)

        bad_output_wildcard = valid_table.replace(
            "| YES | YES | HOLD |", "| YES | YES | * |"
        )
        rep_out = check_artifact.check_text(
            bad_output_wildcard, path="model.md", allow_untyped_markdown=True
        )
        self.assertEqual(1, len(rep_out.findings), rep_out.findings)
        self.assertIn("output cell", rep_out.findings[0].message)

        bad_cell = valid_table.replace("| YES | YES | HOLD |", "| MAYBE | YES | HOLD |")
        rep_cell = check_artifact.check_text(
            bad_cell, path="model.md", allow_untyped_markdown=True
        )
        self.assertEqual(1, len(rep_cell.findings), rep_cell.findings)
        self.assertIn("not in declared domain", rep_cell.findings[0].message)

        missing_hdr = """# Model

### Missing header decision table

| a | b | out |
| --- | --- | --- |
| 1 | 2 | 3 |
"""
        rep_miss = check_artifact.check_text(
            missing_hdr, path="model.md", allow_untyped_markdown=True
        )
        self.assertEqual(1, len(rep_miss.findings), rep_miss.findings)
        self.assertIn("requires a typed", rep_miss.findings[0].message)

        malformed_hdr = """# Model

<!-- decision-table: hit_policy=bogus; inputs=a:bool -->
| a | out |
| --- | --- |
| TRUE | X |
"""
        rep_mal = check_artifact.check_text(
            malformed_hdr, path="model.md", allow_untyped_markdown=True
        )
        self.assertEqual(1, len(rep_mal.findings), rep_mal.findings)
        self.assertIn("malformed", rep_mal.findings[0].message)

    def test_prose_shorthand_governance_id_check(self) -> None:
        bad_req = doc(
            "type: requirements\nid: REQUIREMENTS-009\nstatus: proposed",
            "\n## Requirements\n\n- REQ-009-001: Always enforce `ADR-0056`.\n",
        )
        rep = check_artifact.check_text(bad_req, path="req.md")
        self.assertEqual(1, len(rep.findings), rep.findings)
        self.assertIn("enforce `ADR-0056`", rep.findings[0].message)

        bad_design = doc(
            "type: design\nid: DESIGN-025\nstatus: proposed",
            (
                "\n## Design\n\nFollow DESIGN-019.\n\n"
                "```text\nEnforce ADR-0056 inside fenced example.\n```\n\n"
                "## References\n\n- Enforce ADR-0056 in references section.\n"
            ),
        )
        rep_des = check_artifact.check_text(bad_design, path="design.md")
        self.assertEqual(1, len(rep_des.findings), rep_des.findings)
        self.assertIn("Follow DESIGN-019", rep_des.findings[0].message)

        good_req = doc(
            "type: requirements\nid: REQUIREMENTS-009\nstatus: proposed",
            (
                "\n## Requirements\n\n"
                "- REQ-009-001: Keep register outputs research-only per [ADR-0056](adr/0056.md).\n"
                "- REQ-009-002: Apply [the custom check](foo.md) ADR-0056 details below.\n"
                "- REQ-009-003: To satisfy `ADR-0059` and `REQ-008-001`:\n"
            ),
        )
        self.assertEqual(
            (), check_artifact.check_text(good_req, path="req.md").findings
        )


if __name__ == "__main__":
    unittest.main()
