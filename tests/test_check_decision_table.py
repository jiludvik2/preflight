from collections.abc import Callable
import functools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "shared" / "check_decision_table.py"

sys.path.insert(0, str(ROOT / "shared"))
import check_decision_table  # noqa: E402

_Z3_AVAILABLE = shutil.which("z3") is not None
_Z3_SKIP_REASON = "z3 executable not found on PATH"


def _ensure_z3_available() -> None:
    if shutil.which("z3") is None:
        raise AssertionError(
            "z3 executable is required on PATH when CI or PREFLIGHT_REQUIRE_Z3 is set"
        )


def _require_z3(
    test_func: Callable[["CheckDecisionTableCliTests"], None],
) -> Callable[["CheckDecisionTableCliTests"], None]:
    if not (os.environ.get("CI") or os.environ.get("PREFLIGHT_REQUIRE_Z3")):
        return unittest.skipUnless(_Z3_AVAILABLE, _Z3_SKIP_REASON)(test_func)

    @functools.wraps(test_func)
    def wrapper(self: "CheckDecisionTableCliTests") -> None:
        _ensure_z3_available()
        test_func(self)

    return wrapper


class CheckDecisionTableCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, rel_path: str, content: str) -> Path:
        target = self.root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def run_cli(
        self,
        *args: str | Path,
        stdin_text: str | None = None,
        env: dict[str, str] | None = None,
        script: Path = SCRIPT,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), *(str(arg) for arg in args)],
            input=stdin_text,
            capture_output=True,
            text=True,
            env=env,
        )

    @_require_z3
    def test_clean_unique_first_and_all_tables_pass(self) -> None:
        unique_doc = self.write(
            "unique.md",
            """
<!-- decision-table: hit_policy=unique; inputs=member:bool,item:enum(ordinary,restricted),age:int(0..120); outputs=discount -->

| member | item | age | discount |
| --- | --- | --- | --- |
| true | ordinary | 0..64 | 10 |
| true | ordinary | >= 65 | 20 |
| true | restricted | * | 0 |
| false | * | * | 0 |
""",
        )
        res_unique = self.run_cli("--json", unique_doc)
        self.assertEqual(
            0, res_unique.returncode, res_unique.stdout + res_unique.stderr
        )
        payload_unique = json.loads(res_unique.stdout)
        self.assertIs(payload_unique["ok"], True)
        self.assertEqual("verified", payload_unique["status"])
        self.assertEqual([], payload_unique["findings"])
        self.assertEqual(1, len(payload_unique["tables"]))
        self.assertEqual("unique", payload_unique["tables"][0]["hit_policy"])

        first_doc = self.write(
            "first.md",
            """
<!-- decision-table: hit_policy=first, inputs=tier:enum(gold,silver,bronze), spend:int(0..10000), outputs=perk -->

| tier | spend | perk |
| --- | --- | --- |
| gold | >= 500 | vip |
| gold | * | priority |
| silver | >= 1000 | priority |
| * | * | standard |
""",
        )
        res_first = self.run_cli(first_doc)
        self.assertEqual(0, res_first.returncode, res_first.stdout + res_first.stderr)
        self.assertIn("PASS", res_first.stdout)

        all_doc = self.write(
            "all.md",
            """
<!-- decision-table: hit_policy=all; inputs=role:enum(admin,staff,guest),mfa:bool; outputs=policy -->

| role | mfa | policy |
| --- | --- | --- |
| admin | true | allow |
| * | true | allow |
| != admin | false | deny |
| admin | false | deny |
""",
        )
        res_all = self.run_cli("--json", all_doc)
        self.assertEqual(0, res_all.returncode, res_all.stdout + res_all.stderr)
        payload_all = json.loads(res_all.stdout)
        self.assertIs(payload_all["ok"], True)
        self.assertEqual([], payload_all["findings"])

    @_require_z3
    def test_unique_overlap_and_gap_emit_concrete_witnesses(self) -> None:
        overlap_doc = self.write(
            "overlap.md",
            """
<!-- decision-table: hit_policy=unique; inputs=member:bool,age:int(0..120); outputs=discount -->

| member | age | discount |
| --- | --- | --- |
| true | >= 18 and < 65 | 10 |
| true | >= 60 | 20 |
| false | * | 0 |
""",
        )
        res_overlap = self.run_cli("--json", overlap_doc)
        self.assertEqual(1, res_overlap.returncode)
        payload = json.loads(res_overlap.stdout)
        self.assertIs(payload["ok"], False)
        self.assertEqual("failed", payload["status"])
        codes = [f["code"] for f in payload["findings"]]
        self.assertIn("overlap", codes)
        self.assertIn("gap", codes)

        overlap_finding = next(f for f in payload["findings"] if f["code"] == "overlap")
        self.assertIn("conflicting outputs", overlap_finding["message"])
        witness = overlap_finding["witness"]
        self.assertEqual("true", witness["member"])
        age = int(witness["age"])
        self.assertGreaterEqual(age, 60)
        self.assertLess(age, 65)

        gap_finding = next(f for f in payload["findings"] if f["code"] == "gap")
        gap_witness = gap_finding["witness"]
        self.assertEqual("true", gap_witness["member"])
        self.assertGreaterEqual(int(gap_witness["age"]), 0)
        self.assertLess(int(gap_witness["age"]), 18)

        same_out_doc = self.write(
            "overlap_same_output.md",
            """
<!-- decision-table: inputs=flag:bool,code:enum(a,b) -->

| flag | code | result |
| --- | --- | --- |
| true | a | ok |
| * | a | ok |
| false | b | deny |
| true | b | deny |
""",
        )
        res_same = self.run_cli("--json", same_out_doc)
        self.assertEqual(1, res_same.returncode)
        same_payload = json.loads(res_same.stdout)
        self.assertEqual(["overlap"], [f["code"] for f in same_payload["findings"]])
        self.assertIn("matching outputs", same_payload["findings"][0]["message"])
        self.assertEqual(
            {"flag": "true", "code": "a"}, same_payload["findings"][0]["witness"]
        )

    @_require_z3
    def test_kleene_tri_domain_catches_missing_unknown_and_respects_neq(self) -> None:
        missing_unknown = self.write(
            "tri_gap.md",
            """
| verified | allow |
| --- | --- |
| true | yes |
| false | no |
""",
        )
        res_bool = self.run_cli("--json", missing_unknown)
        self.assertEqual(0, res_bool.returncode, res_bool.stdout + res_bool.stderr)
        self.assertEqual(
            "bool", json.loads(res_bool.stdout)["tables"][0]["inputs"][0]["domain"]
        )

        res_tri = self.run_cli("--json", "--inputs", "verified:tri", missing_unknown)
        self.assertEqual(1, res_tri.returncode)
        tri_payload = json.loads(res_tri.stdout)
        self.assertEqual(["gap"], [f["code"] for f in tri_payload["findings"]])
        self.assertEqual({"verified": "unknown"}, tri_payload["findings"][0]["witness"])

        inferred_tri_gap = self.write(
            "tri_inferred_gap.md",
            """
| verified | allow |
| --- | --- |
| true | yes |
| ? | review |
""",
        )
        res_inf = self.run_cli("--json", inferred_tri_gap)
        self.assertEqual(1, res_inf.returncode)
        inf_payload = json.loads(res_inf.stdout)
        self.assertEqual("tri", inf_payload["tables"][0]["inputs"][0]["domain"])
        self.assertEqual({"verified": "false"}, inf_payload["findings"][0]["witness"])

        tri_neq_clean = self.write(
            "tri_neq.md",
            """
| verified | allow |
| --- | --- |
| true | yes |
| != true | no |
""",
        )
        res_neq = self.run_cli("--json", "--inputs", "verified:tri", tri_neq_clean)
        self.assertEqual(0, res_neq.returncode, res_neq.stdout + res_neq.stderr)

    @_require_z3
    def test_first_hit_policy_catches_shadowed_row_while_allowing_fallback(
        self,
    ) -> None:
        shadowed = self.write(
            "first_shadowed.md",
            """
<!-- decision-table: hit_policy=first; inputs=member:bool,age:int(0..120); outputs=rate -->

| member | age | rate |
| --- | --- | --- |
| true | * | 15 |
| true | >= 65 | 25 |
| false | * | 0 |
""",
        )
        res = self.run_cli("--json", shadowed)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        self.assertEqual(["shadowed_row"], [f["code"] for f in payload["findings"]])
        self.assertEqual(7, payload["findings"][0]["line"])

        ordered = self.write(
            "first_ordered.md",
            """
<!-- decision-table: hit_policy=first; inputs=member:bool,age:int(0..120); outputs=rate -->

| member | age | rate |
| --- | --- | --- |
| true | >= 65 | 25 |
| true | * | 15 |
| * | * | 0 |
""",
        )
        res_ok = self.run_cli("--json", ordered)
        self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)

    @_require_z3
    def test_all_hit_policy_catches_conflicting_overlap_and_checks_multi_output(
        self,
    ) -> None:
        doc = self.write(
            "all_conflict.md",
            """
| plan | seats || action | notify |
| --- | --- || --- | --- |
| {pro, enterprise} | >= 10 || allow | admin |
| pro | >= 5 and < 20 || block | user |
| * | < 10 || review | none |
| enterprise | >= 10 || allow | admin |
""",
        )
        res = self.run_cli("--json", "--hit-policy", "all", doc)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        codes = [f["code"] for f in payload["findings"]]
        self.assertIn("conflicting_overlap", codes)
        conflict = next(
            f for f in payload["findings"] if f["code"] == "conflicting_overlap"
        )
        self.assertEqual("pro", conflict["witness"]["plan"])
        seats = int(conflict["witness"]["seats"])
        self.assertGreaterEqual(seats, 10)
        self.assertLess(seats, 20)

    @_require_z3
    def test_contradictory_row_premise_emits_row_unsat(self) -> None:
        doc = self.write(
            "unsat_row.md",
            """
<!-- decision-table: hit_policy=first; inputs=score:int(0..100); outputs=grade -->

| score | grade |
| --- | --- |
| > 10 and < 5 | invalid |
| >= 0 | valid |
""",
        )
        res = self.run_cli("--json", doc)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        self.assertEqual(["row_unsat"], [f["code"] for f in payload["findings"]])
        self.assertEqual(6, payload["findings"][0]["line"])

    @_require_z3
    def test_large_thresholds_and_negative_integer_witnesses(self) -> None:
        large_clean = self.write(
            "large_clean.md",
            """
<!-- decision-table: hit_policy=unique; inputs=income:int(0..100000); outputs=bracket -->

| income | bracket |
| --- | --- |
| < 10000 | low |
| >= 10000 and < 50000 | mid |
| >= 50000 | high |
""",
        )
        res_large = self.run_cli("--json", large_clean)
        self.assertEqual(0, res_large.returncode, res_large.stdout + res_large.stderr)

        neg_gap = self.write(
            "negative_gap.md",
            """
<!-- decision-table: hit_policy=unique; inputs=temp:int(-50..50); outputs=state -->

| temp | state |
| --- | --- |
| >= 0 | non_negative |
| -50..-10 | extreme_cold |
""",
        )
        res_neg = self.run_cli("--json", neg_gap)
        self.assertEqual(1, res_neg.returncode)
        payload = json.loads(res_neg.stdout)
        self.assertEqual(["gap"], [f["code"] for f in payload["findings"]])
        witness_temp = int(payload["findings"][0]["witness"]["temp"])
        self.assertGreaterEqual(witness_temp, -9)
        self.assertLessEqual(witness_temp, -1)

        neg_complete = self.write(
            "negative_complete.md",
            """
<!-- decision-table: hit_policy=unique; inputs=temp:int(-50..50); outputs=state -->

| temp | state |
| --- | --- |
| -50..-1 and != -5 | cold |
| = -5 | frost |
| 0..50 | warm |
""",
        )
        res_neg_ok = self.run_cli("--json", neg_complete)
        self.assertEqual(
            0, res_neg_ok.returncode, res_neg_ok.stdout + res_neg_ok.stderr
        )

    def test_emit_smt2_works_without_z3(self) -> None:
        doc = self.write(
            "smt_sample.md",
            """
<!-- decision-table: hit_policy=unique; inputs=member:bool,item:enum(ordinary,restricted),temp:int(-10..10); outputs=result -->

| member | item | temp | result |
| --- | --- | --- | --- |
| true | != restricted | >= 0 | allow |
| true | restricted | >= 0 | deny |
| false | * | >= 0 | deny |
| * | * | < 0 | freeze |
""",
        )
        res = self.run_cli("--emit-smt2", doc, env={"PATH": "/nonexistent"})
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertIn("(declare-datatypes () ((Enum_1", res.stdout)
        self.assertIn("(- 10)", res.stdout)
        self.assertIn("(check-sat)", res.stdout)

        res2 = self.run_cli("--emit-smt2", doc, env={"PATH": "/nonexistent"})
        self.assertEqual(res.stdout, res2.stdout)

    @_require_z3
    def test_emitted_smt2_executes_cleanly_in_z3(self) -> None:
        doc = self.write(
            "smt_exec.md",
            """
<!-- decision-table: hit_policy=unique; inputs=member:bool,item:enum(ordinary,restricted),temp:int(-10..10); outputs=result -->

| member | item | temp | result |
| --- | --- | --- | --- |
| true | != restricted | >= 0 | allow |
| true | restricted | >= 0 | deny |
| false | * | >= 0 | deny |
| * | * | < 0 | freeze |
""",
        )
        res = self.run_cli("--emit-smt2", doc, env={"PATH": "/nonexistent"})
        self.assertEqual(0, res.returncode, res.stderr)
        z3_bin = shutil.which("z3")
        assert z3_bin is not None
        z3_res = subprocess.run(
            [z3_bin, "-smt2", "-in"],
            input=res.stdout,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, z3_res.returncode, z3_res.stdout + z3_res.stderr)
        self.assertNotIn("(error", z3_res.stdout)

    def test_missing_z3_on_path_returns_exit_2_and_unavailable_json(self) -> None:
        doc = self.write(
            "simple.md",
            """
| flag | out |
| --- | --- |
| true | ok |
| false | no |
""",
        )
        stripped_env = {"PATH": "/nonexistent"}
        res_json = self.run_cli("--json", doc, env=stripped_env)
        self.assertEqual(2, res_json.returncode)
        payload = json.loads(res_json.stdout)
        self.assertIs(payload["ok"], False)
        self.assertEqual("unavailable", payload["status"])
        self.assertIn("z3", payload["error"])

        res_text = self.run_cli(doc, env=stripped_env)
        self.assertEqual(2, res_text.returncode)
        self.assertIn("z3", res_text.stderr.lower())

    def test_malformed_inputs_and_symlinks_fail_closed_exit_2(self) -> None:
        bad_cases = [
            (
                "malformed_cell.md",
                "| age | out |\n| --- | --- |\n| over 18 | ok |\n",
                "invalid literal",
            ),
            (
                "disjunction_or.md",
                "| age | out |\n| --- | --- |\n| >= 18 or < 5 | ok |\n",
                "expected integer after '>='",
            ),
            (
                "bad_range.md",
                "| age | out |\n| --- | --- |\n| 10..5 | ok |\n",
                "lower bound exceeds upper bound",
            ),
            (
                "wildcard_only_col.md",
                "| x | y | out |\n| --- | --- | --- |\n| * | true | ok |\n| * | false | no |\n",
                "wildcard-only column",
            ),
            (
                "mixed_int_enum.md",
                "| code | out |\n| --- | --- |\n| 1 | a |\n| restricted | b |\n",
                "mixes integers with non-integer",
            ),
            (
                "no_tables.md",
                "# Just prose\n\nNo tables here.\n",
                "no Markdown decision tables found",
            ),
            (
                "no_data_rows.md",
                "| a | b |\n| --- | --- |\n",
                "at least 1 data row",
            ),
        ]
        for filename, content, expected_err in bad_cases:
            with self.subTest(case=filename):
                path = self.write(filename, content)
                res = self.run_cli(path)
                self.assertEqual(2, res.returncode, res.stdout + res.stderr)
                self.assertIn(expected_err, res.stderr)

        target = self.write(
            "real.md", "| a | b |\n| --- | --- |\n| true | 1 |\n| false | 0 |\n"
        )
        link = self.root / "link.md"
        link.symlink_to(target)
        res_sym = self.run_cli(link)
        self.assertEqual(2, res_sym.returncode)
        self.assertIn("symlinks are not supported", res_sym.stderr)

    def test_multiple_tables_fences_and_index_without_z3(self) -> None:
        doc_text = """# Specification

```markdown
| fake | inside_fence |
| --- | --- |
| broken prose cell | output |
```

~~~markdown
<!-- decision-table: hit_policy=unique; inputs=x:bad_type -->
| fake | tilde_fence |
| --- | --- |
| 1 | 2 |
~~~

| Option | Notes |
| --- | --- |
| Option A | Easy to read prose |

<!-- decision-table:
  hit_policy=unique;
  inputs=kind:enum(a, b), count:int(1..10);
  outputs=tier
-->

| kind | count | tier |
| --- | --- | --- |
| `a` | `1..5` | low |
| `a` | `>= 6` | high |
| `b` | `*` | flat |
"""
        doc = self.write("multi_no_z3.md", doc_text)
        no_z3 = {"PATH": "/nonexistent"}

        res_idx0 = self.run_cli("--emit-smt2", "--table-index", "0", doc, env=no_z3)
        self.assertEqual(2, res_idx0.returncode)

        res_idx1 = self.run_cli("--emit-smt2", "--table-index", "1", doc, env=no_z3)
        self.assertEqual(0, res_idx1.returncode, res_idx1.stdout + res_idx1.stderr)
        self.assertIn(
            "(declare-datatypes () ((Enum_0 e_0_0_a e_0_1_b)))", res_idx1.stdout
        )
        self.assertIn("(check-sat)", res_idx1.stdout)

        res_stdin = self.run_cli(
            "--emit-smt2",
            "--table-index",
            "1",
            "-",
            stdin_text=doc_text,
            env=no_z3,
        )
        self.assertEqual(res_idx1.stdout, res_stdin.stdout)

        res_oob = self.run_cli("--emit-smt2", "--table-index", "2", doc, env=no_z3)
        self.assertEqual(2, res_oob.returncode)
        self.assertIn("out of range", res_oob.stderr)

    @_require_z3
    def test_multiple_tables_table_index_fences_and_stdin(self) -> None:
        doc_text = """# Specification

```markdown
| fake | inside_fence |
| --- | --- |
| broken prose cell | output |
```

~~~markdown
<!-- decision-table: hit_policy=unique; inputs=x:bad_type -->
| fake | tilde_fence |
| --- | --- |
| 1 | 2 |
~~~

| Option | Notes |
| --- | --- |
| Option A | Easy to read prose |

<!-- decision-table:
  hit_policy=unique;
  inputs=kind:enum(a, b), count:int(1..10);
  outputs=tier
-->

| kind | count | tier |
| --- | --- | --- |
| `a` | `1..5` | low |
| `a` | `>= 6` | high |
| `b` | `*` | flat |
"""
        doc = self.write("multi.md", doc_text)

        res_idx0 = self.run_cli("--table-index", "0", doc)
        self.assertEqual(2, res_idx0.returncode)

        res_idx1 = self.run_cli("--json", "--table-index", "1", doc)
        self.assertEqual(0, res_idx1.returncode, res_idx1.stdout + res_idx1.stderr)
        payload = json.loads(res_idx1.stdout)
        self.assertEqual(1, len(payload["tables"]))
        self.assertEqual(1, payload["tables"][0]["table_index"])

        res_stdin = self.run_cli(
            "--json", "--table-index", "1", "-", stdin_text=doc_text
        )
        self.assertEqual(0, res_stdin.returncode, res_stdin.stdout + res_stdin.stderr)
        stdin_payload = json.loads(res_stdin.stdout)
        self.assertIs(stdin_payload["ok"], True)
        self.assertEqual("-", stdin_payload["path"])

        res_oob = self.run_cli("--table-index", "2", doc)
        self.assertEqual(2, res_oob.returncode)
        self.assertIn("out of range", res_oob.stderr)

    def test_z3_unknown_verdict_fails_closed_as_unknown_finding(self) -> None:
        doc_text = """
| flag | out |
| --- | --- |
| true | ok |
| false | no |
"""
        table = check_decision_table.parse_tables(doc_text)[0]

        def fake_unknown(
            cmd: list[str],
            *,
            input: str,
            text: bool,
            capture_output: bool,
            check: bool,
            timeout: float | None = None,
        ) -> subprocess.CompletedProcess[str]:
            count = input.count("(check-sat)")
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout="unknown\n" * count, stderr=""
            )

        with patch.object(
            check_decision_table.subprocess, "run", side_effect=fake_unknown
        ):
            findings = check_decision_table.verify_table(table)
        self.assertTrue(findings)
        self.assertTrue(all(f.code == "unknown" for f in findings))

    def test_z3_error_output_fails_closed_as_solver_error(self) -> None:
        doc_text = """
| flag | out |
| --- | --- |
| true | ok |
| false | no |
"""
        table = check_decision_table.parse_tables(doc_text)[0]
        fake_err = subprocess.CompletedProcess(
            args=["z3"],
            returncode=0,
            stdout='unsat\n(error "line 4 column 14: model is not available")\n',
            stderr="",
        )
        with patch.object(
            check_decision_table.subprocess, "run", return_value=fake_err
        ):
            with self.assertRaises(check_decision_table.SolverError):
                check_decision_table.verify_table(table)

        with patch.object(
            check_decision_table.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(["z3"], 30.0),
        ):
            with self.assertRaisesRegex(check_decision_table.SolverError, "timed out"):
                check_decision_table.verify_table(table)

    def test_standalone_copy_executes_without_repo_imports(self) -> None:
        standalone_dir = self.root / "references" / "_shared"
        standalone_dir.mkdir(parents=True)
        for mod_name in (
            "check_decision_table.py",
            "_dt_model.py",
            "_dt_parse.py",
            "_dt_smt.py",
        ):
            (standalone_dir / mod_name).write_text(
                (SCRIPT.parent / mod_name).read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        standalone = standalone_dir / "check_decision_table.py"
        doc = self.write(
            "standalone.md",
            "| a | b | out |\n| - | - | --- |\n| 1, 2 | true | hit |\n| 1, 2 | false | hit |\n| != 1 and != 2 | * | miss |\n",
        )
        res = self.run_cli(
            "--emit-smt2", doc, script=standalone, env={"PATH": "/nonexistent"}
        )
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        self.assertIn("(check-sat)", res.stdout)

    @_require_z3
    def test_standalone_copy_executes_with_live_z3(self) -> None:
        standalone_dir = self.root / "references" / "_shared"
        standalone_dir.mkdir(parents=True, exist_ok=True)
        for mod_name in ("_dt_model.py", "_dt_parse.py", "_dt_smt.py"):
            (standalone_dir / mod_name).write_text(
                (SCRIPT.parent / mod_name).read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        standalone = standalone_dir / "check_decision_table_live.py"
        standalone.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
        doc = self.write(
            "standalone_live.md",
            "| a | b | out |\n| - | - | --- |\n| 1, 2 | true | hit |\n| 1, 2 | false | hit |\n| != 1 and != 2 | * | miss |\n",
        )
        res = self.run_cli("--json", doc, script=standalone)
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        self.assertIs(json.loads(res.stdout)["ok"], True)

    def test_zero_padded_enum_preserves_tokens_and_int_domain_normalizes(self) -> None:
        doc = self.write(
            "zero_padded_enum.md",
            """
<!-- decision-table: hit_policy=unique; inputs=code:enum(01, 02), qty:int(0..10); outputs=tier -->

| code | qty | tier |
| --- | --- | --- |
| 01 | 01 | low |
| 01 | >= 2 | high |
| 02 | 00..10 | flat |
""",
        )
        res = self.run_cli("--emit-smt2", doc, env={"PATH": "/nonexistent"})
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertIn("(declare-datatypes () ((Enum_0 e_0_0_01 e_0_1_02)))", res.stdout)
        self.assertIn("(= c_0_code e_0_0_01)", res.stdout)
        self.assertIn("(= c_1_qty 1)", res.stdout)

        bad_enum = self.write(
            "zero_padded_enum_bad.md",
            """
<!-- decision-table: hit_policy=unique; inputs=code:enum(01, 02); outputs=tier -->

| code | tier |
| --- | --- |
| 1 | low |
""",
        )
        res_bad = self.run_cli(bad_enum, env={"PATH": "/nonexistent"})
        self.assertEqual(2, res_bad.returncode)
        self.assertIn("not in enum", res_bad.stderr)

    @_require_z3
    def test_zero_padded_enum_live_z3_reports_raw_token_witness(self) -> None:
        gap_doc = self.write(
            "zero_padded_gap.md",
            """
<!-- decision-table: hit_policy=unique; inputs=code:enum(01, 02), qty:int(1..2); outputs=tier -->

| code | qty | tier |
| --- | --- | --- |
| 01 | 01..02 | ok |
| 02 | 01 | ok |
""",
        )
        res = self.run_cli("--json", gap_doc)
        self.assertEqual(1, res.returncode, res.stdout + res.stderr)
        findings = json.loads(res.stdout)["findings"]
        self.assertEqual(["gap"], [f["code"] for f in findings])
        self.assertEqual({"code": "02", "qty": "2"}, findings[0]["witness"])

    def test_mocked_z3_verify_table_decodes_witnesses_without_z3_binary(self) -> None:
        table_text = """
<!-- decision-table: hit_policy=unique; inputs=flag:bool, state:tri, temp:int(-10..10), code:enum(01, 02); outputs=decision -->

| flag | state | temp | code | decision |
| --- | --- | --- | --- | --- |
| true | != false | >= -5 | 01 | allow |
| true | * | < 0 | 01 | block |
"""

        def run_batch_fake(
            resolver: Callable[[str, bool], str],
        ) -> Callable[..., subprocess.CompletedProcess[str]]:
            def _runner(
                cmd: list[str],
                *,
                input: str,
                text: bool,
                capture_output: bool,
                check: bool,
                timeout: float | None = None,
            ) -> subprocess.CompletedProcess[str]:
                self.assertEqual("z3", cmd[0])
                out: list[str] = []
                for block in input.split("(push 1)\n")[1:]:
                    assert_lines = [
                        ln for ln in block.splitlines() if ln.startswith("(assert ")
                    ]
                    self.assertEqual(1, len(assert_lines))
                    out.append(resolver(assert_lines[0], "(get-value " in block))
                return subprocess.CompletedProcess(
                    cmd, 0, stdout="\n".join(out) + "\n", stderr=""
                )

            return _runner

        table_unique = check_decision_table.parse_tables(table_text)[0]

        def resolve_unique(query: str, wants_witness: bool) -> str:
            if query.startswith("(assert (not "):
                return (
                    "sat\n((c_0_flag false) (c_1_state tri_true) (c_2_temp 4) (c_3_code e_3_1_02))"
                    if wants_witness
                    else "sat"
                )
            if query == "(assert (and _row_0 _row_1))":
                return (
                    "sat\n((c_0_flag true) (c_1_state tri_unknown) (c_2_temp (- 5)) (c_3_code e_3_0_01))"
                    if wants_witness
                    else "sat"
                )
            return "sat"

        with patch.object(
            check_decision_table.subprocess,
            "run",
            side_effect=run_batch_fake(resolve_unique),
        ):
            unique_findings = check_decision_table.verify_table(table_unique)

        self.assertEqual(["overlap", "gap"], [f.code for f in unique_findings])
        self.assertEqual(
            {"flag": "true", "state": "unknown", "temp": "-5", "code": "01"},
            unique_findings[0].witness,
        )
        self.assertEqual(
            {"flag": "false", "state": "true", "temp": "4", "code": "02"},
            unique_findings[1].witness,
        )

        first_text = table_text.replace("hit_policy=unique", "hit_policy=first")
        table_first = check_decision_table.parse_tables(first_text)[0]

        def resolve_first(query: str, _wants_witness: bool) -> str:
            if query in ("(assert _row_0)", "(assert (and _row_1 (not _prefix_0)))"):
                return "unsat"
            if query.startswith("(assert (not "):
                return "unsat"
            return "sat"

        with patch.object(
            check_decision_table.subprocess,
            "run",
            side_effect=run_batch_fake(resolve_first),
        ):
            first_findings = check_decision_table.verify_table(table_first)

        self.assertEqual(
            ["row_unsat", "shadowed_row"], [f.code for f in first_findings]
        )

        all_text = table_text.replace("hit_policy=unique", "hit_policy=all")
        table_all = check_decision_table.parse_tables(all_text)[0]

        def resolve_all(query: str, wants_witness: bool) -> str:
            if query.startswith("(assert (not "):
                return "unsat"
            if query == "(assert (and _row_0 _row_1))":
                return (
                    "sat\n((c_0_flag true) (c_1_state tri_unknown) (c_2_temp (- 3)) (c_3_code e_3_0_01))"
                    if wants_witness
                    else "sat"
                )
            return "sat"

        with patch.object(
            check_decision_table.subprocess,
            "run",
            side_effect=run_batch_fake(resolve_all),
        ):
            all_findings = check_decision_table.verify_table(table_all)

        self.assertEqual(["conflicting_overlap"], [f.code for f in all_findings])
        self.assertEqual(
            {"flag": "true", "state": "unknown", "temp": "-3", "code": "01"},
            all_findings[0].witness,
        )

    def test_batched_z3_uses_single_subprocess_for_clean_table_and_fails_on_truncation(
        self,
    ) -> None:
        clean_rows = "\n".join(f"| {i * 2}..{i * 2 + 1} | t{i} |" for i in range(12))
        clean_doc = (
            "<!-- decision-table: hit_policy=unique; inputs=x:int(0..23); outputs=out -->\n\n"
            f"| x | out |\n| --- | --- |\n{clean_rows}\n"
        )
        clean_table = check_decision_table.parse_tables(clean_doc)[0]

        def fake_clean(
            cmd: list[str],
            *,
            input: str,
            text: bool,
            capture_output: bool,
            check: bool,
            timeout: float | None = None,
        ) -> subprocess.CompletedProcess[str]:
            answers = [
                "sat" if "(assert _row_" in block else "unsat"
                for block in input.split("(push 1)\n")[1:]
            ]
            return subprocess.CompletedProcess(
                cmd, 0, stdout="\n".join(answers) + "\n", stderr=""
            )

        with patch.object(
            check_decision_table.subprocess, "run", side_effect=fake_clean
        ) as mock_clean:
            self.assertEqual([], check_decision_table.verify_table(clean_table))
        self.assertEqual(1, mock_clean.call_count)

        def fake_truncated(
            cmd: list[str],
            *,
            input: str,
            text: bool,
            capture_output: bool,
            check: bool,
            timeout: float | None = None,
        ) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 0, stdout="sat\n", stderr="")

        with patch.object(
            check_decision_table.subprocess, "run", side_effect=fake_truncated
        ):
            with self.assertRaises(check_decision_table.SolverError):
                check_decision_table.verify_table(clean_table)

    @_require_z3
    def test_batched_live_z3_invocation_bounds(self) -> None:
        clean_rows = "\n".join(
            f"| {i * 10}..{i * 10 + 9} | true | b{i}t |\n| {i * 10}..{i * 10 + 9} | false | b{i}f |"
            for i in range(6)
        )
        clean_doc = (
            "<!-- decision-table: hit_policy=unique; inputs=x:int(0..59), flag:bool; outputs=out -->\n\n"
            f"| x | flag | out |\n| --- | --- | --- |\n{clean_rows}\n"
        )
        clean_table = check_decision_table.parse_tables(clean_doc)[0]
        real_run = subprocess.run

        with patch.object(
            check_decision_table.subprocess, "run", wraps=real_run
        ) as spy_clean:
            findings = check_decision_table.verify_table(clean_table)
        self.assertEqual([], findings)
        self.assertEqual(1, spy_clean.call_count)

        conflict_doc = """
<!-- decision-table: hit_policy=unique; inputs=x:int(0..10), flag:bool; outputs=out -->

| x | flag | out |
| --- | --- | --- |
| <= 5 | * | a |
| >= 4 | true | b |
| < 9 | false | a |
"""
        conflict_table = check_decision_table.parse_tables(conflict_doc)[0]
        with patch.object(
            check_decision_table.subprocess, "run", wraps=real_run
        ) as spy_conflict:
            conflict_findings = check_decision_table.verify_table(conflict_table)
        self.assertLessEqual(spy_conflict.call_count, 3)
        self.assertEqual({"overlap", "gap"}, {f.code for f in conflict_findings})

    @_require_z3
    def test_cli_overrides_non_last_outputs_case_enum_and_text_output(self) -> None:
        doc = self.write(
            "override.md",
            """
<!-- decision-table: hit_policy=unique; inputs=env:enum(Prod, Dev), retries:int(0..3); outputs=decision -->

| env | decision | retries |
| --- | --- | --- |
| Prod | block | <= 1 |
| Prod | allow | >= 2 |
| Dev | allow | * |
""",
        )
        res = self.run_cli(
            "--json",
            "--outputs",
            "decision",
            "--inputs",
            "env:enum(Prod, Dev), retries:int(0..3)",
            doc,
        )
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(["decision"], payload["tables"][0]["outputs"])

        overlapping_fallback = self.write(
            "policy_override.md",
            """
<!-- decision-table: hit_policy=unique; inputs=a:bool; outputs=out -->

| a | out |
| --- | --- |
| true | fast |
| * | fallback |
""",
        )
        res_unique_fail = self.run_cli(overlapping_fallback)
        self.assertEqual(1, res_unique_fail.returncode)
        self.assertIn("[overlap]", res_unique_fail.stdout)
        self.assertIn("witness=", res_unique_fail.stdout)

        res_first_pass = self.run_cli("--hit-policy", "first", overlapping_fallback)
        self.assertEqual(0, res_first_pass.returncode, res_first_pass.stdout)
        self.assertIn("PASS", res_first_pass.stdout)

    def test_invalid_metadata_and_utf8_and_size_limits_fail_closed(self) -> None:
        bad_meta = self.write(
            "bad_meta.md",
            """
<!-- decision-table: hit_policy=unique; bogus=1 -->

| a | b |
| - | - |
| true | 1 |
| false | 0 |
""",
        )
        res_meta = self.run_cli(bad_meta)
        self.assertEqual(2, res_meta.returncode)
        self.assertIn("unknown metadata key 'bogus'", res_meta.stderr)

        bad_bounds = self.write(
            "bad_bounds.md",
            """
<!-- decision-table: inputs=n:int(10..5) -->

| n | out |
| - | --- |
| 6 | ok |
""",
        )
        res_bounds = self.run_cli(bad_bounds)
        self.assertEqual(2, res_bounds.returncode)
        self.assertIn("lower bound exceeds upper bound", res_bounds.stderr)

        non_utf8 = self.root / "bad_utf8.md"
        non_utf8.write_bytes(b"\xff\xfe| a | b |\n")
        res_utf8 = self.run_cli(non_utf8)
        self.assertEqual(2, res_utf8.returncode)
        self.assertIn("UTF-8", res_utf8.stderr)

        oversized = self.root / "huge.md"
        oversized.write_bytes(b"a" * (check_decision_table.MAX_BYTES + 1))
        res_huge = self.run_cli(oversized)
        self.assertEqual(2, res_huge.returncode)
        self.assertIn("exceeds", res_huge.stderr)

    def test_z3_requirement_fails_closed_when_missing(self) -> None:
        called = False

        with (
            patch.dict(os.environ, {"PREFLIGHT_REQUIRE_Z3": "1"}, clear=False),
            patch("shutil.which", return_value=None),
        ):

            @_require_z3
            def sample(_case: CheckDecisionTableCliTests) -> None:
                nonlocal called
                called = True

            with self.assertRaisesRegex(AssertionError, "z3 executable is required"):
                sample(self)
        self.assertFalse(called)


if __name__ == "__main__":
    unittest.main()
