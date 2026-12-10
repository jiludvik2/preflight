import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("define-change", "design-solution")
LINK = re.compile(r"\]\(([^)]+)\)")


class PackageTests(unittest.TestCase):
    def assert_local_links(self, content_root: Path, boundary: Path) -> None:
        for document in content_root.rglob("*.md"):
            for link in LINK.findall(document.read_text()):
                if "://" in link or link.startswith("#"):
                    continue
                destination = (document.parent / link.split("#", 1)[0]).resolve()
                with self.subTest(document=document, link=link):
                    self.assertTrue(destination.is_relative_to(boundary.resolve()))
                    self.assertTrue(destination.is_file(), str(destination))

    def test_source_links_resolve_within_the_pack(self) -> None:
        self.assert_local_links(ROOT / "skills", ROOT)
        self.assert_local_links(ROOT / "shared", ROOT)

    def test_pack_navigation_resolves(self) -> None:
        documents = (ROOT / "README.md",)
        for document in documents:
            for link in LINK.findall(document.read_text()):
                if "://" in link or link.startswith("#"):
                    continue
                with self.subTest(document=document, link=link):
                    self.assertTrue((document.parent / link.split("#", 1)[0]).exists())

    def test_real_packages_install_individually_with_self_contained_references(
        self,
    ) -> None:
        for name in SKILLS:
            with self.subTest(skill=name), tempfile.TemporaryDirectory() as temporary:
                target = Path(temporary) / "skills"
                result = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "deploy.py"),
                        "install",
                        "--target",
                        str(target),
                        name,
                    ],
                    env={
                        "HOME": str(Path(temporary) / "empty-home"),
                        "CODEX_HOME": str(Path(temporary) / "empty-codex"),
                        "PYTHONDONTWRITEBYTECODE": "1",
                    },
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual({name}, {path.name for path in target.iterdir()})
                package = target / name
                self.assert_local_links(package, package)
                self.assertFalse((package / "tests").exists())
                self.assertFalse((package / "evaluations").exists())
                self.assertFalse((package / "deploy.py").exists())
                self.assertTrue(
                    (package / "references/_shared/principles.md").is_file()
                )

    def test_preparation_cli_lifecycle_preserves_config_and_metadata(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "skills"
            package = target / "design-solution"

            def run(operation: str, *extra: str) -> None:
                result = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "deploy.py"),
                        operation,
                        "--target",
                        str(target),
                        *extra,
                        "design-solution",
                    ],
                    env={
                        "HOME": str(Path(temporary) / "empty-home"),
                        "CODEX_HOME": str(Path(temporary) / "empty-codex"),
                        "PYTHONDONTWRITEBYTECODE": "1",
                    },
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(0, result.returncode, result.stderr)

            run("install")
            metadata = yaml.safe_load((package / "agents/openai.yaml").read_text())
            self.assertEqual(
                yaml.safe_load(
                    (ROOT / "skills/design-solution/agents/openai.yaml").read_text()
                ),
                metadata,
            )
            self.assertIn("$design-solution", metadata["interface"]["default_prompt"])
            receipt = json.loads((package / ".preflight-owner.json").read_text())
            self.assertEqual("design-solution", receipt["skill"])
            self.assertIn("agents/openai.yaml", receipt["managed_files"])
            self.assert_local_links(package, package)

            config = package / "preferences.yaml"
            config.write_bytes(b"retain: true\n")
            run("reinstall")
            self.assertEqual(b"retain: true\n", config.read_bytes())
            self.assertEqual(
                metadata, yaml.safe_load((package / "agents/openai.yaml").read_text())
            )
            run("uninstall")
            self.assertFalse(package.exists())
            self.assertFalse((target.parent / ".preflight-backups").exists())

    def test_isolated_install_embeds_and_executes_deterministic_verifiers(self) -> None:
        mermaid_doc = "\n".join(
            [
                "```mermaid",
                "flowchart TD",
                "  Start([Start]) --> Check{Valid?}",
                "  Check -->|yes| Done[Done]",
                "  Check -->|no| Fail[Fail]",
                "```",
                "",
            ]
        )
        decision_table_doc = "\n".join(
            [
                "<!-- decision-table: hit_policy=unique; inputs=member:bool; outputs=discount -->",
                "",
                "| member | discount |",
                "| --- | --- |",
                "| true | 10 |",
                "| false | 0 |",
                "",
            ]
        )
        requirements_doc = "\n".join(
            [
                "---",
                "type: requirements",
                "id: REQUIREMENTS-001",
                "status: accepted",
                "revision: 1",
                'accepted_on: "2026-12-09"',
                'acceptance_ref: "PR #1"',
                "---",
                "",
                "# Requirements",
                "",
                "- REQ-001-001: Keep audit records.",
                "",
                "## Acceptance",
                "",
                "- Verify REQ-001-001 passes.",
                "",
            ]
        )
        adr_doc = "\n".join(
            [
                "---",
                "type: adr",
                "id: ADR-001",
                "status: accepted",
                'accepted_on: "2026-12-09"',
                'acceptance_ref: "PR #1"',
                "---",
                "",
                "# ADR-001: Audit storage",
                "",
                "## Context",
                "Context.",
                "",
                "## Requirements",
                "Covers REQ-001-001.",
                "",
                "## Alternatives",
                "Option A.",
                "",
                "## Decision",
                "Choose Option A.",
                "",
                "## Justification",
                "Evidence.",
                "",
                "## Consequences",
                "Tradeoffs.",
                "",
                "## Verification",
                "Observed check.",
                "",
                "## References",
                "- REQUIREMENTS-001",
                "",
            ]
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "skills"
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            install = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "deploy.py"),
                    "install",
                    "--target",
                    str(target),
                    "--all",
                ],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(0, install.returncode, install.stderr)
            self.assertEqual(set(SKILLS), {path.name for path in target.iterdir()})

            docs_dir = root / "docs"
            docs_dir.mkdir()
            (docs_dir / "requirements-001.md").write_text(
                requirements_doc, encoding="utf-8"
            )
            (docs_dir / "adr-001.md").write_text(adr_doc, encoding="utf-8")

            for name in SKILLS:
                with self.subTest(skill=name):
                    shared_dir = target / name / "references" / "_shared"
                    mermaid_script = shared_dir / "check_mermaid.py"
                    table_script = shared_dir / "check_decision_table.py"
                    artifact_script = shared_dir / "check_artifact.py"
                    self.assertTrue(mermaid_script.is_file())
                    self.assertTrue(table_script.is_file())
                    self.assertTrue(artifact_script.is_file())

                    mermaid_res = subprocess.run(
                        [sys.executable, str(mermaid_script), "-", "--json"],
                        input=mermaid_doc,
                        capture_output=True,
                        text=True,
                        cwd=root,
                        env=env,
                    )
                    self.assertEqual(
                        0,
                        mermaid_res.returncode,
                        mermaid_res.stdout + mermaid_res.stderr,
                    )
                    self.assertIs(json.loads(mermaid_res.stdout)["ok"], True)

                    table_ok = subprocess.run(
                        [sys.executable, str(table_script), "-", "--json"],
                        input=decision_table_doc,
                        capture_output=True,
                        text=True,
                        cwd=root,
                        env=env,
                    )
                    self.assertEqual(
                        0, table_ok.returncode, table_ok.stdout + table_ok.stderr
                    )
                    self.assertEqual("verified", json.loads(table_ok.stdout)["status"])

                    table_res = subprocess.run(
                        [sys.executable, str(table_script), "-", "--emit-smt2"],
                        input=decision_table_doc,
                        capture_output=True,
                        text=True,
                        cwd=root,
                        env=env,
                    )
                    self.assertEqual(
                        0, table_res.returncode, table_res.stdout + table_res.stderr
                    )
                    self.assertIn("(check-sat)", table_res.stdout)

                    artifact_res = subprocess.run(
                        [
                            sys.executable,
                            str(artifact_script),
                            "--cross-check",
                            "--json",
                            str(docs_dir),
                        ],
                        capture_output=True,
                        text=True,
                        cwd=root,
                        env=env,
                    )
                    self.assertEqual(
                        0,
                        artifact_res.returncode,
                        artifact_res.stdout + artifact_res.stderr,
                    )
                    artifact_payload = json.loads(artifact_res.stdout)
                    self.assertIs(artifact_payload["ok"], True)
                    self.assertEqual([], artifact_payload["cross_findings"])

    def test_no_private_workflow_or_checkout_leaks(self) -> None:
        forbidden = (
            "pstack",
            "preflight-execution",
            "deliver-outcome",
            "agentic-skills",
            "formal-verify",
            "tinyfish",
            "/Users/",
        )
        targets = [
            ROOT / "deploy.py",
            ROOT / "skill_install.py",
            ROOT / "README.md",
            *(ROOT / "shared").rglob("*"),
            *(ROOT / "skills").rglob("*"),
        ]
        allowed_lines = (
            "No pstack or formal checker is required",
            "statecharts do not require `pstack` or TLA+/TLC",
        )
        for path in targets:
            if not path.is_file() or path.suffix not in {".md", ".py", ".yaml"}:
                continue
            filtered = "\n".join(
                line
                for line in path.read_text(encoding="utf-8").splitlines()
                if not any(ok in line for ok in allowed_lines)
            )
            for term in forbidden:
                with self.subTest(path=path.relative_to(ROOT), term=term):
                    self.assertNotIn(term, filtered)


if __name__ == "__main__":
    unittest.main()
