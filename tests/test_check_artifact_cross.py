"""Cross-artifact validation tests for check_artifact.py."""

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

    def test_adjacent_revision_draft_pair_and_duplicate_id_guards(self) -> None:
        sha = "a" * 40
        base_design = doc(
            "type: design\n"
            "id: DESIGN-020\n"
            "status: accepted\n"
            "revision: 2\n"
            'accepted_on: "2026-12-10"\n'
            'acceptance_ref: "PR #20"'
        )
        valid_draft = doc(
            "type: design\n"
            "id: DESIGN-020\n"
            "status: proposed\n"
            "based_on_revision: 2\n"
            f"based_on_ref: {sha}"
        )
        stale_draft = doc(
            "type: design\n"
            "id: DESIGN-020\n"
            "status: proposed\n"
            "based_on_revision: 1\n"
            f"based_on_ref: {sha}"
        )
        amend_stale = doc(
            "type: design-amendment\n"
            "id: DESIGN-020-AMENDMENT-001\n"
            "design_id: DESIGN-020\n"
            "status: proposed\n"
            "based_on_revision: 1\n"
            f"based_on_ref: {sha}\n"
            "affected_scopes: [Storage]"
        )

        # Valid adjacent baseline + draft pair passes --cross-check.
        ok_dir = self.root / "ok_pair"
        self.write("ok_pair/design-020.md", base_design)
        self.write("ok_pair/design-020.draft.md", valid_draft)
        res_ok = self.run_cli("--cross-check", "--json", ok_dir)
        self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)
        self.assertEqual([], json.loads(res_ok.stdout)["cross_findings"])

        # Stale based_on_revision reports stale revision draft finding.
        stale_dir = self.root / "stale_pair"
        self.write("stale_pair/design-020.md", base_design)
        stale_p = self.write("stale_pair/design-020.draft.md", stale_draft)
        res_stale = self.run_cli("--cross-check", "--json", stale_dir)
        self.assertEqual(1, res_stale.returncode, res_stale.stdout + res_stale.stderr)
        cf_stale = json.loads(res_stale.stdout)["cross_findings"]
        self.assertEqual(1, len(cf_stale), cf_stale)
        self.assertEqual(str(stale_p), cf_stale[0]["path"])
        self.assertEqual(5, cf_stale[0]["line"])
        self.assertIn("stale revision draft 'DESIGN-020'", cf_stale[0]["message"])

        # ADR adjacent .draft.md still fails as duplicate document ID.
        adr_dir = self.root / "adr_pair"
        self.write(
            "adr_pair/adr-020.md",
            self._adr_doc(
                "type: adr\n"
                "id: ADR-020\n"
                "status: accepted\n"
                'accepted_on: "2026-12-10"\n'
                'acceptance_ref: "PR #20"'
            ),
        )
        self.write(
            "adr_pair/adr-020.draft.md",
            self._adr_doc("type: adr\nid: ADR-020\nstatus: proposed"),
        )
        res_adr = self.run_cli("--cross-check", "--json", adr_dir)
        self.assertEqual(1, res_adr.returncode, res_adr.stdout + res_adr.stderr)
        cf_adr = json.loads(res_adr.stdout)["cross_findings"]
        self.assertEqual(1, len(cf_adr), cf_adr)
        self.assertIn("duplicate document ID 'ADR-020'", cf_adr[0]["message"])

        # Non-adjacent duplicate still fails as duplicate document ID.
        non_adj_dir = self.root / "non_adj"
        self.write("non_adj/a/design-020.md", base_design)
        self.write("non_adj/b/design-020.draft.md", valid_draft)
        res_non_adj = self.run_cli("--cross-check", "--json", non_adj_dir)
        self.assertEqual(
            1, res_non_adj.returncode, res_non_adj.stdout + res_non_adj.stderr
        )
        cf_non_adj = json.loads(res_non_adj.stdout)["cross_findings"]
        self.assertEqual(1, len(cf_non_adj), cf_non_adj)
        self.assertIn("duplicate document ID 'DESIGN-020'", cf_non_adj[0]["message"])

        # design-amendment targeting a design with an adjacent .draft.md emits one finding.
        amend_dir = self.root / "amend_pair"
        self.write("amend_pair/design-020.md", base_design)
        self.write("amend_pair/design-020.draft.md", valid_draft)
        self.write("amend_pair/design-020-amendment-001.md", amend_stale)
        res_amend = self.run_cli("--cross-check", "--json", amend_dir)
        self.assertEqual(1, res_amend.returncode, res_amend.stdout + res_amend.stderr)
        cf_amend = json.loads(res_amend.stdout)["cross_findings"]
        self.assertEqual(1, len(cf_amend), cf_amend)
        self.assertIn("based_on_revision (1)", cf_amend[0]["message"])

    def test_adjacent_requirements_draft_does_not_mask_dropped_acceptance(self) -> None:
        sha = "b" * 40
        req_dir = self.root / "req_pair"
        self.write(
            "req_pair/req-010.md",
            doc(
                "type: requirements\n"
                "id: REQUIREMENTS-010\n"
                "status: accepted\n"
                "revision: 1\n"
                'accepted_on: "2026-12-10"\n'
                'acceptance_ref: "PR #10"',
                "\n- REQ-010-001: Keep logs.\n"
                "- REQ-010-002: Reject invalid input.\n\n"
                "## Acceptance\n\n"
                "- Verify REQ-010-001 and REQ-010-002.\n",
            ),
        )
        draft_p = self.write(
            "req_pair/req-010.draft.md",
            doc(
                "type: requirements\n"
                "id: REQUIREMENTS-010\n"
                "status: proposed\n"
                "based_on_revision: 1\n"
                f"based_on_ref: {sha}",
                "\n- REQ-010-001: Keep logs.\n"
                "- REQ-010-002: Reject invalid input.\n\n"
                "## Acceptance\n\n"
                "- Verify REQ-010-001.\n",
            ),
        )
        res_fail = self.run_cli("--cross-check", "--json", req_dir)
        self.assertEqual(1, res_fail.returncode, res_fail.stdout + res_fail.stderr)
        cf = json.loads(res_fail.stdout)["cross_findings"]
        self.assertEqual(1, len(cf), cf)
        self.assertEqual(str(draft_p), cf[0]["path"])
        self.assertIn("REQ-010-002", cf[0]["message"])

        # A downstream design citing REQ-010-002 still counts as coverage.
        self.write(
            "req_pair/design-010.md",
            doc(
                "type: design\nid: DESIGN-010\nstatus: proposed",
                "\nImplements REQ-010-002 validation.\n",
            ),
        )
        res_ok = self.run_cli("--cross-check", "--json", req_dir)
        self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)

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

    def _run_cross_json(self, *paths: Path) -> tuple[int, list[dict[str, object]]]:
        res = self.run_cli("--cross-check", "--json", *paths)
        self.assertIn(res.returncode, (0, 1), res.stderr + res.stdout)
        return res.returncode, json.loads(res.stdout)["cross_findings"]

    def test_premises_unconfirmed_stale_cycles_amendments_and_draft_overlay(
        self,
    ) -> None:
        # 1. Proposed->proposed + external unresolved ID passes; accepted->proposed fails.
        b1 = self.root / "b1"
        p_adr1 = self.write(
            "b1/adr-001.md",
            self._adr_doc("type: adr\nid: ADR-001\nstatus: proposed"),
        )
        p_adr2 = self.write(
            "b1/adr-002.md",
            self._adr_doc(
                "type: adr\nid: ADR-002\nstatus: proposed\n"
                'recommended_by: "agent"\npremises:\n  - ADR-001\n  - RFC-014'
            ),
        )
        rc1, f1 = self._run_cross_json(b1)
        self.assertEqual(0, rc1, f1)
        self.assertEqual([], f1)

        p_adr2.write_text(
            self._adr_doc(
                "type: adr\nid: ADR-002\nstatus: accepted\n"
                'accepted_on: "2026-12-22"\nacceptance_ref: "PR #2"\n'
                'recommended_by: "agent"\npremises:\n  - ADR-001'
            ),
            encoding="utf-8",
        )
        rc2, f2 = self._run_cross_json(p_adr1, p_adr2)
        self.assertEqual(1, rc2)
        self.assertEqual(1, len(f2), f2)
        self.assertIn("unconfirmed premise 'ADR-001'", str(f2[0]["message"]))

        # 2. Stale premise (ADR + domain-model path), body+frontmatter distinct messages,
        #    duplicate refs deduped, and superseded source skipped.
        b2 = self.root / "b2"
        self.write(
            "b2/adr-001.md",
            self._adr_doc(
                "type: adr\nid: ADR-001\nstatus: superseded\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"\n'
                "supersession_reason: Replaced\npremises:\n  - ADR-001"
            ),
        )
        self.write(
            "b2/domain-old.md",
            doc(
                "type: domain-model\nstatus: superseded\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"\n'
                "supersession_reason: Replaced"
            ),
        )
        self.write(
            "b2/design-001.md",
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-22"\nacceptance_ref: "PR #2"\n'
                "premises:\n  - ADR-001\n  - adr-001.md\n  - domain-old.md",
                "\nSee ADR-001 in references.\n",
            ),
        )
        res_b2 = self.run_cli("--cross-check", "--repo-root", b2, "--json", b2)
        self.assertEqual(1, res_b2.returncode)
        f_b2 = json.loads(res_b2.stdout)["cross_findings"]
        msgs_b2 = [str(f["message"]) for f in f_b2]
        self.assertEqual(
            1, sum("stale premise 'ADR-001'" in m for m in msgs_b2), msgs_b2
        )
        self.assertEqual(
            1,
            sum("stale premise" in m and "domain-old.md" in m for m in msgs_b2),
            msgs_b2,
        )
        self.assertEqual(
            1,
            sum(
                "stale reference to superseded artifact 'ADR-001'" in m for m in msgs_b2
            ),
            msgs_b2,
        )
        self.assertFalse(any("self-premise" in m for m in msgs_b2), msgs_b2)

        # 3. Self-premise (normal + draft) and design-amendment target (no cycle double-report).
        repo, commit_sha, _ = self._init_git_repo()
        b3 = repo / "b3"
        self.write(
            "repo/b3/adr-010.md",
            self._adr_doc(
                "type: adr\nid: ADR-010\nstatus: proposed\npremises:\n  - ADR-010"
            ),
        )
        self.write(
            "repo/b3/design-010.md",
            doc(
                "type: design\nid: DESIGN-010\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"'
            ),
        )
        self.write(
            "repo/b3/design-010.draft.md",
            doc(
                "type: design\nid: DESIGN-010\nstatus: proposed\n"
                f"based_on_revision: 1\nbased_on_ref: {commit_sha}\n"
                "premises:\n  - DESIGN-010"
            ),
        )
        self.write(
            "repo/b3/design-010-amendment-001.md",
            doc(
                "type: design-amendment\nid: DESIGN-010-AMENDMENT-001\n"
                "design_id: DESIGN-010\nstatus: proposed\nbased_on_revision: 1\n"
                f"based_on_ref: {commit_sha}\naffected_scopes:\n  - Scope"
            ),
        )
        self.write(
            "repo/b3/adr-011.md",
            self._adr_doc(
                "type: adr\nid: ADR-011\nstatus: accepted\n"
                'accepted_on: "2026-12-22"\nacceptance_ref: "PR #2"\n'
                "premises:\n  - b3/design-010-amendment-001.md"
            ),
        )
        res_b3 = self.run_cli("--cross-check", "--repo-root", repo, "--json", b3)
        self.assertEqual(1, res_b3.returncode)
        msgs_b3 = [
            str(f["message"]) for f in json.loads(res_b3.stdout)["cross_findings"]
        ]
        self.assertEqual(3, len(msgs_b3), msgs_b3)
        self.assertEqual(2, sum("self-premise detected" in m for m in msgs_b3), msgs_b3)
        self.assertEqual(1, sum("non-governing premise" in m for m in msgs_b3), msgs_b3)

        # 4. Adjacent .draft.md resolution: accepted->baseline passes, explicit .draft.md fails.
        b4 = repo / "b4"
        self.write(
            "repo/b4/design-001.md",
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"'
            ),
        )
        self.write(
            "repo/b4/design-001.draft.md",
            doc(
                "type: design\nid: DESIGN-001\nstatus: proposed\n"
                f"based_on_revision: 1\nbased_on_ref: {commit_sha}"
            ),
        )
        d2_b4 = self.write(
            "repo/b4/design-002.md",
            doc(
                "type: design\nid: DESIGN-002\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-02"\nacceptance_ref: "PR #2"\n'
                "premises:\n  - DESIGN-001"
            ),
        )
        res_b4_ok = self.run_cli("--cross-check", "--repo-root", repo, "--json", b4)
        self.assertEqual(0, res_b4_ok.returncode, res_b4_ok.stdout + res_b4_ok.stderr)

        d2_b4.write_text(
            doc(
                "type: design\nid: DESIGN-002\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-02"\nacceptance_ref: "PR #2"\n'
                "premises:\n  - b4/design-001.draft.md"
            ),
            encoding="utf-8",
        )
        res_b4_bad = self.run_cli("--cross-check", "--repo-root", repo, "--json", b4)
        self.assertEqual(1, res_b4_bad.returncode)
        msgs_b4 = [
            str(f["message"]) for f in json.loads(res_b4_bad.stdout)["cross_findings"]
        ]
        self.assertEqual(1, len(msgs_b4), msgs_b4)
        self.assertIn("unconfirmed premise 'DESIGN-001'", msgs_b4[0])

        # 5. Draft-overlay cycles: draft-introduced caught; unchanged & draft-removed reported once.
        b5 = self.root / "b5"
        self.write(
            "b5/design-001.md",
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"'
            ),
        )
        self.write(
            "b5/design-002.md",
            doc(
                "type: design\nid: DESIGN-002\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-02"\nacceptance_ref: "PR #2"\n'
                "premises:\n  - DESIGN-001"
            ),
        )
        self.write(
            "b5/design-001.draft.md",
            doc(
                "type: design\nid: DESIGN-001\nstatus: proposed\n"
                "based_on_revision: 1\nbased_on_ref: " + "a" * 40 + "\n"
                "premises:\n  - DESIGN-002"
            ),
        )
        rc5, f5 = self._run_cross_json(b5)
        self.assertEqual(1, rc5)
        self.assertEqual(
            ["premise cycle detected: DESIGN-001 -> DESIGN-002 -> DESIGN-001"],
            [str(f["message"]) for f in f5],
        )

        b6 = self.root / "b6"
        self.write(
            "b6/design-001.md",
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"\n'
                "premises:\n  - DESIGN-002"
            ),
        )
        self.write(
            "b6/design-002.md",
            doc(
                "type: design\nid: DESIGN-002\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-02"\nacceptance_ref: "PR #2"\n'
                "premises:\n  - DESIGN-001"
            ),
        )
        self.write(
            "b6/design-003.md",
            doc(
                "type: design\nid: DESIGN-003\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-03"\nacceptance_ref: "PR #3"'
            ),
        )
        self.write(
            "b6/design-003.draft.md",
            doc(
                "type: design\nid: DESIGN-003\nstatus: proposed\n"
                "based_on_revision: 1\nbased_on_ref: " + "a" * 40
            ),
        )
        rc6, f6 = self._run_cross_json(b6)
        self.assertEqual(1, rc6)
        self.assertEqual(
            ["premise cycle detected: DESIGN-001 -> DESIGN-002 -> DESIGN-001"],
            [str(f["message"]) for f in f6],
        )

        # Draft removing a baseline cycle still reports the baseline cycle exactly once.
        b7 = self.root / "b7"
        self.write(
            "b7/design-001.md",
            doc(
                "type: design\nid: DESIGN-001\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"\n'
                "premises:\n  - DESIGN-002"
            ),
        )
        self.write(
            "b7/design-002.md",
            doc(
                "type: design\nid: DESIGN-002\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-02"\nacceptance_ref: "PR #2"\n'
                "premises:\n  - DESIGN-001"
            ),
        )
        self.write(
            "b7/design-001.draft.md",
            doc(
                "type: design\nid: DESIGN-001\nstatus: proposed\n"
                "based_on_revision: 1\nbased_on_ref: " + "a" * 40
            ),
        )
        rc7, f7 = self._run_cross_json(b7)
        self.assertEqual(1, rc7)
        self.assertEqual(
            ["premise cycle detected: DESIGN-001 -> DESIGN-002 -> DESIGN-001"],
            [str(f["message"]) for f in f7],
        )

        # 6. NO_ID_TYPES (domain-model) adjacent .draft.md self-premise, draft-overlay cycle,
        #    and unchanged-cycle label deduplication.
        b8 = repo / "b8"
        self.write(
            "repo/b8/orders.md",
            doc(
                "type: domain-model\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"'
            ),
        )
        self.write(
            "repo/b8/orders.draft.md",
            doc(
                "type: domain-model\nstatus: proposed\n"
                f"based_on_revision: 1\nbased_on_ref: {commit_sha}\n"
                "premises:\n  - b8/orders.md"
            ),
        )
        res_b8_self = self.run_cli("--cross-check", "--repo-root", repo, "--json", b8)
        self.assertEqual(1, res_b8_self.returncode)
        msgs_b8_self = [
            str(f["message"]) for f in json.loads(res_b8_self.stdout)["cross_findings"]
        ]
        self.assertEqual(1, len(msgs_b8_self), msgs_b8_self)
        self.assertIn("self-premise detected", msgs_b8_self[0])

        b9 = repo / "b9"
        orders_b9 = self.write(
            "repo/b9/orders.md",
            doc(
                "type: domain-model\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"'
            ),
        )
        self.write(
            "repo/b9/orders.draft.md",
            doc(
                "type: domain-model\nstatus: proposed\n"
                f"based_on_revision: 1\nbased_on_ref: {commit_sha}\n"
                "premises:\n  - ADR-020"
            ),
        )
        self.write(
            "repo/b9/adr-020.md",
            self._adr_doc(
                "type: adr\nid: ADR-020\nstatus: accepted\n"
                'accepted_on: "2026-12-02"\nacceptance_ref: "PR #2"\n'
                "premises:\n  - b9/orders.md"
            ),
        )
        res_b9 = self.run_cli("--cross-check", "--repo-root", repo, "--json", b9)
        self.assertEqual(1, res_b9.returncode)
        msgs_b9 = [
            str(f["message"]) for f in json.loads(res_b9.stdout)["cross_findings"]
        ]
        self.assertEqual(1, len(msgs_b9), msgs_b9)
        self.assertIn("premise cycle detected", msgs_b9[0])

        # Unchanged baseline cycle involving domain-model + draft modifying premises emits once.
        orders_b9.write_text(
            doc(
                "type: domain-model\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"\n'
                "premises:\n  - ADR-020"
            ),
            encoding="utf-8",
        )
        res_b9_dup = self.run_cli("--cross-check", "--repo-root", repo, "--json", b9)
        self.assertEqual(1, res_b9_dup.returncode)
        msgs_b9_dup = [
            str(f["message"]) for f in json.loads(res_b9_dup.stdout)["cross_findings"]
        ]
        self.assertEqual(1, len(msgs_b9_dup), msgs_b9_dup)
        self.assertIn("premise cycle detected", msgs_b9_dup[0])

        # 7. Invalid design-amendment carrying premises is skipped by cross-check premises rules.
        b10 = repo / "b10"
        self.write(
            "repo/b10/design-030.md",
            doc(
                "type: design\nid: DESIGN-030\nstatus: accepted\nrevision: 1\n"
                'accepted_on: "2026-12-01"\nacceptance_ref: "PR #1"'
            ),
        )
        self.write(
            "repo/b10/design-030-amendment-001.md",
            doc(
                "type: design-amendment\nid: DESIGN-030-AMENDMENT-001\n"
                "design_id: DESIGN-030\nstatus: proposed\nbased_on_revision: 1\n"
                f"based_on_ref: {commit_sha}\naffected_scopes:\n  - Scope\n"
                "premises:\n  - DESIGN-030"
            ),
        )
        res_b10 = self.run_cli("--cross-check", "--repo-root", repo, "--json", b10)
        self.assertEqual(1, res_b10.returncode)
        self.assertEqual([], json.loads(res_b10.stdout)["cross_findings"])


if __name__ == "__main__":
    unittest.main()
