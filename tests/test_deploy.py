import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy.py"

sys.path.insert(0, str(ROOT))
import deploy as deploy_mod  # noqa: E402
import skill_install  # noqa: E402


class DeployTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.source = self.base / "source"
        for name in ("define-change", "design-solution"):
            skill = self.source / "skills" / name / "references"
            skill.mkdir(parents=True)
            (skill.parent / "SKILL.md").write_text(
                f"---\nname: {name}\n---\n[common](../../shared/common.md)\n"
            )
            (skill / "child.md").write_text("[common](../../../shared/common.md)\n")
        (self.source / "shared").mkdir()
        (self.source / "shared" / "common.md").write_text("original\n")
        (self.source / "config").mkdir()
        (self.source / "config/model-roles.default.yaml").write_text("version: 2\n")
        (self.source / "pyproject.toml").write_text(
            '[project]\nname = "preflight-checks"\nversion = "0.7.0"\n'
        )
        self.target = self.base / "target" / "skills"
        self.output = io.StringIO()
        self.home = self.base / "home"
        home_patch = patch.object(Path, "home", return_value=self.home)
        home_patch.start()
        self.addCleanup(home_patch.stop)
        env_patch = patch.dict(os.environ, {}, clear=True)
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        copied = self.source / "deploy.py"
        copied.write_text(DEPLOY.read_text())
        (self.source / "skill_install.py").write_text(
            (ROOT / "skill_install.py").read_text()
        )
        return subprocess.run(
            [sys.executable, "-S", str(copied), *args],
            text=True,
            capture_output=True,
            env={"PATH": "/usr/bin:/bin"},
        )

    def install_source(self, *args: str) -> int:
        old = deploy_mod.SOURCE_ROOT
        deploy_mod.SOURCE_ROOT = self.source
        try:
            with redirect_stdout(self.output), redirect_stderr(self.output):
                return int(deploy_mod.main(list(args)))
        finally:
            deploy_mod.SOURCE_ROOT = old

    def test_install_all_stages_shared_and_rewrites_links(self) -> None:
        self.assertEqual(
            0, self.install_source("install", "--target", str(self.target), "--all")
        )
        self.assertEqual(
            {"define-change", "design-solution"},
            {path.name for path in self.target.iterdir()},
        )
        package = self.target / "define-change"
        self.assertTrue((package / "references" / "_shared" / "common.md").is_file())
        self.assertIn(
            "references/_shared/common.md", (package / "SKILL.md").read_text()
        )
        self.assertIn(
            "_shared/common.md", (package / "references" / "child.md").read_text()
        )
        receipt = json.loads((package / ".preflight-owner.json").read_text())
        self.assertIn("SKILL.md", receipt["managed_files"])
        self.assertEqual("0.7.0", receipt["version"])

    def test_legacy_unversioned_receipt_reinstalls_and_bad_version_fails_closed(
        self,
    ) -> None:
        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        receipt_path = self.target / "define-change" / ".preflight-owner.json"
        legacy = json.loads(receipt_path.read_text())
        legacy.pop("version", None)
        receipt_path.write_text(json.dumps(legacy, indent=2) + "\n")

        self.assertEqual(
            0,
            self.install_source(
                "reinstall", "--target", str(self.target), "define-change"
            ),
        )
        updated = json.loads(receipt_path.read_text())
        self.assertEqual("0.7.0", updated["version"])

        for bad_version in ("not-semver", "1.0.0-01", 123, None):
            with self.subTest(bad_version=bad_version):
                broken = dict(updated, version=bad_version)
                receipt_path.write_text(json.dumps(broken, indent=2) + "\n")
                for op in ("reinstall", "uninstall"):
                    self.assertEqual(
                        2,
                        self.install_source(
                            op, "--target", str(self.target), "define-change"
                        ),
                    )
                    self.assertTrue((self.target / "define-change").is_dir())
        receipt_path.write_text(json.dumps(updated, indent=2) + "\n")

        (self.source / "pyproject.toml").write_text(
            '[project]\nname = "preflight-checks"\nversion = "not-semver"\n'
        )
        self.assertEqual(
            2,
            self.install_source(
                "install", "--target", str(self.target), "design-solution"
            ),
        )
        self.assertFalse((self.target / "design-solution").exists())

    def test_unknown_skill_fails_before_any_write(self) -> None:
        for operation in ("install", "reinstall", "uninstall"):
            with self.subTest(operation=operation):
                self.assertEqual(
                    2,
                    self.install_source(
                        operation,
                        "--target",
                        str(self.target),
                        "preflight-execution",
                    ),
                )
                self.assertFalse(self.target.parent.exists())
        self.assertIn("unknown", self.output.getvalue())

    def test_uninstall_all_skips_absent_but_refuses_unowned_packages(self) -> None:
        self.assertEqual(
            0, self.install_source("uninstall", "--target", str(self.target), "--all")
        )
        self.assertFalse(self.target.parent.exists())
        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        unowned = self.target / "design-solution"
        unowned.mkdir()
        (unowned / "keep.txt").write_text("Unowned.\n")
        self.assertEqual(
            2, self.install_source("uninstall", "--target", str(self.target), "--all")
        )
        self.assertTrue((self.target / "define-change").is_dir())
        self.assertEqual("Unowned.\n", (unowned / "keep.txt").read_text())

    def test_reinstall_preserves_unknown_configuration_and_refuses_collision(
        self,
    ) -> None:
        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        package = self.target / "define-change"
        config = package / "config" / "local.yaml"
        config.parent.mkdir()
        config.write_bytes(b'{"keep": true}\n')
        (self.source / "skills" / "define-change" / "SKILL.md").write_text(
            "---\nname: define-change\n---\nchanged\n"
        )
        self.assertEqual(
            0,
            self.install_source(
                "reinstall", "--target", str(self.target), "define-change"
            ),
        )
        self.assertEqual(b'{"keep": true}\n', config.read_bytes())
        (package / "extra.txt").write_text("local")
        (self.source / "skills" / "define-change" / "extra.txt").write_text("source")
        self.assertEqual(
            2,
            self.install_source(
                "reinstall", "--target", str(self.target), "define-change"
            ),
        )
        self.assertEqual("local", (package / "extra.txt").read_text())

    def test_reinstall_fault_restores_old_package(self) -> None:
        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        original_replace = os.replace

        def fail_stage_replace(
            source: str | os.PathLike[str], destination: str | os.PathLike[str]
        ) -> None:
            if (
                Path(destination).resolve() == (self.target / "define-change").resolve()
                and ".preflight-stage-" in Path(source).name
            ):
                raise OSError("injected replacement failure")
            original_replace(source, destination)

        with (
            patch.object(deploy_mod, "SOURCE_ROOT", self.source),
            patch.object(os, "replace", side_effect=fail_stage_replace),
        ):
            self.assertEqual(
                2,
                deploy_mod.main(
                    ["reinstall", "--target", str(self.target), "define-change"]
                ),
            )
        self.assertTrue((self.target / "define-change" / "SKILL.md").is_file())

    def test_rejects_parent_links_malformed_receipts_and_ancestor_collisions(
        self,
    ) -> None:
        actual = self.base / "actual"
        actual.mkdir()
        linked = self.base / "linked"
        linked.symlink_to(actual, target_is_directory=True)
        self.assertEqual(
            2,
            self.install_source(
                "install", "--target", str(linked / "skills"), "define-change"
            ),
        )
        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        package = self.target / "define-change"
        receipt = package / ".preflight-owner.json"
        payload = json.loads(receipt.read_text())
        original_payload = dict(payload)
        payload["managed_files"] = [{}]
        receipt.write_text(json.dumps(payload))
        self.assertEqual(
            2,
            self.install_source(
                "reinstall", "--target", str(self.target), "define-change"
            ),
        )
        receipt.write_text(json.dumps(original_payload))
        (package / "new").mkdir()
        (package / "new" / "keep").write_bytes(b"KEEP")
        (self.source / "skills" / "define-change" / "new").write_text("managed")
        self.assertEqual(
            2,
            self.install_source(
                "reinstall", "--target", str(self.target), "define-change"
            ),
        )
        self.assertEqual(b"KEEP", (package / "new" / "keep").read_bytes())

    def test_refuses_symlink_and_source_overlap_without_mutation(self) -> None:
        outside = self.base / "outside"
        outside.mkdir()
        self.target.parent.mkdir(parents=True)
        self.target.parent.chmod(0o755)
        (self.target.parent / "skills").symlink_to(outside, target_is_directory=True)
        self.assertEqual(
            2,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        self.target.unlink()
        self.assertEqual(
            2,
            self.install_source(
                "install", "--target", str(self.source / "skills"), "design-solution"
            ),
        )

    def test_real_cli_rejects_unknown_and_duplicate_selection(self) -> None:
        result = self.run_cli("install", "--target", str(self.target), "nope")
        self.assertNotEqual(0, result.returncode)
        result = self.run_cli(
            "install", "--target", str(self.target), "design-solution"
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("installed design-solution", result.stdout)
        old = deploy_mod.SOURCE_ROOT
        deploy_mod.SOURCE_ROOT = self.source
        try:
            self.assertEqual(
                2,
                deploy_mod.main(
                    [
                        "install",
                        "--target",
                        str(self.target),
                        "define-change",
                        "define-change",
                    ]
                ),
            )
        finally:
            deploy_mod.SOURCE_ROOT = old

    def test_unknown_file_survives_incoming_directory_refusal(self) -> None:
        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        local = self.target / "define-change" / "local"
        local.write_bytes(b"KEEP")
        incoming = self.source / "skills" / "define-change" / "local"
        incoming.mkdir()
        (incoming / "content.md").write_text("new")
        self.assertEqual(
            2,
            self.install_source(
                "reinstall", "--target", str(self.target), "define-change"
            ),
        )
        self.assertEqual(b"KEEP", local.read_bytes())

    def test_malformed_receipts_are_refused_without_changing_package(self) -> None:
        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        package = self.target / "define-change"
        receipt = package / ".preflight-owner.json"
        original = json.loads(receipt.read_text())
        invalid: Sequence[object]
        for invalid in (
            [{}],
            [[]],
            ["../escape"],
            ["references"],
            ["./SKILL.md"],
            ["SKILL.md", "SKILL.md"],
        ):
            with self.subTest(managed=invalid):
                receipt.write_text(json.dumps({**original, "managed_files": invalid}))
                self.assertEqual(
                    2,
                    self.install_source(
                        "reinstall", "--target", str(self.target), "define-change"
                    ),
                )
                self.assertTrue((package / "SKILL.md").is_file())
        receipt.write_bytes(b"\xff")
        self.assertEqual(
            2,
            self.install_source(
                "uninstall", "--target", str(self.target), "define-change"
            ),
        )
        self.assertTrue(package.is_dir())

    def test_existing_lock_refuses_changes_and_is_not_removed(self) -> None:
        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        lock = self.target.parent / ".preflight.lock"
        lock.write_text("external owner")
        self.assertEqual(
            2,
            self.install_source(
                "uninstall", "--target", str(self.target), "define-change"
            ),
        )
        self.assertEqual("external owner", lock.read_text())
        self.assertTrue((self.target / "define-change").is_dir())

    def test_all_prechecks_do_not_partly_install_on_selection_error(self) -> None:
        existing = self.target / "design-solution"
        existing.mkdir(parents=True)
        (existing / "unowned.txt").write_text("not ours")
        self.assertEqual(
            2, self.install_source("install", "--target", str(self.target), "--all")
        )
        self.assertFalse((self.target / "define-change").exists())
        self.assertEqual("not ours", (existing / "unowned.txt").read_text())

    def test_refuses_writable_or_foreign_sibling_directories_and_shared_parent(
        self,
    ) -> None:
        for mode in (0o775, 0o777, 0o1777):
            with (
                self.subTest(shared_parent_mode=oct(mode)),
                patch.object(
                    skill_install, "is_user_private_group", return_value=False
                ),
            ):
                shared_parent = self.base / f"shared-{mode:o}"
                shared_parent.mkdir()
                shared_parent.chmod(mode)
                err = io.StringIO()
                with (
                    patch.object(deploy_mod, "SOURCE_ROOT", self.source),
                    redirect_stderr(err),
                ):
                    code = deploy_mod.main(
                        [
                            "install",
                            "--target",
                            str(shared_parent / "skills"),
                            "define-change",
                        ]
                    )
                self.assertEqual(2, code)
                self.assertIn("target parent", err.getvalue())
                self.assertFalse((shared_parent / "skills").exists())
                self.assertFalse((shared_parent / ".preflight.lock").exists())

        upg_parent = self.base / "upg-parent"
        upg_parent.mkdir()
        upg_parent.chmod(0o775)
        with (
            self.subTest(case="user_private_group_parent_allowed"),
            patch.object(deploy_mod, "SOURCE_ROOT", self.source),
            patch.object(skill_install, "is_user_private_group", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(
                0,
                deploy_mod.main(
                    ["install", "--target", str(upg_parent / "skills"), "define-change"]
                ),
            )

        foreign_parent = self.base / "foreign"
        foreign_parent.mkdir(mode=0o700)
        with (
            self.subTest(case="foreign_parent"),
            patch.object(os, "getuid", return_value=os.getuid() + 1),
        ):
            self.assertEqual(
                2,
                self.install_source(
                    "install",
                    "--target",
                    str(foreign_parent / "skills"),
                    "define-change",
                ),
            )
            self.assertFalse((foreign_parent / "skills").exists())

        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        sibling = self.target.parent / ".preflight-staging"
        sibling.mkdir(exist_ok=True)
        for mode in (0o775, 0o777):
            with (
                self.subTest(mode=oct(mode)),
                patch.object(deploy_mod, "SOURCE_ROOT", self.source),
                patch.object(skill_install, "is_user_private_group", return_value=True),
            ):
                sibling.chmod(mode)
                err = io.StringIO()
                with redirect_stderr(err):
                    code = deploy_mod.main(
                        [
                            "reinstall",
                            "--target",
                            str(self.target),
                            "define-change",
                        ]
                    )
                self.assertEqual(2, code)
                self.assertIn("staging", err.getvalue())
        sibling.chmod(0o700)

    def test_created_sibling_directories_have_private_mode(self) -> None:
        self.assertEqual(
            0,
            self.install_source(
                "install", "--target", str(self.target), "define-change"
            ),
        )
        self.assertEqual(
            0,
            self.install_source(
                "reinstall", "--target", str(self.target), "define-change"
            ),
        )
        sibling = self.target.parent / ".preflight-staging"
        self.assertEqual(0o700, sibling.stat().st_mode & 0o777)

    def test_relative_dot_and_traversal_targets_and_repo_checks(self) -> None:
        dot_parent = self.base / "dot-wrap"
        dot_root = dot_parent / "skills"
        dot_root.mkdir(parents=True)
        prev = Path.cwd()
        os.chdir(dot_root)
        try:
            self.assertEqual(
                0, self.install_source("install", "--target", ".", "define-change")
            )
        finally:
            os.chdir(prev)
        self.assertTrue((dot_root / "define-change" / "SKILL.md").is_file())
        self.assertFalse((dot_root / ".preflight-staging").exists())
        self.assertTrue((dot_parent / ".preflight-staging").is_dir())

        sym_wrap = self.base / "sym-wrap"
        sym_real = self.base / "sym-real"
        sym_wrap.mkdir()
        sym_real.mkdir()
        (sym_wrap / "sym").symlink_to(sym_real, target_is_directory=True)
        os.chdir(sym_wrap)
        try:
            self.assertEqual(
                2,
                self.install_source(
                    "install", "--target", "sym/skills", "define-change"
                ),
            )
            self.assertEqual(
                2,
                self.install_source(
                    "install", "--target", "sym/../other/skills", "define-change"
                ),
            )
        finally:
            os.chdir(prev)
        self.assertFalse((sym_real / "skills").exists())
        self.assertFalse((self.base / "other").exists())

        self.home.mkdir(parents=True)
        os.chdir(self.home)
        try:
            self.assertEqual(
                0,
                self.install_source(
                    "install", "--target", ".agents/skills", "define-change"
                ),
            )
        finally:
            os.chdir(prev)
        self.assertTrue((self.home / ".agents/skills/define-change").is_symlink())

        not_repo = self.base / "not-a-repo"
        not_repo.mkdir()
        self.assertEqual(
            2, self.install_source("install", "--repo", str(not_repo), "define-change")
        )
        self.assertFalse((not_repo / ".agents").exists())


if __name__ == "__main__":
    unittest.main()
