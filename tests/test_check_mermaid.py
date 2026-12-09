import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "shared" / "check_mermaid.py"

sys.path.insert(0, str(ROOT / "shared"))
import check_mermaid  # noqa: E402


class CheckMermaidCliTests(unittest.TestCase):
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
        script: Path = SCRIPT,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), *(str(arg) for arg in args)],
            input=stdin_text,
            capture_output=True,
            text=True,
        )

    def test_flowchart_clean_branching_retry_and_syntax_variants(self) -> None:
        doc = self.write(
            "clean_flow.md",
            """# Workflow

```mermaid
flowchart TD
  %% Leading comment inside diagram
  subgraph Core["Core Pipeline"]
    direction LR
    Start([Start]) -->|init| Fetch[(Database)]
    Fetch --> Check{Valid?}
    Check -->|yes| Transform{{Transform}}:::active --> Emit((Emit))
    Check -->|retry| Retry[[Backoff]] -. wait .-> Fetch
    Check -->|fail| Err[Log Error]
  end

  A & B == urgent ==> Sink[Done]
  Err -- "handled" --> Sink
  Emit --- Sink
  Sink -.- Trace(Trace)
  Trace === Audit["Audit Log"]
  Audit ~~~ Align[Align]
  Align o--o Mirror(Mirror)
  Mirror <-->|sync| Replica[/Replica/]
  Replica --> DoneFinal[Complete]
  SoloHex{{Singleton Hexagon}} --> DoneFinal
  Foo-->Bar[Foo Ends With O]
  Box-->Baz(Box Ends With X)

  classDef active fill:#eef,stroke:#333
  class Transform active
  style Core fill:#fafafa
  click Emit "https://example.com" "Tooltip"
  linkStyle 0 stroke:#333
```
""",
        )
        res_json = self.run_cli("--json", doc)
        self.assertEqual(0, res_json.returncode, res_json.stdout + res_json.stderr)
        payload = json.loads(res_json.stdout)
        self.assertIs(payload["ok"], True)
        self.assertEqual([], payload["findings"])
        self.assertEqual(1, len(payload["blocks"]))
        self.assertEqual("checked", payload["blocks"][0]["status"])
        self.assertEqual("flowchart", payload["blocks"][0]["diagram_type"])

        res_text = self.run_cli(doc)
        self.assertEqual(0, res_text.returncode, res_text.stdout + res_text.stderr)
        self.assertTrue(res_text.stdout.startswith("PASS "))

    def test_flowchart_trap_cycle_including_self_loop(self) -> None:
        doc = self.write(
            "trap_cycle.md",
            """
```mermaid
flowchart TD
  Entry[Start] --> LoopA[Step A]
  LoopA --> LoopB[Step B]
  LoopB --> LoopA
```
""",
        )
        res = self.run_cli("--json", doc)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        self.assertIs(payload["ok"], False)
        self.assertEqual(["trap_cycle"], [f["code"] for f in payload["findings"]])
        self.assertEqual(["LoopA", "LoopB"], payload["findings"][0]["witness"]["nodes"])

        self_loop_doc = self.write(
            "self_loop.md",
            """
```mermaid
graph LR
  Start --> Spin
  Spin --> Spin
```
""",
        )
        res_self = self.run_cli("--json", self_loop_doc)
        self.assertEqual(1, res_self.returncode)
        self_payload = json.loads(res_self.stdout)
        self.assertEqual(["trap_cycle"], [f["code"] for f in self_payload["findings"]])
        self.assertEqual(
            ["Spin", "Spin"], self_payload["findings"][0]["witness"]["path"]
        )

    def test_flowchart_diamond_underbranched_and_unlabeled_edges(self) -> None:
        doc = self.write(
            "diamond_bugs.md",
            """
```mermaid
flowchart TD
  Start --> OneArm{Only One?}
  OneArm -->|go| TwoArm{Missing Label?}
  TwoArm -->|yes| Ok[Done]
  TwoArm --> Err[Fail]
```
""",
        )
        res = self.run_cli("--json", doc)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        codes = [f["code"] for f in payload["findings"]]
        self.assertIn("diamond_underbranched", codes)
        self.assertIn("diamond_unlabeled_edge", codes)

        res_text = self.run_cli(doc)
        self.assertEqual(1, res_text.returncode)
        self.assertIn("[diamond_underbranched]", res_text.stdout)
        self.assertIn("[diamond_unlabeled_edge]", res_text.stdout)

    def test_flowchart_isolated_node_and_no_stray_style_or_subgraph_nodes(self) -> None:
        doc = self.write(
            "isolated.md",
            """
```mermaid
flowchart LR
  subgraph Backend
    Api --> Db
  end
  Orphan[Stray Component]
  style Backend fill:#eee
  classDef hl fill:#ff0
  class Api hl
```
""",
        )
        res = self.run_cli("--json", doc)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        self.assertEqual(["isolated_node"], [f["code"] for f in payload["findings"]])
        self.assertEqual("Orphan", payload["findings"][0]["witness"]["node"])

        clean_doc = self.write(
            "no_stray_subgraphs.md",
            """
```mermaid
flowchart LR
  subgraph Backend
    Api --> Db
  end
  style Backend fill:#eee
  classDef hl fill:#ff0
  class Api,Db hl
```
""",
        )
        res_clean = self.run_cli("--json", clean_doc)
        self.assertEqual(0, res_clean.returncode, res_clean.stdout + res_clean.stderr)

    def test_flowchart_unreachable_cycle_distinguished_from_trap_cycle(self) -> None:
        doc = self.write(
            "unreachable_island.md",
            """
```mermaid
flowchart TD
  Start[Entry] --> Done[Exit]
  Island1 --> Island2
  Island2 --> Island1
```
""",
        )
        res = self.run_cli("--json", doc)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        codes = [f["code"] for f in payload["findings"]]
        self.assertEqual(["unreachable_cycle"], codes)
        self.assertNotIn("trap_cycle", codes)
        self.assertEqual(
            ["Island1", "Island2"], payload["findings"][0]["witness"]["nodes"]
        )

    def test_flowchart_xor_to_and_join_vs_valid_fork_join(self) -> None:
        bad_doc = self.write(
            "xor_and_join.md",
            """
```mermaid
flowchart TD
  Choice{Route?} -->|fast| FastStep[Fast]
  Choice -->|slow| SlowStep[Slow]
  FastStep --> Merge["Join (all)"]
  SlowStep --> Merge
```
""",
        )
        res_bad = self.run_cli("--json", bad_doc)
        self.assertEqual(1, res_bad.returncode)
        bad_payload = json.loads(res_bad.stdout)
        self.assertEqual(
            ["xor_to_and_join"], [f["code"] for f in bad_payload["findings"]]
        )
        self.assertEqual("Choice", bad_payload["findings"][0]["witness"]["split_node"])
        self.assertEqual("Merge", bad_payload["findings"][0]["witness"]["join_node"])

        bad_and_join = self.write(
            "and_join_phrase.md",
            """
```mermaid
flowchart TD
  Choice{Branch?} -->|left| L1[Prep L] --> L2[Run L]
  Choice -->|right| R1[Run R]
  L2 --> Wait([AND join])
  R1 --> Wait
```
""",
        )
        res_phrase = self.run_cli("--json", bad_and_join)
        self.assertEqual(1, res_phrase.returncode)
        self.assertEqual(
            ["xor_to_and_join"],
            [f["code"] for f in json.loads(res_phrase.stdout)["findings"]],
        )

        good_doc = self.write(
            "fork_and_join.md",
            """
```mermaid
flowchart TD
  Choice{Enabled?} -->|yes| Split[Parallel Split]
  Choice -->|no| Skip[Skipped]
  Split --> TaskA[Task A]
  Split --> TaskB[Task B]
  TaskA --> Join[Join (all)]
  TaskB --> Join
```
""",
        )
        res_good = self.run_cli("--json", good_doc)
        self.assertEqual(0, res_good.returncode, res_good.stdout + res_good.stderr)

        fork_tag_doc = self.write(
            "fork_stereotype.md",
            """
```mermaid
flowchart TD
  Choice{Enabled?} -->|yes| Split["<<fork>>"]
  Choice -->|no| Skip[Skipped]
  Split --> TaskA[Task A]
  Split --> TaskB[Task B]
  TaskA --> Join["AND join"]
  TaskB --> Join
```
""",
        )
        res_fork_tag = self.run_cli("--json", fork_tag_doc)
        self.assertEqual(
            0, res_fork_tag.returncode, res_fork_tag.stdout + res_fork_tag.stderr
        )

    def test_statechart_clean_lifecycle_composite_aliases_and_notes(self) -> None:
        doc = self.write(
            "clean_state.md",
            """
~~~mermaid
stateDiagram-v2
  %% Statechart lifecycle
  direction LR
  hide empty description
  state "Waiting Input" as Idle
  state check_cond <<choice>>
  state fork_work <<fork>>
  state join_work <<join>>

  [*] --> Idle
  Idle --> check_cond : submit [non_empty] / validate
  check_cond --> Active : [valid]
  check_cond --> Idle : [invalid] / notify

  state Active {
    [*] --> Sub1
    Sub1 --> Sub2 : process
    Sub2 --> [*] : finish
    --
    [*] --> Watchdog
    Watchdog --> [*] : stop
  }

  note right of Idle : Initial state
  note left of Active
    Multi-line note
    ignored safely
  end note
  classDef ok fill:#efe
  class Idle ok

  Active --> fork_work : complete
  fork_work --> Notify
  fork_work --> Archive
  Notify --> join_work
  Archive --> join_work
  join_work --> [*]
~~~
""",
        )
        res = self.run_cli("--json", doc)
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertIs(payload["ok"], True)
        self.assertEqual("stateDiagram-v2", payload["blocks"][0]["diagram_type"])
        self.assertEqual([], payload["findings"])

    def test_statechart_composite_internal_termination_does_not_false_positive_parent(
        self,
    ) -> None:
        doc = self.write(
            "composite_term.md",
            """
```mermaid
stateDiagram-v2
  [*] --> Active
  [*] --> Failed
  Failed --> [*] : abort
  state Active {
    [*] --> Running
    Running --> [*] : complete
  }
```
""",
        )
        res = self.run_cli("--json", doc)
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)

    def test_statechart_unreachable_dead_end_and_ambiguous_transitions(self) -> None:
        doc = self.write(
            "bad_state.md",
            """
```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Review : Submit [v1]
  Draft --> Rejected :   submit   [v1]
  Review --> Published : approve
  Published --> [*]
  Orphan --> Rejected : expire
```
""",
        )
        res = self.run_cli("--json", doc)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        codes = [f["code"] for f in payload["findings"]]
        self.assertIn("unreachable_state", codes)
        self.assertIn("no_path_to_terminal", codes)
        self.assertIn("ambiguous_transition", codes)

        unreach = next(
            f for f in payload["findings"] if f["code"] == "unreachable_state"
        )
        self.assertEqual("Orphan", unreach["witness"]["state"])

        no_term = next(
            f for f in payload["findings"] if f["code"] == "no_path_to_terminal"
        )
        self.assertEqual("Rejected", no_term["witness"]["state"])

        ambig = next(
            f for f in payload["findings"] if f["code"] == "ambiguous_transition"
        )
        self.assertEqual(["Review", "Rejected"], ambig["witness"]["targets"])

    def test_statechart_composite_scoped_findings(self) -> None:
        doc = self.write(
            "bad_composite.md",
            """
```mermaid
stateDiagram-v2
  [*] --> Active
  Active --> [*]
  state "Active Mode" as Active {
    [*] --> Ready
    Ready --> Stuck : pause
    Ready --> [*] : finish
    Hidden --> Ready : wake
  }
```
""",
        )
        res = self.run_cli("--json", doc)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        codes = {(f["code"], f["witness"]["state"]) for f in payload["findings"]}
        self.assertEqual(
            {
                ("unreachable_state", "Hidden"),
                ("no_path_to_terminal", "Stuck"),
            },
            codes,
        )

    def test_parent_detail_homomorphism_clean_and_violations(self) -> None:
        clean_doc = self.write(
            "arch_clean.md",
            """
```mermaid
flowchart LR
  Client --> Gateway --> Backend --> ExternalAudit
```

```mermaid
flowchart LR
  Client --> Gateway --> Auth --> Worker --> Db
```
""",
        )
        res_clean = self.run_cli(
            "--json",
            "--parent-map",
            "Auth=Backend,Worker=Backend,Db=Backend",
            clean_doc,
        )
        self.assertEqual(0, res_clean.returncode, res_clean.stdout + res_clean.stderr)

        map_file = self.write(
            "map.json",
            json.dumps({"Auth": "Backend", "Worker": "Backend", "Db": "Backend"}),
        )
        res_file_map = self.run_cli("--json", "--parent-map", map_file, clean_doc)
        self.assertEqual(0, res_file_map.returncode, res_file_map.stdout)

        res_json_str = self.run_cli(
            "--json",
            "--parent-map",
            '{"Auth": "Backend", "Worker": "Backend", "Db": "Backend"}',
            "--parent-block",
            "0",
            "--detail-block",
            "1",
            clean_doc,
        )
        self.assertEqual(0, res_json_str.returncode, res_json_str.stdout)

        bad_doc = self.write(
            "arch_bad.md",
            """
<!-- parent-map: Auth=Backend, Db=Backend -->

```mermaid
flowchart LR
  Client --> Gateway --> Backend
```

```mermaid
flowchart LR
  Client --> Auth --> Db
  Gateway
```
""",
        )
        res_bad = self.run_cli("--json", bad_doc)
        self.assertEqual(1, res_bad.returncode)
        payload = json.loads(res_bad.stdout)
        codes = [f["code"] for f in payload["findings"]]
        self.assertIn("undeclared_boundary_crossing", codes)
        self.assertIn("unrealized_parent_edge", codes)

    def test_acyclic_cli_and_inline_directive(self) -> None:
        cyclic_doc = self.write(
            "deps.md",
            """
<!-- check: acyclic -->

```mermaid
flowchart LR
  Api --> Service --> Repo --> Api
  Service --> Cache
```
""",
        )
        res_inline = self.run_cli("--json", cyclic_doc)
        self.assertEqual(1, res_inline.returncode)
        payload = json.loads(res_inline.stdout)
        self.assertIn("dependency_cycle", [f["code"] for f in payload["findings"]])
        dep_finding = next(
            f for f in payload["findings"] if f["code"] == "dependency_cycle"
        )
        self.assertEqual(
            ["Api", "Service", "Repo", "Api"], dep_finding["witness"]["path"]
        )

        dag_doc = self.write(
            "dag.md",
            """
```mermaid
flowchart LR
  Api --> Service --> Repo
  Service --> Cache
```
""",
        )
        res_clean = self.run_cli("--json", "--acyclic", dag_doc)
        self.assertEqual(0, res_clean.returncode, res_clean.stdout + res_clean.stderr)

    def test_must_mediate_cli_and_inline_directive(self) -> None:
        bypass_doc = self.write(
            "mediate.md",
            """
<!-- check: mediate Client -> Db via Auth -->

```mermaid
flowchart LR
  Client --> Auth --> Api --> Db
  Client --> Legacy --> Db
```
""",
        )
        res_inline = self.run_cli("--json", bypass_doc)
        self.assertEqual(1, res_inline.returncode)
        payload = json.loads(res_inline.stdout)
        self.assertEqual(["mediation_bypass"], [f["code"] for f in payload["findings"]])
        self.assertEqual(
            ["Client", "Legacy", "Db"], payload["findings"][0]["witness"]["path"]
        )

        clean_doc = self.write(
            "mediate_clean.md",
            """
```mermaid
flowchart LR
  Client --> Gateway --> Auth --> Api --> Db
```
""",
        )
        res_ok = self.run_cli(
            "--json",
            "--must-mediate",
            "Client:Db:Auth",
            "--must-mediate",
            "Client:Api:Gateway",
            clean_doc,
        )
        self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)

        branching_bypass = self.write(
            "mediate_branch_line.md",
            """
```mermaid
flowchart LR
  Client --> HealthCheck
  Client --> Legacy --> Db
  Client --> Auth --> Db
```
""",
        )
        res_line = self.run_cli(
            "--json", "--must-mediate", "Client:Db:Auth", branching_bypass
        )
        self.assertEqual(1, res_line.returncode)
        line_payload = json.loads(res_line.stdout)
        self.assertEqual(
            ["Client", "Legacy", "Db"],
            line_payload["findings"][0]["witness"]["path"],
        )
        self.assertEqual(5, line_payload["findings"][0]["line"])

    def test_skipped_diagram_types_and_block_index_targeting(self) -> None:
        doc = self.write(
            "mixed.md",
            """
```mermaid
sequenceDiagram
  Alice->>Bob: hello
```

```mermaid
C4Context
  System(sys, "Core")
```

```mermaid
C4Deployment
  Deployment_Node(dn, "AWS")
```

```mermaid
timeline
  title History
  2026 : Launch
```

```mermaid
erDiagram
  USER ||--o{ ORDER : places
```

```mermaid
classDiagram
  class Foo
```

```mermaid
flowchart LR
  A --> B
```
""",
        )
        res_all = self.run_cli("--json", doc)
        self.assertEqual(0, res_all.returncode, res_all.stdout + res_all.stderr)
        payload = json.loads(res_all.stdout)
        statuses = [b["status"] for b in payload["blocks"]]
        self.assertEqual(
            [
                "skipped_diagram_type",
                "skipped_diagram_type",
                "skipped_diagram_type",
                "skipped_diagram_type",
                "skipped_diagram_type",
                "skipped_diagram_type",
                "checked",
            ],
            statuses,
        )

        res_idx_skip = self.run_cli("--block-index", "0", doc)
        self.assertEqual(2, res_idx_skip.returncode)
        self.assertIn("unsupported diagram type", res_idx_skip.stderr)

        res_parent_skip = self.run_cli(
            "--parent-map",
            "A=B",
            "--parent-block",
            "0",
            "--detail-block",
            "6",
            doc,
        )
        self.assertEqual(2, res_parent_skip.returncode)
        self.assertIn("expected a flowchart block", res_parent_skip.stderr)

        res_idx_ok = self.run_cli("--json", "--block-index", "6", doc)
        self.assertEqual(0, res_idx_ok.returncode, res_idx_ok.stdout)
        self.assertEqual(1, len(json.loads(res_idx_ok.stdout)["blocks"]))

    def test_raw_mmd_stdin_and_empty_markdown(self) -> None:
        mmd = self.write(
            "raw.mmd",
            """%% leading comment
<!-- check: acyclic -->
flowchart TD
  Start --> Middle --> End
""",
        )
        res_mmd = self.run_cli("--json", mmd)
        self.assertEqual(0, res_mmd.returncode, res_mmd.stdout + res_mmd.stderr)
        self.assertEqual(
            "flowchart", json.loads(res_mmd.stdout)["blocks"][0]["diagram_type"]
        )

        state_mmd = self.write(
            "lifecycle.mmd",
            """stateDiagram
  [*] --> Init
  Init --> Done : complete
  Done --> [*]
""",
        )
        res_state_mmd = self.run_cli("--json", state_mmd)
        self.assertEqual(
            0, res_state_mmd.returncode, res_state_mmd.stdout + res_state_mmd.stderr
        )
        self.assertEqual(
            "stateDiagram",
            json.loads(res_state_mmd.stdout)["blocks"][0]["diagram_type"],
        )

        res_stdin_mmd = self.run_cli(
            "--json",
            "--acyclic",
            "-",
            stdin_text="flowchart LR\n  A --> B --> A\n",
        )
        self.assertEqual(1, res_stdin_mmd.returncode)
        self.assertEqual("-", json.loads(res_stdin_mmd.stdout)["path"])
        self.assertIn(
            "dependency_cycle",
            [f["code"] for f in json.loads(res_stdin_mmd.stdout)["findings"]],
        )

        empty_md = self.write("prose.md", "# Title\n\nJust prose.\n")
        res_empty_md = self.run_cli(empty_md)
        self.assertEqual(0, res_empty_md.returncode, res_empty_md.stdout)
        self.assertIn("no mermaid blocks", res_empty_md.stdout)

        res_empty_oob = self.run_cli("--block-index", "0", empty_md)
        self.assertEqual(2, res_empty_oob.returncode)
        self.assertIn("out of range", res_empty_oob.stderr)

    def test_symlinks_malformed_inputs_and_cli_flags_fail_closed_exit_2(self) -> None:
        real_doc = self.write("real.md", "```mermaid\nflowchart TD\n  A --> B\n```\n")
        link_doc = self.root / "link.md"
        link_doc.symlink_to(real_doc)
        res_sym = self.run_cli(link_doc)
        self.assertEqual(2, res_sym.returncode)
        self.assertIn("symlinks are not supported", res_sym.stderr)

        real_map = self.write("real_map.json", '{"A": "X"}')
        link_map = self.root / "link_map.json"
        link_map.symlink_to(real_map)
        two_flows = self.write(
            "two.md",
            "```mermaid\nflowchart TD\n  X --> Y\n```\n```mermaid\nflowchart TD\n  A --> B\n```\n",
        )
        res_map_sym = self.run_cli("--parent-map", link_map, two_flows)
        self.assertEqual(2, res_map_sym.returncode)
        self.assertIn("symlinks are not supported", res_map_sym.stderr)

        bad_cases: list[tuple[list[str], str]] = [
            (["--block-index", "-1", str(real_doc)], "must be >= 0"),
            (["--block-index", "5", str(real_doc)], "out of range"),
            (["--must-mediate", "badspec", str(real_doc)], "expected SRC:DST:MEDIATOR"),
            (
                ["--must-mediate", "A:B:Missing", str(real_doc)],
                "missing node(s): Missing",
            ),
            (["--parent-map", "A=B", str(real_doc)], "at least 2 flowchart blocks"),
            (["--parent-block", "0", str(two_flows)], "requires --parent-map"),
        ]
        for flags, expected in bad_cases:
            with self.subTest(flags=flags):
                res = self.run_cli(*flags)
                self.assertEqual(2, res.returncode, res.stdout + res.stderr)
                self.assertIn(expected, res.stderr)

        empty_mmd = self.write("empty.mmd", "%% only comments\n")
        res_empty_mmd = self.run_cli(empty_mmd)
        self.assertEqual(2, res_empty_mmd.returncode)

        bad_directive = self.write(
            "bad_directive.md",
            "<!-- check: unknown_rule -->\n```mermaid\nflowchart TD\n  A --> B\n```\n",
        )
        res_bad_dir = self.run_cli(bad_directive)
        self.assertEqual(2, res_bad_dir.returncode)
        self.assertIn("unsupported check directive", res_bad_dir.stderr)

        non_utf8 = self.root / "bad.md"
        non_utf8.write_bytes(b"\xff\xfeflowchart TD\n")
        res_utf8 = self.run_cli(non_utf8)
        self.assertEqual(2, res_utf8.returncode)
        self.assertIn("UTF-8", res_utf8.stderr)

        oversized = self.root / "huge.md"
        oversized.write_bytes(b"a" * (check_mermaid.MAX_BYTES + 1))
        res_huge = self.run_cli(oversized)
        self.assertEqual(2, res_huge.returncode)
        self.assertIn("exceeds", res_huge.stderr)

    def test_title_nodes_and_states_are_not_dropped_as_directives(self) -> None:
        clean = self.write(
            "title_clean.md",
            (
                "```mermaid\n"
                "flowchart TD\n"
                "  accTitle: Document Flow\n"
                "  accDescr: Tracks title review\n"
                "  Start --> Title[Draft Title]\n"
                "  Title --> Published\n"
                "```\n\n"
                "```mermaid\n"
                "stateDiagram-v2\n"
                "  accTitle: Article Lifecycle\n"
                "  [*] --> Title\n"
                "  Title : awaiting title check\n"
                "  Title --> Published : approve\n"
                "  Published --> [*]\n"
                "```\n"
            ),
        )
        res_clean = self.run_cli("--json", clean)
        self.assertEqual(0, res_clean.returncode, res_clean.stdout + res_clean.stderr)
        payload = json.loads(res_clean.stdout)
        self.assertIs(payload["ok"], True)
        self.assertGreaterEqual(payload["blocks"][0]["node_count"], 3)
        self.assertGreaterEqual(payload["blocks"][1]["node_count"], 2)

        broken = self.write(
            "title_broken.md",
            (
                "```mermaid\n"
                "flowchart TD\n"
                "  Start --> Done\n"
                "  Title[Unwired Title]\n"
                "```\n\n"
                "```mermaid\n"
                "stateDiagram-v2\n"
                "  [*] --> Draft\n"
                "  Draft --> [*]\n"
                "  Title : orphan title state\n"
                "```\n"
            ),
        )
        res_broken = self.run_cli("--json", broken)
        self.assertEqual(
            1, res_broken.returncode, res_broken.stdout + res_broken.stderr
        )
        findings = json.loads(res_broken.stdout)["findings"]
        flow_nodes = {
            (f.get("witness") or {}).get("node")
            for f in findings
            if f["code"] == "isolated_node"
        }
        state_nodes = {
            (f.get("witness") or {}).get("state")
            for f in findings
            if f["code"] == "unreachable_state"
        }
        self.assertIn("Title", flow_nodes)
        self.assertIn("Title", state_nodes)

    def test_standalone_copy_executes_without_repo_imports(self) -> None:
        standalone = self.root / "isolated" / "check_mermaid.py"
        standalone.parent.mkdir(parents=True)
        standalone.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
        doc = self.write(
            "standalone.md",
            "```mermaid\nflowchart TD\n  A --> B\n```\n",
        )
        res = self.run_cli("--json", doc, script=standalone)
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        self.assertIs(json.loads(res.stdout)["ok"], True)


if __name__ == "__main__":
    unittest.main()
