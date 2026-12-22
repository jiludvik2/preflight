import html
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("define-change", "design-solution")

sys.path.insert(0, str(ROOT))
import deploy as deploy_mod  # noqa: E402

LINK = re.compile(r"\]\(([^)]+)\)")
INLINE_CODE = re.compile(r"`[^`\n]+`")
HEADING_RE = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$")
HTML_ANCHOR_RE = re.compile(r"""(?:^|\s)(?:id|name)\s*=\s*["']([^"']+)["']""")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")

FORBIDDEN_EXACT = (
    "pstack",
    "preflight-execution",
    "deliver-outcome",
    "agentic-skills",
    "formal-verify",
    "render-mermaid",
    "technical-writing",
    "unslop",
    "tinyfish",
    "/Users/",
    "--emit-smt2",
    "relational-and-numeric-model-checks",
    "check_decision_table.py",
    "deterministic-decision-table",
    "model-roles.default.yaml",
    "resolve_model.py",
    "configure_models.py",
    "model-selection.md",
    "configure-models.md",
    "pstack-integration.md",
)
FORBIDDEN_WORD_EXACT = (r"\bz3\b", r"\bZ3\b")
PRIVATE_CONSUMER_LEAKS = (
    "llm-quant-factory",
    "MarketData",
    "EcbDailyFx",
    "PLAN-R03",
    "TAKEOVER_OFFEROR",
    "issuer event intensities",
    "FCA Listing",
    "register signals",
    "register outputs",
    "Bronze",
    "Silver tables",
)


def _markdown_prose_lines(text: str) -> list[str]:
    lines: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        if fence_char:
            m_close = FENCE_RE.match(line)
            if (
                m_close
                and m_close.group(1)[0] == fence_char
                and len(m_close.group(1)) >= fence_len
                and line.strip() == m_close.group(1)
            ):
                fence_char = ""
                fence_len = 0
            continue
        m_open = FENCE_RE.match(line)
        if m_open:
            marker = m_open.group(1)
            info = line[m_open.end() :]
            if marker[0] == "`" and "`" in info:
                lines.append(line)
                continue
            fence_char = marker[0]
            fence_len = len(marker)
            continue
        lines.append(line)
    return lines


def _heading_slug(raw: str) -> str:
    heading = re.sub(r"!?\[([^]]*)\]\([^)]*\)", r"\1", raw.strip())
    heading = re.sub(r"!?\[([^]]*)\]\[[^]]*\]", r"\1", heading)
    heading = html.unescape(re.sub(r"<[^>]*>", "", heading)).lower()
    return re.sub(r"[^\w\- ]", "", heading).replace(" ", "-")


def _markdown_anchors(text: str) -> set[str]:
    found: set[str] = set()
    counts: dict[str, int] = {}
    for line in _markdown_prose_lines(text):
        if m_head := HEADING_RE.match(line):
            base = _heading_slug(m_head.group(1))
            if base:
                idx = counts.get(base, 0)
                found.add(base if idx == 0 else f"{base}-{idx}")
                counts[base] = idx + 1
        for m_id in HTML_ANCHOR_RE.finditer(INLINE_CODE.sub(" ", line)):
            found.add(m_id.group(1))
    return found


class PackageTests(unittest.TestCase):
    def assert_local_links(self, content_root: Path, boundary: Path) -> None:
        anchor_cache: dict[Path, set[str]] = {}
        for document in content_root.rglob("*.md"):
            raw_text = document.read_text(encoding="utf-8")
            prose = "\n".join(
                INLINE_CODE.sub(" ", line) for line in _markdown_prose_lines(raw_text)
            )
            for link in LINK.findall(prose):
                if "://" in link or link.startswith(("mailto:", "tel:")):
                    continue
                path_part, _, fragment = link.partition("#")
                destination = (
                    (document.parent / path_part).resolve()
                    if path_part
                    else document.resolve()
                )
                with self.subTest(document=document, link=link):
                    self.assertTrue(destination.is_relative_to(boundary.resolve()))
                    self.assertTrue(destination.is_file(), str(destination))
                    if fragment and destination.suffix.lower() == ".md":
                        if destination not in anchor_cache:
                            anchor_cache[destination] = _markdown_anchors(
                                destination.read_text(encoding="utf-8")
                            )
                        self.assertIn(
                            fragment,
                            anchor_cache[destination],
                            f"missing #{fragment} in {destination}",
                        )

    def test_source_links_resolve_within_the_pack(self) -> None:
        self.assert_local_links(ROOT / "skills", ROOT)
        self.assert_local_links(ROOT / "shared", ROOT)

    def test_pack_navigation_resolves(self) -> None:
        anchor_cache: dict[Path, set[str]] = {}
        for document in (ROOT / "README.md",):
            raw_text = document.read_text(encoding="utf-8")
            prose = "\n".join(
                INLINE_CODE.sub(" ", line) for line in _markdown_prose_lines(raw_text)
            )
            for link in LINK.findall(prose):
                if "://" in link or link.startswith(("mailto:", "tel:")):
                    continue
                path_part, _, fragment = link.partition("#")
                destination = (
                    (document.parent / path_part).resolve()
                    if path_part
                    else document.resolve()
                )
                with self.subTest(document=document, link=link):
                    self.assertTrue(destination.exists(), str(destination))
                    if (
                        fragment
                        and destination.is_file()
                        and destination.suffix.lower() == ".md"
                    ):
                        if destination not in anchor_cache:
                            anchor_cache[destination] = _markdown_anchors(
                                destination.read_text(encoding="utf-8")
                            )
                        self.assertIn(
                            fragment,
                            anchor_cache[destination],
                            f"missing #{fragment} in {destination}",
                        )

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
                "  Start([Start]) --> Check{Payment settled?}",
                "  Check -->|yes| Done[Done]",
                "  Check -->|no| Fail[Fail]",
                "```",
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
                    receipt = json.loads(
                        (target / name / ".preflight-owner.json").read_text(
                            encoding="utf-8"
                        )
                    )
                    self.assertEqual(
                        deploy_mod.read_source_version(ROOT), receipt["version"]
                    )
                    shared_dir = target / name / "references" / "_shared"
                    mermaid_script = shared_dir / "check_mermaid.py"
                    artifact_script = shared_dir / "check_artifact.py"
                    self.assertTrue(mermaid_script.is_file())
                    self.assertTrue(artifact_script.is_file())
                    self.assertFalse((shared_dir / "check_decision_table.py").exists())
                    self.assertFalse((shared_dir / "resolve_model.py").exists())
                    self.assertFalse((shared_dir / "model-roles.default.yaml").exists())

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
        self_path = Path(__file__).resolve()
        skip_parts = frozenset(
            {
                "__pycache__",
                ".venv",
                ".pytest_cache",
                ".mypy_cache",
                ".ruff_cache",
                ".git",
                ".scratch",
            }
        )
        for path in sorted(ROOT.rglob("*")):
            if (
                not path.is_file()
                or path.resolve() == self_path
                or path.name == "CHANGELOG.md"
                or path.suffix.lower() not in {".md", ".py", ".yaml", ".json"}
                or skip_parts & set(path.relative_to(ROOT).parts)
            ):
                continue
            text = path.read_text(encoding="utf-8")
            low = text.lower()
            rel = path.relative_to(ROOT)
            for term in FORBIDDEN_EXACT:
                with self.subTest(path=rel, term=term):
                    self.assertNotIn(
                        term,
                        text,
                        f"private or retired token {term!r} leaked into {rel}",
                    )
            for pattern in FORBIDDEN_WORD_EXACT:
                with self.subTest(path=rel, pattern=pattern):
                    self.assertIsNone(
                        re.search(pattern, text),
                        f"forbidden token {pattern!r} leaked into {rel}",
                    )
            for forbidden in PRIVATE_CONSUMER_LEAKS:
                with self.subTest(path=rel, token=forbidden):
                    self.assertNotIn(
                        forbidden.lower(),
                        low,
                        f"private consumer-repo token {forbidden!r} leaked into {rel}",
                    )

    def test_version_metadata_and_changelog_are_synchronized(self) -> None:
        pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        version = pyproject["project"]["version"]
        self.assertRegex(version, deploy_mod.SEMVER_RE)
        self.assertEqual(version, deploy_mod.read_source_version(ROOT))

        for name in SKILLS:
            with self.subTest(skill=name):
                content = (ROOT / "skills" / name / "SKILL.md").read_text(
                    encoding="utf-8"
                )
                frontmatter = yaml.safe_load(content.split("---", 2)[1])
                self.assertEqual(version, frontmatter["metadata"]["version"])

        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        releases = [
            match.group(1)
            for match in re.finditer(r"^## \[([^\]]+)\]", changelog, re.MULTILINE)
            if match.group(1) != "Unreleased"
        ]
        self.assertTrue(releases)
        self.assertEqual(version, releases[0])


if __name__ == "__main__":
    unittest.main()
