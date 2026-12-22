import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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


class CheckArtifactBodyLintTests(unittest.TestCase):
    def _adr(
        self,
        *,
        status: str = "proposed",
        decision: str = "`ADR-005-D1` MUST: Publish standalone read-only feeds.",
        alternatives: str = (
            "| Option | Summary |\n| --- | --- |\n"
            "| 1. Standalone feed | Selected |\n| 2. Status quo | Do nothing |"
        ),
    ) -> str:
        fm = f"type: adr\nid: ADR-005\nstatus: {status}\n" + (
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

Narrows `ADR-003-D1`.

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
                "`ADR-005-D1` MUST: Make service sole owner, amending `ADR-002-R1`, "
                "`ADR-002-R2`, `DESIGN-004-AMENDMENT-002`, and refining `REQUIREMENTS-004`."
            )
        )
        rep = check_artifact.check_text(bad_patch, path="adr.md")
        self.assertEqual(3, len(rep.findings), rep.findings)
        msgs = "\n".join(f.message for f in rep.findings)
        self.assertIn("ADR-002", msgs)
        self.assertIn("DESIGN-004-AMENDMENT-002", msgs)
        self.assertIn("REQUIREMENTS-004", msgs)
        self.assertIn("## Consequences", msgs)

        accepted_legacy = self._adr(
            status="accepted",
            decision=(
                "`ADR-005-D1` MUST: Own raw archive, amending `ADR-002-R1`.\n\n"
                "`ADR-005-D2` MUST: Export net-new receipts, amending `ADR-002-D2`."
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
            self.assertIn("ADR-002", cli_strict.stdout)
            self.assertIn("2 separate rules", cli_strict.stdout)

    def test_adr_multi_decision_and_alternatives_minimum(self) -> None:
        bundled = self._adr(
            decision=(
                "`ADR-005-D1` MUST: Enable webhook retries.\n\n"
                "`ADR-005-D2` MUST: Gate on session open.\n\n"
                "`ADR-005-D3` MUST: Publish standalone feeds."
            )
        )
        rep = check_artifact.check_text(bundled, path="adr.md")
        self.assertEqual(1, len(rep.findings), rep.findings)
        self.assertIn("3 separate rules", rep.findings[0].message)

        numbered = self._adr(
            decision="1. Enable webhook retries.\n2. Publish standalone feeds."
        )
        rep_num = check_artifact.check_text(numbered, path="adr.md")
        self.assertEqual(1, len(rep_num.findings), rep_num.findings)
        self.assertIn("2 separate rules", rep_num.findings[0].message)

        h3_split = self._adr(
            decision="### Rule A\n\nKeep feeds isolated.\n\n### Rule B\n\nGate on open."
        )
        rep_h3 = check_artifact.check_text(h3_split, path="adr.md")
        self.assertEqual(1, len(rep_h3.findings), rep_h3.findings)
        self.assertIn("2 separate rules", rep_h3.findings[0].message)

        indented_subitems = self._adr(
            decision=(
                "`ADR-005-D1` MUST: Publish standalone feeds with two properties:\n"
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
                "`ADR-005-D1` MUST: Primary rule.\n\n"
                "`ADR-005-D2` MUST: Inseparable paired rule."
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
        self.assertIn("minimum 2 inputs and 3 rows", rep_triv.findings[0].message)

        short_circuit_three_rows = """# Model

<!-- decision-table: hit_policy=unique; inputs=paid:bool, shipped:bool; outputs=action:enum(CANCEL,REFUND,RETURN) -->
| paid | shipped | action |
| --- | --- | --- |
| FALSE | * | CANCEL |
| TRUE | FALSE | REFUND |
| TRUE | TRUE | RETURN |
"""
        self.assertEqual(
            (),
            check_artifact.check_text(
                short_circuit_three_rows, path="model.md", allow_untyped_markdown=True
            ).findings,
        )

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

        # Ordinary Markdown tables without opt-in declaration pass (even under 'decision table' heading).
        opt_out_table = """# Model

### Eligibility decision table

| a | b | out |
| --- | --- | --- |
| 1 | 2 | 3 |
"""
        self.assertEqual(
            (),
            check_artifact.check_text(
                opt_out_table, path="model.md", allow_untyped_markdown=True
            ).findings,
        )

        # Orphaned explicit decision-table declaration must fail instead of being silently dropped.
        orphaned_prose = """# Model

<!-- decision-table: hit_policy=unique; inputs=a:bool, b:bool; outputs=out -->
Lead-in prose breaks the adjacency.

| a | b | out |
| --- | --- | --- |
| TRUE | TRUE | X |
| TRUE | FALSE | Y |
| FALSE | * | Z |
"""
        rep_orph = check_artifact.check_text(
            orphaned_prose, path="model.md", allow_untyped_markdown=True
        )
        self.assertEqual(1, len(rep_orph.findings), rep_orph.findings)
        self.assertIn("orphaned", rep_orph.findings[0].message)

        orphaned_eof = "# Model\n\n<!-- decision-table: hit_policy=unique; inputs=a:bool, b:bool; outputs=out -->\n"
        rep_eof = check_artifact.check_text(
            orphaned_eof, path="model.md", allow_untyped_markdown=True
        )
        self.assertEqual(1, len(rep_eof.findings), rep_eof.findings)
        self.assertIn("orphaned", rep_eof.findings[0].message)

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

    def test_design_amendment_cross_check_targets(self) -> None:
        sha = "a" * 40

        def _cross(files: dict[str, str]) -> list[check_artifact.Finding]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                paths: list[Path] = []
                for name, content in files.items():
                    p = root / name
                    p.write_text(content, encoding="utf-8")
                    paths.append(p)
                _, cross_docs = check_artifact._collect_cross_check_inputs(
                    paths, opts=check_artifact._AnalyzeOpts(include_cross_doc=True)
                )
                return check_artifact.check_cross_artifacts(cross_docs)

        # Partial bundle (proposed amendment without unchanged parent DESIGN-004) passes.
        prop_amend = doc(
            f"type: design-amendment\nid: DESIGN-004-AMENDMENT-001\n"
            f"design_id: DESIGN-004\nstatus: proposed\nbased_on_revision: 2\n"
            f"based_on_ref: {sha}\naffected_scopes: [Storage]"
        )
        self.assertEqual([], _cross({"amend.md": prop_amend}))

        # Matching accepted design at revision 2 passes.
        accepted_rev2 = doc(
            "type: design\nid: DESIGN-004\nstatus: accepted\nrevision: 2\n"
            'accepted_on: "2026-12-10"\nacceptance_ref: "PR #10"'
        )
        self.assertEqual([], _cross({"d4.md": accepted_rev2, "a1.md": prop_amend}))

        # Stale based_on_revision fails when target design is at revision 3.
        accepted_rev3 = doc(
            "type: design\nid: DESIGN-004\nstatus: accepted\nrevision: 3\n"
            'accepted_on: "2026-12-12"\nacceptance_ref: "PR #12"'
        )
        stale = _cross({"d4.md": accepted_rev3, "a1.md": prop_amend})
        self.assertEqual(1, len(stale), stale)
        self.assertIn("based_on_revision (2)", stale[0].message)

        # Proposed amendment targeting superseded design fails, while historical incorporated passes.
        superseded_d4 = doc(
            "type: design\nid: DESIGN-004\nstatus: superseded\nrevision: 2\n"
            'accepted_on: "2026-12-10"\nacceptance_ref: "PR #10"\n'
            "superseded_by: DESIGN-005"
        )
        sup_prop = _cross({"d4.md": superseded_d4, "a1.md": prop_amend})
        self.assertEqual(1, len(sup_prop), sup_prop)
        self.assertIn("superseded design", sup_prop[0].message)

        hist_inc = doc(
            f"type: design-amendment\nid: DESIGN-004-AMENDMENT-001\n"
            f"design_id: DESIGN-004\nstatus: incorporated\nbased_on_revision: 1\n"
            f"based_on_ref: {sha}\nincorporated_revision: 2\n"
            'accepted_on: "2026-12-10"\nacceptance_ref: "PR #10"\n'
            "affected_scopes: [Storage]"
        )
        self.assertEqual([], _cross({"d4.md": superseded_d4, "a1.md": hist_inc}))

        # Incorporated amendment claiming revision > target revision fails.
        bad_inc = doc(
            f"type: design-amendment\nid: DESIGN-004-AMENDMENT-002\n"
            f"design_id: DESIGN-004\nstatus: incorporated\nbased_on_revision: 2\n"
            f"based_on_ref: {sha}\nincorporated_revision: 3\n"
            'accepted_on: "2026-12-11"\nacceptance_ref: "PR #11"\n'
            "affected_scopes: [Storage]"
        )
        inc_err = _cross({"d4.md": accepted_rev2, "a2.md": bad_inc})
        self.assertEqual(1, len(inc_err), inc_err)
        self.assertIn("incorporated_revision (3)", inc_err[0].message)

        # Proposed and incorporated amendments targeting an unaccepted initial design fail.
        unaccepted_d4 = doc("type: design\nid: DESIGN-004\nstatus: proposed")
        init_err = _cross({"d4.md": unaccepted_d4, "a1.md": prop_amend})
        self.assertEqual(1, len(init_err), init_err)
        self.assertIn("unaccepted initial design", init_err[0].message)

        init_inc_err = _cross({"d4.md": unaccepted_d4, "a1.md": hist_inc})
        self.assertEqual(1, len(init_inc_err), init_inc_err)
        self.assertIn("unaccepted initial design", init_inc_err[0].message)

        # In-branch proposed revision draft of DESIGN-004:
        # - historical incorporated_revision <= target.based_on_revision passes
        # - half-applied incorporated_revision > target.based_on_revision fails
        # - stale proposed amendment based_on_revision != target.based_on_revision fails
        proposed_rev2_draft = doc(
            "type: design\nid: DESIGN-004\nstatus: proposed\nbased_on_revision: 2"
        )
        self.assertEqual([], _cross({"d4.md": proposed_rev2_draft, "a1.md": hist_inc}))
        half_inc = _cross({"d4.md": proposed_rev2_draft, "a2.md": bad_inc})
        self.assertEqual(1, len(half_inc), half_inc)
        self.assertIn("incorporated_revision (3)", half_inc[0].message)

        stale_proposed_amend = doc(
            f"type: design-amendment\nid: DESIGN-004-AMENDMENT-003\n"
            f"design_id: DESIGN-004\nstatus: proposed\nbased_on_revision: 1\n"
            f"based_on_ref: {sha}\naffected_scopes: [Storage]"
        )
        stale_draft = _cross(
            {"d4.md": proposed_rev2_draft, "a3.md": stale_proposed_amend}
        )
        self.assertEqual(1, len(stale_draft), stale_draft)
        self.assertIn("based_on_revision (1)", stale_draft[0].message)

        # Non-design target resolved by design_id fails.
        wrong_type_target = doc(
            "type: architecture\nid: DESIGN-004\nstatus: accepted\nrevision: 2\n"
            'accepted_on: "2026-12-10"\nacceptance_ref: "PR #10"'
        )
        wrong_type = _cross({"arch.md": wrong_type_target, "a1.md": prop_amend})
        self.assertEqual(1, len(wrong_type), wrong_type)
        self.assertIn(
            "with type 'architecture' instead of 'design'", wrong_type[0].message
        )

    def test_cli_stdin_single_doc_and_error_guards(self) -> None:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        valid_design = doc("type: design\nid: DESIGN-010\nstatus: proposed")
        ok = subprocess.run(
            [sys.executable, str(SCRIPT), "--json", "-"],
            input=valid_design,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(0, ok.returncode, ok.stdout + ok.stderr)
        payload = json.loads(ok.stdout)
        self.assertIs(payload["ok"], True)
        self.assertEqual("<stdin>", payload["files"][0]["path"])

        untyped_dt = (
            "# As-built rules\n\n"
            "<!-- decision-table: hit_policy=unique; inputs=paid:bool, active:bool; outputs=action -->\n"
            "| paid | active | action |\n"
            "| --- | --- | --- |\n"
            "| true | true | ship |\n"
            "| true | false | refund |\n"
            "| false | * | hold |\n"
        )
        dt_ok = subprocess.run(
            [sys.executable, str(SCRIPT), "--allow-untyped-markdown", "-"],
            input=untyped_dt,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(0, dt_ok.returncode, dt_ok.stdout + dt_ok.stderr)

        cross_err = subprocess.run(
            [sys.executable, str(SCRIPT), "--cross-check", "-"],
            input=valid_design,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(2, cross_err.returncode, cross_err.stdout + cross_err.stderr)
        self.assertIn("not supported with --cross-check", cross_err.stderr)

        dup_err = subprocess.run(
            [sys.executable, str(SCRIPT), "-", "-"],
            input=valid_design,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(2, dup_err.returncode, dup_err.stdout + dup_err.stderr)
        self.assertIn("may only be passed once", dup_err.stderr)


if __name__ == "__main__":
    unittest.main()
