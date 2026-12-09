import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
from typing import Any
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load_resolver(path: Path) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("model_resolver", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.repo = self.root / "project"
        self.repo.mkdir()
        self.user = self.root / ".config/preflight/model-roles.yaml"
        self.repo_config = self.repo / ".preflight/model-roles.yaml"
        self.resolver = load_resolver(ROOT / "shared/resolve_model.py")
        self.home_patch = patch.object(
            self.resolver.Path, "home", return_value=self.root
        )
        self.home_patch.start()

    def tearDown(self) -> None:
        self.home_patch.stop()
        self.temporary.cleanup()

    def write(self, path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def resolve(
        self,
        workflow: str = "domain",
        role: str = "author",
        complexity: str | None = "complex",
    ) -> dict[str, Any]:
        result: dict[str, Any] = self.resolver.resolve(
            workflow, role, complexity, self.repo
        )
        return result

    def test_shipped_task_assignments(self) -> None:
        standard_medium = ("gpt-6.1-sol", "medium", "standard")
        standard_high = ("gpt-6.1-sol", "high", "standard")
        judgment_medium = ("gpt-6-astra", "medium", "judgment")
        judgment_high = ("gpt-6-astra", "high", "judgment")
        complexity_levels = (None, "routine", "complex", "high-risk")
        assignments = {
            ("requirements", "author"): (
                standard_medium,
                standard_medium,
                standard_high,
                judgment_high,
            ),
            ("requirements", "reviewer"): (
                standard_medium,
                standard_medium,
                standard_high,
                judgment_high,
            ),
            ("domain", "author"): (
                judgment_high,
                standard_medium,
                judgment_medium,
                judgment_high,
            ),
            ("domain", "reviewer"): (
                judgment_high,
                standard_medium,
                judgment_high,
                judgment_high,
            ),
            ("architecture", "author"): (
                judgment_high,
                standard_high,
                judgment_high,
                judgment_high,
            ),
            ("architecture", "reviewer"): (
                judgment_high,
                standard_high,
                judgment_high,
                judgment_high,
            ),
            ("decision", "analyst"): (
                standard_high,
                standard_high,
                judgment_high,
                judgment_high,
            ),
            ("decision", "author"): (
                standard_high,
                standard_medium,
                standard_high,
                judgment_high,
            ),
            ("decision", "reviewer"): (
                standard_high,
                standard_high,
                standard_high,
                judgment_high,
            ),
            ("design", "author"): (
                standard_high,
                standard_medium,
                standard_high,
                judgment_high,
            ),
            ("design", "reviewer"): (
                standard_high,
                standard_medium,
                standard_high,
                judgment_high,
            ),
            ("api", "author"): (
                standard_high,
                standard_medium,
                standard_high,
                judgment_high,
            ),
            ("api", "reviewer"): (
                standard_high,
                standard_medium,
                standard_high,
                judgment_high,
            ),
        }
        shipped = self.resolver.read_yaml(ROOT / "config/model-roles.default.yaml")
        self.assertEqual(set(complexity_levels[1:]), set(self.resolver.COMPLEXITIES))
        self.assertEqual(
            set(assignments),
            {
                (task, role)
                for task, workflow in shipped["workflows"].items()
                for role in workflow["roles"]
            },
        )
        seen = 0
        for (task, role), expected_levels in assignments.items():
            for level, expected in zip(complexity_levels, expected_levels, strict=True):
                with self.subTest(task=task, role=role, level=level):
                    actual = self.resolve(task, role, level)
                    self.assertNotIn("profile", actual)
                    self.assertEqual("default", actual["source"])
                    self.assertEqual(
                        expected,
                        tuple(
                            actual[field]
                            for field in ("model", "reasoning_effort", "alias")
                        ),
                    )
                    seen += 1
        self.assertEqual(52, seen)

    def test_repo_overrides_user_without_merging_them(self) -> None:
        self.write(
            self.user,
            "version: 2\nmodels:\n  standard: user-model\n",
        )
        self.assertEqual("user-model", self.resolve("requirements")["model"])
        self.write(self.repo_config, "version: 2\nmodels:\n  judgment: project-model\n")
        result = self.resolve()
        self.assertEqual(
            ("project-model", str(self.repo_config)),
            (result["model"], result["config_path"]),
        )
        self.assertNotIn("profile", result)
        self.assertEqual("gpt-6.1-sol", self.resolve("requirements")["model"])

    def test_alias_swap_and_fieldwise_overrides(self) -> None:
        self.write(
            self.repo_config,
            """version: 2
models:
  standard: custom-standard
  judgment: custom-judgment
workflows:
  domain:
    roles:
      author:
        complexity:
          complex: {reasoning_effort: max}
""",
        )
        result = self.resolve()
        self.assertEqual(
            ("custom-judgment", "max"), (result["model"], result["reasoning_effort"])
        )
        self.assertNotIn("profile", result)
        self.assertEqual("custom-standard", self.resolve("api")["model"])
        self.assertEqual("custom-standard", self.resolve("requirements")["model"])

    def test_invalid_config_never_falls_back(self) -> None:
        for content in (
            "version: 1\n",
            "version: 2\nmodles: {}\n",
            "version: 2\nprofile: baseline\n",
            "version: 2\nprofile: optimised\n",
            "version: 2\nprofile: cheaper\n",
            "version: 2\nprofiles: {optimised: {defaults: {model: missing}}}\n",
            "version: 2\nprofiles: {optimised: {models: {standard: other}}}\n",
            "version: 2\ndefaults: {model: missing}\n",
            "version: 2\nmodels: {standard: ''}\n",
            "version: 2\nmodels: {standard: judgment}\n",
            "version: 2\nmodels:\n  standard: first\n  standard: second\n",
            "version: 2\nworkflows: {design: {roles: {auther: {}}}}\n",
            "version: 2\nworkflows: {unknown: {roles: {author: {}}}}\n",
            "version: 2\nworkflows: {domain: {roles: {author: {complexity: {tiny: {}}}}}}\n",
            "version: 2\ndefaults: {reasoning_effort: [high]}\n",
        ):
            with self.subTest(content=content):
                self.write(self.repo_config, content)
                with self.assertRaises(self.resolver.ConfigError):
                    self.resolve()

    def test_broken_link_missing_yaml_and_unknown_task_are_reported(self) -> None:
        with self.assertRaises(self.resolver.ConfigError):
            self.resolve("missing")
        with patch.object(self.resolver, "yaml", None):
            with self.assertRaisesRegex(self.resolver.ConfigError, "PyYAML"):
                self.resolve()
        self.repo_config.parent.mkdir()
        self.repo_config.symlink_to(self.root / "absent.yaml")
        with self.assertRaisesRegex(self.resolver.ConfigError, "cannot read"):
            self.resolve()

    def test_refuses_symlinked_config_files_preflight_dir_and_nonregular_files(
        self,
    ) -> None:
        outside = self.root / "outside.yaml"
        outside.write_text(
            "version: 2\nmodels:\n  judgment: escaped-model\n", encoding="utf-8"
        )
        self.repo_config.parent.mkdir()
        self.repo_config.symlink_to(outside)
        with self.assertRaisesRegex(self.resolver.ConfigError, "symlink"):
            self.resolve()

        self.repo_config.unlink()
        self.repo_config.parent.rmdir()
        outside_dir = self.root / "outside-preflight"
        outside_dir.mkdir()
        (outside_dir / "model-roles.yaml").write_text(
            "version: 2\nmodels:\n  judgment: escaped-model\n", encoding="utf-8"
        )
        self.repo_config.parent.symlink_to(outside_dir, target_is_directory=True)
        with self.assertRaisesRegex(self.resolver.ConfigError, "symlink"):
            self.resolve()

        self.repo_config.parent.unlink()
        self.user.parent.mkdir(parents=True)
        self.user.symlink_to(outside)
        with self.assertRaisesRegex(self.resolver.ConfigError, "symlink"):
            self.resolve()
        self.user.unlink()

        if hasattr(os, "mkfifo"):
            fifo = self.repo_config
            fifo.parent.mkdir()
            os.mkfifo(fifo)
            try:
                result = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "shared/resolve_model.py"),
                        "--repo",
                        str(self.repo),
                        "--workflow",
                        "domain",
                        "--role",
                        "author",
                        "--complexity",
                        "complex",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
            except subprocess.TimeoutExpired:
                self.fail("resolve_model hung on FIFO instead of failing closed")
            self.assertNotEqual(0, result.returncode)
            self.assertIn("regular", result.stderr)

    def test_refuses_oversized_model_configuration(self) -> None:
        oversized = "version: 2\n# " + ("a" * (2 * 1024 * 1024)) + "\n"
        self.write(self.repo_config, oversized)
        with self.assertRaisesRegex(self.resolver.ConfigError, "exceeds"):
            self.resolve()

    def test_malformed_yaml_error_omits_raw_source_lines(self) -> None:
        secret = "TOP_SECRET_TOKEN_98765"
        for label, payload in (
            ("scanner_error", f"version: 2\n  bad: indent: {secret}\n"),
            ("undefined_alias", f"version: 2\nmodels: {{standard: *{secret}}}\n"),
        ):
            with self.subTest(label=label):
                self.write(self.repo_config, payload)
                with self.assertRaises(self.resolver.ConfigError) as caught:
                    self.resolve()
                self.assertNotIn(secret, str(caught.exception))
                self.assertIn("line 2", str(caught.exception))

    def test_legacy_config_is_not_read_or_changed(self) -> None:
        for legacy in (
            self.repo / ".delivery-readiness/model-roles.yaml",
            self.root / ".config/delivery-readiness/model-roles.yaml",
        ):
            self.write(legacy, "unrelated settings\n")
        self.assertEqual("default", self.resolve()["source"])
        self.assertEqual("unrelated settings\n", legacy.read_text())

    def test_installed_resolver_works_independently_and_preserves_external_config(
        self,
    ) -> None:
        self.write(
            self.user,
            "version: 2\nmodels:\n  standard: operator-model\n",
        )
        original = self.user.read_bytes()
        target = self.root / "installed/skills"
        for skill in ("define-change", "design-solution"):
            for operation in ("install", "reinstall"):
                subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "deploy.py"),
                        operation,
                        "--target",
                        str(target),
                        skill,
                    ],
                    check=True,
                    capture_output=True,
                )
                resolver = target / skill / "references/_shared/resolve_model.py"
                result = subprocess.run(
                    [
                        sys.executable,
                        str(resolver),
                        "--repo",
                        str(self.repo),
                        "--user-config",
                        str(self.user),
                        "--workflow",
                        "requirements",
                        "--role",
                        "author",
                        "--complexity",
                        "complex",
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                resolved = json.loads(result.stdout)
                self.assertEqual("operator-model", resolved["model"])
                self.assertNotIn("profile", resolved)
                self.assertFalse(list((target / skill).rglob("__pycache__")))
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "deploy.py"),
                    "uninstall",
                    "--target",
                    str(target),
                    skill,
                ],
                check=True,
                capture_output=True,
            )
            self.assertEqual(original, self.user.read_bytes())


if __name__ == "__main__":
    unittest.main()
