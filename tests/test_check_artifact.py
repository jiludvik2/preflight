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

    def test_extra_key_allowlist_preserves_typo_and_forbidden_checks(self) -> None:
        scoped_doc = self.root / "scoped.md"
        scoped_doc.write_text(
            doc(
                "type: design\nid: DESIGN-001\nstatus: proposed\n"
                "owner: billing\narchetype: capability"
            ),
            encoding="utf-8",
        )
        res_ok = self.run_cli(
            "--extra-key", "owner", "--extra-key", "archetype", scoped_doc
        )
        self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)

        # Cross-check also honours --extra-key while rejecting typos in other keys
        typo_doc = self.root / "typo.md"
        typo_doc.write_text(
            doc(
                "type: design\nid: DESIGN-002\nstatus: proposed\n"
                "owner: billing\npremisis:\n  - ADR-001"
            ),
            encoding="utf-8",
        )
        res_typo = self.run_cli(
            "--cross-check",
            "--extra-key",
            "owner",
            "--extra-key",
            "archetype",
            scoped_doc,
            typo_doc,
        )
        self.assertEqual(1, res_typo.returncode)
        self.assertIn("unknown frontmatter key 'premisis'", res_typo.stdout)
        self.assertNotIn("unknown frontmatter key 'owner'", res_typo.stdout)

        # Passing a known lifecycle key to --extra-key never bypasses forbidden checks
        bad_adr = self.root / "adr.md"
        bad_adr.write_text(
            doc("type: adr\nid: ADR-001\nstatus: proposed\nrevision: 1", ADR_BODY),
            encoding="utf-8",
        )
        res_known = self.run_cli("--extra-key", "revision", bad_adr)
        self.assertEqual(1, res_known.returncode)
        self.assertIn("field 'revision' is forbidden", res_known.stdout)

        # Invalid --extra-key values fail with InputError (exit code 2)
        res_bad_flag = self.run_cli("--extra-key", "bad key!", scoped_doc)
        self.assertEqual(2, res_bad_flag.returncode)
        self.assertIn("invalid --extra-key", res_bad_flag.stderr)

        res_dash_flag = self.run_cli("--extra-key=-leading", scoped_doc)
        self.assertEqual(2, res_dash_flag.returncode)
        self.assertIn("invalid --extra-key", res_dash_flag.stderr)

        # Direct Python API honors set[str] extra_keys and validates invalid keys
        rep_api_ok = check_artifact.check_file(
            scoped_doc, extra_keys={"owner", "archetype"}
        )
        self.assertEqual((), rep_api_ok.findings)
        rep_api_typo = check_artifact.check_text(
            typo_doc.read_text(encoding="utf-8"),
            path="typo.md",
            extra_keys={"owner"},
        )
        self.assertTrue(
            any(
                "unknown frontmatter key 'premisis'" in f.message
                for f in rep_api_typo.findings
            )
        )
        with self.assertRaises(check_artifact.InputError):
            check_artifact.check_text(
                scoped_doc.read_text(encoding="utf-8"), extra_keys={"bad key!"}
            )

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

        small_table = """# Model

### Small decision table

<!-- decision-table: hit_policy=unique; inputs=held:enum(YES,NO), valid:enum(YES,NO); outputs=action -->
| held | valid | action |
| --- | --- | --- |
| YES | * | HOLD |
| NO | * | STAY_FLAT |
"""
        self.assertEqual(
            (),
            check_artifact.check_text(
                small_table, path="model.md", allow_untyped_markdown=True
            ).findings,
        )

        single_input_table = """# Model

<!-- decision-table: hit_policy=unique; inputs=active:bool; outputs=action:enum(ALLOW,DENY) -->
| active | action |
| --- | --- |
| TRUE | ALLOW |
| FALSE | DENY |
"""
        self.assertEqual(
            (),
            check_artifact.check_text(
                single_input_table, path="model.md", allow_untyped_markdown=True
            ).findings,
        )

        empty_table = """# Model

<!-- decision-table: hit_policy=unique; inputs=active:bool; outputs=action:enum(ALLOW,DENY) -->
| active | action |
| --- | --- |

| BOGUS | INVALID |
"""
        rep_empty = check_artifact.check_text(
            empty_table, path="model.md", allow_untyped_markdown=True
        )
        self.assertEqual(1, len(rep_empty.findings), rep_empty.findings)
        self.assertIn("at least one data row", rep_empty.findings[0].message)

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

    def test_first_hit_policy_shadowing_and_literal_any_enum(self) -> None:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}

        def check_ok(text: str) -> None:
            rep = check_artifact.check_text(
                text, path="model.md", allow_untyped_markdown=True
            )
            self.assertEqual((), rep.findings, rep.findings)

        def check_one_finding(text: str, needle: str) -> None:
            rep = check_artifact.check_text(
                text, path="model.md", allow_untyped_markdown=True
            )
            self.assertEqual(1, len(rep.findings), rep.findings)
            self.assertIn(needle, rep.findings[0].message)

        # 1. Healthcare ED triage (first-match near-miss pass + reversed shadow fail via CLI).
        triage_ok = """# Triage

<!-- decision-table: hit_policy=first; inputs=airway_compromised:bool, chest_pain:bool, fever:bool; outputs=triage:enum(IMMEDIATE,URGENT,STANDARD) -->
| airway_compromised | chest_pain | fever | triage |
| --- | --- | --- | --- |
| TRUE | * | * | IMMEDIATE |
| * | TRUE | * | URGENT |
| FALSE | FALSE | * | STANDARD |
"""
        triage_shadowed = """# Triage

<!-- decision-table: hit_policy=first; inputs=airway_compromised:bool, chest_pain:bool, fever:bool; outputs=triage:enum(IMMEDIATE,URGENT,STANDARD) -->
| airway_compromised | chest_pain | fever | triage |
| --- | --- | --- | --- |
| * | * | * | STANDARD |
| TRUE | * | * | IMMEDIATE |
"""
        with tempfile.TemporaryDirectory() as tmp:
            ok_path = Path(tmp) / "triage-ok.md"
            ok_path.write_text(triage_ok, encoding="utf-8")
            res_ok = subprocess.run(
                [sys.executable, str(SCRIPT), "--allow-untyped-markdown", str(ok_path)],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)

            bad_path = Path(tmp) / "triage-bad.md"
            bad_path.write_text(triage_shadowed, encoding="utf-8")
            res_bad = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--allow-untyped-markdown",
                    str(bad_path),
                ],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(1, res_bad.returncode, res_bad.stdout + res_bad.stderr)
            self.assertIn("shadowed by earlier row", res_bad.stdout)

        # 2. Cloud IAM RBAC with literal ANY enum member vs wildcard ANY.
        iam_first = """# IAM

<!-- decision-table: hit_policy=first; inputs=suspended:bool, role:enum(AUDITOR,ADMIN,MEMBER), scope:enum(NONE,OWN,ANY); outputs=effect:enum(DENY,ALLOW) -->
| suspended | role | scope | effect |
| --- | --- | --- | --- |
| TRUE | * | * | DENY |
| FALSE | ADMIN | ANY | ALLOW |
| FALSE | ADMIN | OWN | ALLOW |
| * | * | * | DENY |
"""
        check_ok(iam_first)

        iam_unique_literal_any = """# IAM

<!-- decision-table: hit_policy=unique; inputs=scope:enum(NONE,OWN,ANY); outputs=effect:enum(DENY,ALLOW) -->
| scope | effect |
| --- | --- |
| ANY | ALLOW |
| NONE | DENY |
"""
        check_ok(iam_unique_literal_any)

        iam_output_literal_any = """# IAM

<!-- decision-table: hit_policy=unique; inputs=admin:bool; outputs=scope:enum(NONE,OWN,ANY) -->
| admin | scope |
| --- | --- |
| TRUE | ANY |
| FALSE | OWN |
"""
        check_ok(iam_output_literal_any)
        check_one_finding(
            iam_output_literal_any.replace("| TRUE | ANY |", "| TRUE | * |"),
            "output cell",
        )

        iam_unique_wildcard_any = """# IAM

<!-- decision-table: hit_policy=unique; inputs=scope:enum(NONE,OWN); outputs=effect:enum(DENY,ALLOW) -->
| scope | effect |
| --- | --- |
| ANY | ALLOW |
| NONE | DENY |
"""
        check_one_finding(iam_unique_wildcard_any, "overlapping rows")

        # Literal ANY/any enum reserves case-insensitive ANY for exact domain matching.
        for bad_cell in ("any", "Any"):
            trailing_bad_any = f"""# IAM

<!-- decision-table: hit_policy=first; inputs=scope:enum(NONE,OWN,ANY); outputs=effect:enum(DENY,ALLOW) -->
| scope | effect |
| --- | --- |
| OWN | ALLOW |
| {bad_cell} | DENY |
"""
            leading_bad_any = f"""# IAM

<!-- decision-table: hit_policy=first; inputs=scope:enum(NONE,OWN,ANY); outputs=effect:enum(DENY,ALLOW) -->
| scope | effect |
| --- | --- |
| {bad_cell} | ALLOW |
| OWN | DENY |
| NONE | DENY |
"""
            for label, table in (
                (f"trailing_{bad_cell}", trailing_bad_any),
                (f"leading_{bad_cell}", leading_bad_any),
            ):
                with self.subTest(label=label):
                    rep = check_artifact.check_text(
                        table, path="model.md", allow_untyped_markdown=True
                    )
                    self.assertEqual(1, len(rep.findings), rep.findings)
                    self.assertIn("not in declared domain", rep.findings[0].message)
                    self.assertIn("wildcard '*'", rep.findings[0].message)

        lower_any_ok = """# IAM

<!-- decision-table: hit_policy=first; inputs=scope:enum(none,own,any); outputs=effect:enum(DENY,ALLOW) -->
| scope | effect |
| --- | --- |
| any | ALLOW |
| own | ALLOW |
| none | DENY |
"""
        check_ok(lower_any_ok)

        lower_any_upper_cell = lower_any_ok.replace(
            "| any | ALLOW |", "| ANY | ALLOW |"
        )
        with self.subTest(label="lowercase_enum_rejects_uppercase_ANY"):
            rep = check_artifact.check_text(
                lower_any_upper_cell, path="model.md", allow_untyped_markdown=True
            )
            self.assertEqual(1, len(rep.findings), rep.findings)
            self.assertIn("not in declared domain", rep.findings[0].message)
            self.assertIn("wildcard '*'", rep.findings[0].message)

        # 3. Exact union cover and exhausted trailing catch-all.
        union_cover = """# Cover

<!-- decision-table: hit_policy=first; inputs=a:bool, b:bool; outputs=out:enum(X,Y,Z) -->
| a | b | out |
| --- | --- | --- |
| TRUE | * | X |
| FALSE | * | Y |
| * | TRUE | Z |
"""
        check_one_finding(union_cover, "covered by earlier rows")

        exhausted_catch_all = """# Cover

<!-- decision-table: hit_policy=first; inputs=a:bool, b:bool; outputs=out:enum(X,Y,Z) -->
| a | b | out |
| --- | --- | --- |
| TRUE | * | X |
| FALSE | * | Y |
| * | * | Z |
"""
        check_one_finding(exhausted_catch_all, "covered by earlier rows")

        # 4. Duplicate rows under bool canonicalization (YES vs TRUE).
        bool_dup = """# Bool

<!-- decision-table: hit_policy=first; inputs=a:bool, b:bool; outputs=out:enum(X,Y) -->
| a | b | out |
| --- | --- | --- |
| TRUE | FALSE | X |
| YES | NO | Y |
"""
        check_one_finding(bool_dup, "shadowed by earlier row")

        # 5. Valid partial-coverage hit_policy=first (impossible combinations omitted).
        partial_first = """# Partial

<!-- decision-table: hit_policy=first; inputs=paid:bool, shipped:bool; outputs=action:enum(CANCEL,SHIP) -->
| paid | shipped | action |
| --- | --- | --- |
| TRUE | FALSE | SHIP |
| FALSE | FALSE | CANCEL |
"""
        check_ok(partial_first)

        # 6. Valid hit_policy=collect with overlapping and identical input rows.
        collect_overlap = """# Collect

<!-- decision-table: hit_policy=collect; inputs=a:bool, b:bool; outputs=tag:enum(R1,R2,R3) -->
| a | b | tag |
| --- | --- | --- |
| * | * | R1 |
| TRUE | * | R2 |
| TRUE | * | R3 |
"""
        check_ok(collect_overlap)

        # 7. Mixed finite + expr/any inputs skip shadowing checks.
        mixed_inputs = """# Mixed

<!-- decision-table: hit_policy=first; inputs=flag:bool, amount:expr, note:any; outputs=out:enum(A,B) -->
| flag | amount | note | out |
| --- | --- | --- | --- |
| * | * | * | A |
| TRUE | > 100 | urgent | B |
"""
        check_ok(mixed_inputs)

        # 8. Large Cartesian product (6**5 = 7776 > 4096) keeps pairwise shadowing check.
        large_ok = """# Large

<!-- decision-table: hit_policy=first; inputs=c1:enum(A,B,C,D,E,F), c2:enum(A,B,C,D,E,F), c3:enum(A,B,C,D,E,F), c4:enum(A,B,C,D,E,F), c5:enum(A,B,C,D,E,F); outputs=out:enum(X,Y,Z) -->
| c1 | c2 | c3 | c4 | c5 | out |
| --- | --- | --- | --- | --- | --- |
| A | * | * | * | * | X |
| * | B | * | * | * | Y |
| * | * | * | * | * | Z |
"""
        check_ok(large_ok)

        large_shadowed = """# Large

<!-- decision-table: hit_policy=first; inputs=c1:enum(A,B,C,D,E,F), c2:enum(A,B,C,D,E,F), c3:enum(A,B,C,D,E,F), c4:enum(A,B,C,D,E,F), c5:enum(A,B,C,D,E,F); outputs=out:enum(X,Y) -->
| c1 | c2 | c3 | c4 | c5 | out |
| --- | --- | --- | --- | --- | --- |
| A | * | * | * | * | X |
| A | B | C | D | E | Y |
"""
        check_one_finding(large_shadowed, "shadowed by earlier row")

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

    def test_open_questions_frontmatter_lifecycle_and_coverage_isolation(
        self,
    ) -> None:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}

        def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, str(SCRIPT), *args],
                capture_output=True,
                text=True,
                env=env,
            )

        sha = "a" * 40
        proposed_headers = (
            "type: requirements\nid: REQUIREMENTS-001\nstatus: proposed",
            "type: domain-model\nstatus: proposed",
            "type: domain-workflow\nstatus: proposed",
            "type: architecture\nid: ARCH-001\nstatus: proposed",
            "type: adr\nid: ADR-001\nstatus: proposed",
            "type: design\nid: DESIGN-001\nstatus: proposed",
            "type: api-contract\nid: API-001\nstatus: proposed\ncontract_paths:\n  - api.yaml",
            "type: roadmap\nid: ROADMAP-001\nstatus: proposed",
            (
                "type: design-amendment\nid: DESIGN-001-AMENDMENT-001\n"
                f"design_id: DESIGN-001\nstatus: proposed\nbased_on_revision: 1\n"
                f'based_on_ref: "{sha}"\naffected_scopes:\n  - Retry'
            ),
            (
                "type: design-amendment\nid: DESIGN-001-AMENDMENT-002\n"
                f"design_id: DESIGN-001\nstatus: rejected\nbased_on_revision: 1\n"
                f'based_on_ref: "{sha}"\naffected_scopes:\n  - Retry'
            ),
        )
        adr_body = (
            "\n# Title\n\n## Context\nC.\n## Requirements\nR.\n## Alternatives\n"
            "| Option | Summary |\n| --- | --- |\n| 1. A | a |\n| 2. B | b |\n"
            "## Decision\nD.\n## Justification\nJ.\n## Consequences\nC.\n"
            "## Verification\nV.\n## References\n- Ref.\n"
        )
        for hdr in proposed_headers:
            body = adr_body if "type: adr" in hdr else "\n# Title\n\nBody.\n"
            ok_doc = doc(
                hdr
                + "\nopen_questions:\n"
                + '  - "REQ-001-002: confirm duty when value < 150 and weight > 2kg"\n'
                + '  - "Confirm TechState -> BizState mapping before acceptance"\n',
                body,
            )
            self.assertEqual(
                (), check_artifact.check_text(ok_doc, path="ok.md").findings, hdr
            )

        forbidden_headers = (
            (
                "type: requirements\nid: REQUIREMENTS-002\nstatus: accepted\n"
                'revision: 1\naccepted_on: "2026-12-21"\nacceptance_ref: "PR #1"',
                "when status is 'accepted'",
            ),
            (
                "type: design\nid: DESIGN-002\nstatus: superseded\n"
                'revision: 1\naccepted_on: "2026-12-21"\nacceptance_ref: "PR #1"\n'
                "supersession_reason: retired",
                "when status is 'superseded'",
            ),
            (
                "type: adr\nid: ADR-002\nstatus: accepted\n"
                'accepted_on: "2026-12-21"\nacceptance_ref: "PR #1"',
                "when status is 'accepted'",
            ),
            (
                "type: design-amendment\nid: DESIGN-001-AMENDMENT-003\n"
                f"design_id: DESIGN-001\nstatus: incorporated\nbased_on_revision: 1\n"
                f'based_on_ref: "{sha}"\naffected_scopes:\n  - Retry\n'
                'incorporated_revision: 2\naccepted_on: "2026-12-21"\nacceptance_ref: "PR #2"',
                "for design-amendment with status 'incorporated'",
            ),
        )
        for hdr, expected_msg in forbidden_headers:
            body = adr_body if "type: adr" in hdr else "\n# Title\n\nBody.\n"
            bad_doc = doc(hdr + '\nopen_questions:\n  - "Still open."', body)
            rep = check_artifact.check_text(bad_doc, path="bad.md")
            self.assertTrue(
                any(
                    "field 'open_questions' is forbidden" in f.message
                    and expected_msg in f.message
                    for f in rep.findings
                ),
                rep.findings,
            )

        # Empty list, scalar, null, empty item, unquoted colon mapping, and real <placeholder>.
        base = "type: requirements\nid: REQUIREMENTS-003\nstatus: proposed\n"
        for bad_oq, needle in (
            ("open_questions: []", "nonempty list"),
            ('open_questions: "single string"', "nonempty list"),
            ("open_questions: null", "nonempty list"),
            ('open_questions:\n  - ""', "must not be empty"),
            ("open_questions:\n  - REQ-001-001: unquoted colon", "quote strings"),
            ('open_questions:\n  - "Confirm <threshold> before merge"', "placeholder"),
        ):
            rep = check_artifact.check_text(doc(base + bad_oq), path="bad_oq.md")
            self.assertTrue(
                any(needle in f.message for f in rep.findings),
                f"{bad_oq}: {rep.findings}",
            )

        # Front-matter open_questions never triggers duplicate REQ-* or masks missing coverage.
        req_doc = "\n".join(
            [
                "---",
                "type: requirements",
                "id: REQUIREMENTS-010",
                "status: proposed",
                "open_questions:",
                '  - "REQ-010-001: confirm effective date before acceptance."',
                '  - "REQ-010-002: confirm filing scope before acceptance."',
                "---",
                "",
                "# Customs requirements",
                "",
                "- REQ-010-001: Apply duty threshold.",
                "- REQ-010-002: Collect shipper tax identifier.",
                "",
                "## Acceptance",
                "",
                "- Verify REQ-010-001 against sample parcel.",
                "",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            single = root / "requirements-010-customs.md"
            single.write_text(req_doc, encoding="utf-8")
            res_ok = run_cli(str(single))
            self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)

            cross_dir = root / "cross"
            cross_dir.mkdir()
            (cross_dir / "requirements-010-customs.md").write_text(
                req_doc, encoding="utf-8"
            )
            res_cross = run_cli("--cross-check", str(cross_dir))
            self.assertEqual(
                1, res_cross.returncode, res_cross.stdout + res_cross.stderr
            )
            self.assertIn(
                "requirement 'REQ-010-002' has no acceptance or verification reference",
                res_cross.stdout,
            )

    def test_premises_and_recommended_by_frontmatter_policies(self) -> None:
        sha = "a" * 40
        adr_body = (
            "\n# Title\n\n## Context\nC.\n## Requirements\nR.\n## Alternatives\n"
            "| Option | Summary |\n| --- | --- |\n| 1. A | a |\n| 2. B | b |\n"
            "## Decision\nD.\n## Justification\nJ.\n## Consequences\nC.\n"
            "## Verification\nV.\n## References\n- Ref.\n"
        )
        type_bases = (
            ("requirements", "id: REQUIREMENTS-001\n"),
            ("domain-model", ""),
            ("domain-workflow", ""),
            ("architecture", "id: ARCH-001\n"),
            ("adr", "id: ADR-001\n"),
            ("design", "id: DESIGN-001\n"),
            ("api-contract", "id: API-001\ncontract_paths:\n  - api.yaml\n"),
            ("roadmap", "id: ROADMAP-001\n"),
        )
        for doc_type, extra in type_bases:
            body = adr_body if doc_type == "adr" else "\n# Title\n\nBody.\n"
            rev = "" if doc_type == "adr" else "revision: 1\n"
            statuses = (
                "status: proposed\n",
                f'status: accepted\n{rev}accepted_on: "2026-12-22"\nacceptance_ref: "PR #1"\n',
                f'status: superseded\n{rev}accepted_on: "2026-12-22"\nacceptance_ref: "PR #1"\n'
                "supersession_reason: retired\n",
            )
            for st in statuses:
                hdr = (
                    f"type: {doc_type}\n{extra}{st}"
                    "premises:\n"
                    "  - ADR-002\n"
                    "  - RFC-014\n"
                    "  - docs/apis/partner/openapi.yaml\n"
                )
                rep = check_artifact.check_text(doc(hdr, body), path=f"{doc_type}.md")
                self.assertEqual((), rep.findings, f"{doc_type} {st}: {rep.findings}")

                if doc_type == "adr":
                    for rec in ('"agent:model"', '"human"', '"unknown"'):
                        adr_hdr = f"{hdr}recommended_by: {rec}\n"
                        rep_rec = check_artifact.check_text(
                            doc(adr_hdr, body), path="adr.md"
                        )
                        self.assertEqual((), rep_rec.findings, f"{rec}: {rep_rec}")
                else:
                    bad_rec = check_artifact.check_text(
                        doc(hdr + 'recommended_by: "agent"\n', body),
                        path=f"{doc_type}.md",
                    )
                    self.assertTrue(
                        any(
                            "field 'recommended_by' is forbidden" in f.message
                            for f in bad_rec.findings
                        ),
                        f"{doc_type}: {bad_rec.findings}",
                    )

        amend_hdr = (
            "type: design-amendment\nid: DESIGN-001-AMENDMENT-001\n"
            f"design_id: DESIGN-001\nstatus: proposed\nbased_on_revision: 1\n"
            f'based_on_ref: "{sha}"\naffected_scopes:\n  - Retry\n'
        )
        for bad_key, bad_val in (
            ("premises", "premises:\n  - ADR-001\n"),
            ("recommended_by", 'recommended_by: "agent"\n'),
        ):
            rep_am = check_artifact.check_text(doc(amend_hdr + bad_val), path="am.md")
            self.assertTrue(
                any(
                    f"field {bad_key!r} is forbidden" in f.message
                    for f in rep_am.findings
                ),
                rep_am.findings,
            )

        design_base = "type: design\nid: DESIGN-002\nstatus: proposed\n"
        for bad_prem, needle in (
            ("premises: []", "nonempty list"),
            ('premises: "ADR-001"', "nonempty list"),
            ('premises:\n  - ""', "must not be empty"),
            ('premises:\n  - "<ADR-001>"', "placeholder"),
            ("premises:\n  - DESIGN-001-AMENDMENT-001", "design-amendment"),
        ):
            rep_bp = check_artifact.check_text(doc(design_base + bad_prem), path="b.md")
            self.assertTrue(
                any(needle in f.message for f in rep_bp.findings),
                f"{bad_prem}: {rep_bp.findings}",
            )

        adr_base = "type: adr\nid: ADR-003\nstatus: proposed\n"
        for bad_rb, needle in (
            ("recommended_by:\n  - agent", "scalar string"),
            ('recommended_by: ""', "must not be empty"),
            ("recommended_by: null", "must not be empty"),
            ('recommended_by: "<who>"', "placeholder"),
        ):
            rep_rb = check_artifact.check_text(
                doc(adr_base + bad_rb, adr_body), path="rb.md"
            )
            self.assertTrue(
                any(needle in f.message for f in rep_rb.findings),
                f"{bad_rb}: {rep_rb.findings}",
            )


if __name__ == "__main__":
    unittest.main()
