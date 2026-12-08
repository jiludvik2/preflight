import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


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
    def assert_ok(self, text: str, *, allow_extra_keys: bool = False):
        report = check_artifact.check_text(
            text, path="doc.md", allow_extra_keys=allow_extra_keys
        )
        self.assertEqual((), report.findings, report.findings)
        return report

    def assert_fails(
        self, text: str, expected_fragment: str, *, allow_extra_keys: bool = False
    ):
        report = check_artifact.check_text(
            text, path="doc.md", allow_extra_keys=allow_extra_keys
        )
        self.assertTrue(report.findings, "expected findings but passed")
        joined = "\n".join(f.message for f in report.findings)
        self.assertIn(expected_fragment, joined)
        return report

    def test_all_nine_types_and_seven_lifecycle_situations_pass(self):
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

    def test_identity_and_type_specific_field_validation(self):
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

    def test_lifecycle_violations_and_type_specific_exceptions(self):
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

    def test_dates_integers_placeholders_and_frontmatter_syntax(self):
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
            "unparseable frontmatter line",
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

    def test_adr_headings_exact_order_subsections_and_fences(self):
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

    def test_adr_headings_missing_extra_duplicate_and_out_of_order(self):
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

    def test_requirements_duplicate_definitions_vs_cross_references_and_fences(self):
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
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_cli(self, *args, script=SCRIPT, cwd=None):
        return subprocess.run(
            [sys.executable, str(script), *map(str, args)],
            capture_output=True,
            text=True,
            cwd=cwd,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_allow_extra_keys_and_json_and_exit_codes(self):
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

    def test_exit_code_2_on_io_and_encoding_errors(self):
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

    def test_sanitized_accepted_adr_passes(self):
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

    def test_isolated_package_install_embeds_and_runs_standalone(self):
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


if __name__ == "__main__":
    unittest.main()
