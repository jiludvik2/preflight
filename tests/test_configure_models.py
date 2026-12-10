"""Configuration behavior through disposable temporary files."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))
import configure_models as configure  # noqa: E402
from resolve_model import _as_dict  # noqa: E402


def _as_list(val: object) -> list[dict[str, object]]:
    assert isinstance(val, list)
    return [_as_dict(x, "item") for x in val]


def _as_strs(val: object) -> list[str]:
    assert isinstance(val, list)
    return [str(x) for x in val]


class ConfigurationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.repo = self.root / "project"
        self.repo.mkdir()
        self.user = self.root / "user/model-roles.yaml"
        self.target = self.repo / ".preflight/model-roles.yaml"
        self.defaults = self.root / "defaults.yaml"
        shutil.copyfile(ROOT / "config/model-roles.default.yaml", self.defaults)
        self.catalog = self.root / "catalog.json"
        self.models_list: list[dict[str, object]] = [
            {"selector": model, "supported_reasoning_efforts": ["medium", "high"]}
            for model in ("gpt-6.1-sol", "gpt-6-astra", "available")
        ]
        self.catalog_data: dict[str, object] = {
            "version": 1,
            "runtime": "codex",
            "observed_at": "2026-11-20T12:00:00Z",
            "provenance": "user-confirmed",
            "models": self.models_list,
        }
        self.save_catalog()

    def save_catalog(self) -> None:
        self.catalog.write_text(json.dumps(self.catalog_data))

    def _run(
        self,
        models: dict[str, str] | None = None,
        efforts: dict[str, str] | None = None,
        *,
        scope: str = "project",
        dry_run: bool = False,
        target: Path | None = None,
    ) -> dict[str, object]:
        return configure.run_configure(
            configure.ConfigureRequest(
                catalog_path=self.catalog,
                repo=self.repo,
                scope=scope,
                models=models or {},
                efforts=efforts or {},
                user_config=self.user,
                defaults=self.defaults,
                target=target,
                dry_run=dry_run,
            )
        )

    def config(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def cli(
        self, *arguments: str | Path, script: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(script or ROOT / "shared/configure_models.py"),
                *map(str, arguments),
            ],
            text=True,
            capture_output=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_dry_run_is_read_only_and_enumerates_every_assignment(self) -> None:
        before = self.defaults.read_bytes()
        result = self._run(
            {"standard": "available", "judgment": "available"}, dry_run=True
        )
        self.assertFalse(self.target.parent.exists())
        self.assertFalse(self.user.parent.exists())
        self.assertEqual(before, self.defaults.read_bytes())
        rows = _as_list(result["assignments"])
        self.assertEqual(52, len(rows))
        self.assertTrue(all("profile" not in a for a in rows))
        self.assertEqual(
            {None, "routine", "complex", "high-risk"},
            {a["complexity"] for a in rows},
        )
        self.assertEqual({"available"}, {a["model"] for a in rows})

    def test_new_project_inherits_user_customization(self) -> None:
        self.config(
            self.user,
            "version: 2\ndefaults:\n  reasoning_effort: high\n"
            "workflows:\n  domain:\n    roles:\n      author:\n        reasoning_effort: medium\n",
        )
        self._run({"standard": "available"})
        result = configure.read_yaml(self.target)
        defs = _as_dict(result["defaults"], "defaults")
        self.assertEqual("high", defs["reasoning_effort"])
        wfs = _as_dict(result["workflows"], "workflows")
        dom = _as_dict(wfs["domain"], "domain")
        roles = _as_dict(dom["roles"], "roles")
        author = _as_dict(roles["author"], "author")
        self.assertEqual("medium", author["reasoning_effort"])

    def test_project_override_does_not_merge_user_override(self) -> None:
        self.config(self.user, "version: 2\nmodels: {standard: unavailable}\n")
        self.config(self.target, "version: 2\n")
        self.assertTrue(_as_list(self._run(dry_run=True)["assignments"]))

    def test_user_dry_run_discloses_project_shadow(self) -> None:
        self.config(self.target, "version: 2\n")
        result = self._run(scope="user")
        self.assertTrue(any("shadows" in w for w in _as_strs(result["warnings"])))
        self.assertTrue(self.user.is_file())
        self.assertEqual("version: 2\n", self.target.read_text())

    def test_existing_file_backup_is_exact_and_update_preserves_mode(self) -> None:
        original = b"# custom comment\nversion: 2\n"
        self.target.parent.mkdir()
        self.target.write_bytes(original)
        self.target.chmod(0o640)
        result = self._run({"standard": "available"})
        self.assertTrue(any("normalizes" in w for w in _as_strs(result["warnings"])))
        backup = result["backup"]
        assert isinstance(backup, str)
        self.assertEqual(original, Path(backup).read_bytes())
        self.assertEqual(0o640, self.target.stat().st_mode & 0o777)
        models = _as_dict(configure.read_yaml(self.target)["models"], "models")
        self.assertEqual("available", models["standard"])
        self.assertFalse(self.target.with_name(self.target.name + ".lock").exists())

    def test_noop_preserves_exact_bytes_and_creates_no_backup(self) -> None:
        original = "# retain comments\nversion: 2\nmodels: {standard: available}\n"
        self.config(self.target, original)
        result = self._run({"standard": "available"})
        self.assertEqual("unchanged", result["status"])
        self.assertEqual(original, self.target.read_text())
        self.assertEqual([self.target], list(self.target.parent.iterdir()))

    def test_missing_model_and_effort_capability_are_refused(self) -> None:
        with self.assertRaisesRegex(configure.ConfigError, "absent"):
            self._run({"standard": "unknown"}, dry_run=True)
        self.models_list[0]["supported_reasoning_efforts"] = ["high"]
        self.save_catalog()
        with self.assertRaisesRegex(
            configure.ConfigError, "does not support effort 'medium'"
        ):
            self._run(dry_run=True)
        self.models_list[0].pop("supported_reasoning_efforts")
        self.save_catalog()
        with self.assertRaisesRegex(configure.ConfigError, "explicit supported"):
            self._run(dry_run=True)

    def test_empty_effort_capability_never_implies_support(self) -> None:
        self.models_list[0]["supported_reasoning_efforts"] = []
        self.save_catalog()
        with self.assertRaisesRegex(configure.ConfigError, "does not support"):
            self._run(dry_run=True)

    def test_catalog_requires_a_valid_timezone_aware_rfc3339_timestamp(self) -> None:
        for timestamp in (
            "not-a-date",
            "2026-11-20T12:00:00",
            "2026-11-31T12:00:00Z",
            "2026-11-20 12:00:00+00:00",
            "2026-11-20T12:00:00+01:99",
        ):
            with self.subTest(timestamp=timestamp):
                self.catalog_data["observed_at"] = timestamp
                self.save_catalog()
                with self.assertRaisesRegex(configure.ConfigError, "RFC3339"):
                    self._run(dry_run=True)
        for timestamp in ("2000-01-01T12:00:00Z", "2026-11-20T12:00:00.123456+05:30"):
            with self.subTest(timestamp=timestamp):
                self.catalog_data["observed_at"] = timestamp
                self.save_catalog()
                self.assertTrue(_as_list(self._run(dry_run=True)["assignments"]))

    def test_defaults_and_catalog_cannot_be_configuration_targets(self) -> None:
        for target in (self.defaults, self.catalog):
            with (
                self.subTest(target=target),
                self.assertRaisesRegex(configure.ConfigError, "separate"),
            ):
                self._run(target=target, dry_run=True)

    def test_unspecified_complexity_and_removed_profiles_fail_closed(self) -> None:
        self.config(
            self.target,
            "version: 2\nworkflows:\n  domain:\n    roles:\n      author:\n        reasoning_effort: ultra\n",
        )
        with self.assertRaisesRegex(configure.ConfigError, "does not support"):
            self._run(dry_run=True)
        for legacy in ("version: 2\nprofile: baseline\n", "version: 2\nprofiles: {}\n"):
            with self.subTest(legacy=legacy):
                self.config(self.target, legacy)
                with self.assertRaises(configure.ConfigError):
                    self._run(dry_run=True)

    def test_explicit_effort_leaf_edit_and_unknown_alias_path(self) -> None:
        result = self._run(
            efforts={"workflows.domain.roles.author.reasoning_effort": "medium"},
            dry_run=True,
        )
        selected = [
            a
            for a in _as_list(result["assignments"])
            if a["workflow"] == "domain"
            and a["role"] == "author"
            and a["complexity"] is None
        ]
        self.assertEqual(1, len(selected))
        self.assertEqual("medium", selected[0]["reasoning_effort"])
        with self.assertRaisesRegex(configure.ConfigError, "unknown model alias"):
            self._run({"typo": "available"}, dry_run=True)
        with self.assertRaisesRegex(configure.ConfigError, "unsupported"):
            self._run(
                efforts={"workflows.domain.roles.typo.reasoning_effort": "medium"},
                dry_run=True,
            )

    def test_claude_confirmed_literal_aliases_are_not_expanded(self) -> None:
        self.catalog_data.update(runtime="claude-code", provenance="user-confirmed")
        self.catalog_data["models"] = [
            {"selector": "sonnet", "supported_reasoning_efforts": ["medium", "high"]}
        ]
        self.save_catalog()
        result = self._run({"standard": "sonnet", "judgment": "sonnet"}, dry_run=True)
        self.assertEqual(
            {"sonnet"}, {a["model"] for a in _as_list(result["assignments"])}
        )
        self.catalog_data["provenance"] = "codex-app-server"
        self.save_catalog()
        with self.assertRaisesRegex(configure.ConfigError, "user-confirmed"):
            self._run(dry_run=True)

    def test_symlink_file_ancestor_and_nonregular_targets_are_refused(self) -> None:
        self.target.parent.mkdir()
        self.target.symlink_to(self.user)
        with self.assertRaisesRegex(configure.ConfigError, "symlinks"):
            self._run(dry_run=True)
        self.target.unlink()
        self.target.mkdir()
        with self.assertRaisesRegex(configure.ConfigError, "regular"):
            self._run(dry_run=True)
        self.target.rmdir()
        self.target.parent.rmdir()
        self.user.parent.mkdir()
        self.target.parent.symlink_to(self.user.parent, target_is_directory=True)
        with self.assertRaisesRegex(configure.ConfigError, "symlinks"):
            self._run(dry_run=True)

    def test_actual_macos_tmp_alias_supports_dry_run_and_write(self) -> None:
        alias, destination = Path("/tmp"), Path("/private/tmp")
        if not alias.is_symlink() or alias.resolve() != destination:
            self.skipTest("verified macOS /tmp system alias is unavailable")
        with tempfile.TemporaryDirectory(dir=destination) as temporary:
            physical = Path(temporary).resolve()
            project = alias / physical.relative_to(destination) / "project"
            project.mkdir()
            common: list[str | Path] = [
                "--catalog",
                self.catalog,
                "--repo",
                project,
                "--scope",
                "project",
                "--user-config",
                self.user,
                "--defaults",
                self.defaults,
            ]
            dry = self.cli(*common, "--dry-run")
            self.assertEqual(0, dry.returncode, dry.stderr)
            self.assertEqual(str(project), json.loads(dry.stdout)["repo"])
            written = self.cli(*common, "--json")
            self.assertEqual(0, written.returncode, written.stderr)
            self.assertEqual("written", json.loads(written.stdout)["status"])
            self.assertEqual(
                {"version": 2},
                configure.read_yaml(project / ".preflight/model-roles.yaml"),
            )

    def test_actual_macos_var_alias_passes_read_only_path_guard(self) -> None:
        alias, destination = Path("/var"), Path("/private/var")
        if not alias.is_symlink() or alias.resolve() != destination:
            self.skipTest("verified macOS /var system alias is unavailable")
        control = alias / "tmp" / self.root.name / "model-roles.yaml"
        try:
            self.assertFalse(control.parent.exists())
            self.assertIsNone(configure.read_regular_bytes(control))
            self.assertFalse(control.parent.exists())
        except PermissionError:
            self.skipTest("sandbox denies access to /var/tmp")

    def test_writer_lock_refuses_update_without_overwriting(self) -> None:
        self.config(self.target, "version: 2\n")
        lock = self.target.with_name(self.target.name + ".lock")
        lock.write_text("another writer")
        with self.assertRaisesRegex(configure.ConfigError, "lock exists"):
            self._run({"standard": "available"})
        self.assertEqual("version: 2\n", self.target.read_text())
        self.assertEqual("another writer", lock.read_text())

    def test_cli_dry_run_write_and_resolve(self) -> None:
        base_args = (
            "--catalog",
            self.catalog,
            "--repo",
            self.repo,
            "--scope",
            "project",
            "--model",
            "standard=available",
            "--user-config",
            self.user,
            "--defaults",
            self.defaults,
        )
        dry = self.cli(*base_args, "--dry-run")
        self.assertEqual(0, dry.returncode, dry.stderr)
        self.assertFalse(self.target.exists())
        write_res = self.cli(*base_args, "--json")
        self.assertEqual(0, write_res.returncode, write_res.stderr)
        self.assertEqual("written", json.loads(write_res.stdout)["status"])
        resolved = self.cli(
            "--workflow",
            "requirements",
            "--role",
            "author",
            "--repo",
            self.repo,
            "--defaults",
            self.defaults,
            script=ROOT / "shared/resolve_model.py",
        )
        self.assertEqual(0, resolved.returncode, resolved.stderr)
        self.assertEqual("available", json.loads(resolved.stdout)["model"])

    def test_cli_applies_multiple_models_and_efforts_deterministically(self) -> None:
        res = self.cli(
            "--catalog",
            self.catalog,
            "--repo",
            self.repo,
            "--scope",
            "project",
            "--model",
            "standard=available",
            "--model",
            "judgment=available",
            "--effort",
            "workflows.requirements.roles.reviewer.reasoning_effort=medium",
            "--effort",
            "workflows.requirements.roles.author.reasoning_effort=high",
            "--user-config",
            self.user,
            "--defaults",
            self.defaults,
            "--json",
        )
        self.assertEqual(0, res.returncode, res.stderr)
        config = configure.read_yaml(self.target)
        self.assertEqual(
            {"standard": "available", "judgment": "available"}, config["models"]
        )
        wfs = _as_dict(config["workflows"], "workflows")
        req = _as_dict(wfs["requirements"], "requirements")
        roles = _as_dict(req["roles"], "roles")
        self.assertEqual(
            "high", _as_dict(roles["author"], "author")["reasoning_effort"]
        )
        self.assertEqual(
            "medium", _as_dict(roles["reviewer"], "reviewer")["reasoning_effort"]
        )

    def test_installed_sibling_defaults_and_helper_are_self_contained(self) -> None:
        installed = self.root / "installed"
        installed.mkdir()
        for name in ("configure_models.py", "resolve_model.py", "_preflight_io.py"):
            shutil.copyfile(ROOT / "shared" / name, installed / name)
        shutil.copyfile(self.defaults, installed / "model-roles.default.yaml")
        result = self.cli(
            "--catalog",
            self.catalog,
            "--repo",
            self.repo,
            "--scope",
            "project",
            "--user-config",
            self.user,
            "--dry-run",
            script=installed / "configure_models.py",
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(
            str(installed / "model-roles.default.yaml"),
            json.loads(result.stdout)["defaults_path"],
        )

    def test_antigravity_tier_catalog_warns_and_checks_provenance(self) -> None:
        self.catalog_data.update(runtime="antigravity", provenance="user-confirmed")
        self.catalog_data["models"] = [
            {"selector": "inherit", "reasoning_effort_unsupported": True},
            {
                "selector": "pro",
                "reasoning_effort_unsupported": True,
                "supported_reasoning_efforts": [],
            },
        ]
        self.save_catalog()
        written = self._run({"standard": "inherit", "judgment": "pro"})
        self.assertEqual("antigravity", written["runtime"])
        self.assertEqual("written", written["status"])
        self.assertEqual(
            {"inherit", "pro"}, {a["model"] for a in _as_list(written["assignments"])}
        )
        self.assertIn(
            "Runtime antigravity does not accept reasoning_effort; dispatch omits reasoning_effort and applies only the model selector.",
            _as_strs(written["warnings"]),
        )
        self.assertEqual(
            {"standard": "inherit", "judgment": "pro"},
            configure.read_yaml(self.target)["models"],
        )
        self.catalog_data["provenance"] = "codex-app-server"
        self.save_catalog()
        with self.assertRaisesRegex(configure.ConfigError, "user-confirmed"):
            self._run({"standard": "inherit", "judgment": "pro"}, dry_run=True)

    def test_antigravity_empty_efforts_without_unsupported_flag_fails_closed(
        self,
    ) -> None:
        self.catalog_data.update(runtime="antigravity", provenance="user-confirmed")
        self.catalog_data["models"] = [
            {"selector": "inherit", "supported_reasoning_efforts": []},
            {"selector": "pro", "supported_reasoning_efforts": []},
        ]
        self.save_catalog()
        with self.assertRaisesRegex(configure.ConfigError, "does not support"):
            self._run({"standard": "inherit", "judgment": "pro"}, dry_run=True)

    def test_antigravity_reasoning_effort_unsupported_validation_errors(self) -> None:
        self.catalog_data.update(runtime="antigravity", provenance="user-confirmed")
        for invalid in (
            {
                "selector": "inherit",
                "reasoning_effort_unsupported": True,
                "supported_reasoning_efforts": ["high"],
            },
            {
                "selector": "inherit",
                "reasoning_effort_unsupported": True,
                "supported_reasoning_efforts": "high",
            },
            {
                "selector": "inherit",
                "reasoning_effort_unsupported": True,
                "supported_reasoning_efforts": None,
            },
        ):
            with self.subTest(invalid=invalid):
                self.catalog_data["models"] = [invalid]
                self.save_catalog()
                with self.assertRaisesRegex(configure.ConfigError, "cannot combine"):
                    self._run(
                        {"standard": "inherit", "judgment": "inherit"}, dry_run=True
                    )
        for runtime in ("codex", "claude-code"):
            with self.subTest(runtime=runtime):
                self.catalog_data.update(runtime=runtime, provenance="user-confirmed")
                self.catalog_data["models"] = [
                    {"selector": "inherit", "reasoning_effort_unsupported": True}
                ]
                self.save_catalog()
                with self.assertRaisesRegex(configure.ConfigError, "tier-only"):
                    self._run(
                        {"standard": "inherit", "judgment": "inherit"}, dry_run=True
                    )


if __name__ == "__main__":
    unittest.main()
