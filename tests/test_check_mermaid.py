import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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

        res_cf = self.run_cli("--json", "--control-flow", doc)
        self.assertEqual(0, res_cf.returncode, res_cf.stdout + res_cf.stderr)
        cf_payload = json.loads(res_cf.stdout)
        self.assertIs(cf_payload["ok"], True)
        self.assertEqual([], cf_payload["findings"])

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
        res_default = self.run_cli("--json", doc)
        self.assertEqual(
            0, res_default.returncode, res_default.stdout + res_default.stderr
        )
        self.assertEqual([], json.loads(res_default.stdout)["findings"])

        res = self.run_cli("--json", "--control-flow", doc)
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
        res_self_default = self.run_cli("--json", self_loop_doc)
        self.assertEqual(
            0,
            res_self_default.returncode,
            res_self_default.stdout + res_self_default.stderr,
        )
        self.assertEqual([], json.loads(res_self_default.stdout)["findings"])

        res_self = self.run_cli("--json", "--control-flow", self_loop_doc)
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
        res_default = self.run_cli("--json", doc)
        self.assertEqual(
            0, res_default.returncode, res_default.stdout + res_default.stderr
        )
        self.assertEqual([], json.loads(res_default.stdout)["findings"])

        res = self.run_cli("--json", "--control-flow", doc)
        self.assertEqual(1, res.returncode)
        payload = json.loads(res.stdout)
        codes = [f["code"] for f in payload["findings"]]
        self.assertEqual(["unreachable_cycle"], codes)
        self.assertNotIn("trap_cycle", codes)
        self.assertEqual(
            ["Island1", "Island2"], payload["findings"][0]["witness"]["nodes"]
        )

    def test_flowchart_reciprocal_structural_maps_and_block_index_control_flow(
        self,
    ) -> None:
        context_map = self.write(
            "context_map.md",
            """
```mermaid
flowchart LR
  AGMT[Agreements] -->|policy terms| CLMS[Claims]
  CLMS -->|claim reserve| FASS[Finance Assessment]
  FASS -->|settlement verdict| CLMS
```
""",
        )
        res_ctx = self.run_cli("--json", context_map)
        self.assertEqual(0, res_ctx.returncode, res_ctx.stdout + res_ctx.stderr)
        self.assertEqual([], json.loads(res_ctx.stdout)["findings"])

        webhook_map = self.write(
            "webhook_map.md",
            """
```mermaid
flowchart LR
  Merchant -->|submit order| Checkout
  Checkout -->|charge request| Gateway
  Gateway -->|webhook status| Checkout
```
""",
        )
        res_wh = self.run_cli("--json", webhook_map)
        self.assertEqual(0, res_wh.returncode, res_wh.stdout + res_wh.stderr)
        self.assertEqual([], json.loads(res_wh.stdout)["findings"])

        mixed = self.write(
            "mixed_flowcharts.md",
            """
```mermaid
flowchart LR
  AGMT --> CLMS
  CLMS --> FASS
  FASS --> CLMS
```

```mermaid
flowchart TD
  Start --> RetryA
  RetryA --> RetryB
  RetryB --> RetryA
```

```mermaid
flowchart TD
  Start --> Try
  Try --> Check{Resolved?}
  Check -->|retry| Try
  Check -->|yes| Done
```
""",
        )
        res_mixed = self.run_cli("--json", mixed)
        self.assertEqual(0, res_mixed.returncode, res_mixed.stdout + res_mixed.stderr)
        self.assertEqual([], json.loads(res_mixed.stdout)["findings"])

        res_b1 = self.run_cli("--json", "--block-index", "1", "--control-flow", mixed)
        self.assertEqual(1, res_b1.returncode)
        b1_findings = json.loads(res_b1.stdout)["findings"]
        self.assertEqual(["trap_cycle"], [f["code"] for f in b1_findings])
        self.assertEqual(1, b1_findings[0]["block_index"])

        res_b2 = self.run_cli("--json", "--block-index", "2", "--control-flow", mixed)
        self.assertEqual(0, res_b2.returncode, res_b2.stdout + res_b2.stderr)
        self.assertEqual([], json.loads(res_b2.stdout)["findings"])

        res_b0 = self.run_cli("--json", "--block-index", "0", "--control-flow", mixed)
        self.assertEqual(1, res_b0.returncode)
        b0_findings = json.loads(res_b0.stdout)["findings"]
        self.assertEqual(["trap_cycle"], [f["code"] for f in b0_findings])
        self.assertEqual(0, b0_findings[0]["block_index"])

        exitable_cycle = self.write(
            "exitable_cycle.md",
            """
```mermaid
flowchart LR
  Api --> Service --> Repo --> Api
  Service --> Cache
```
""",
        )
        res_combo_exit = self.run_cli(
            "--json", "--acyclic", "--control-flow", exitable_cycle
        )
        self.assertEqual(1, res_combo_exit.returncode)
        self.assertEqual(
            ["dependency_cycle"],
            [f["code"] for f in json.loads(res_combo_exit.stdout)["findings"]],
        )

        trap_doc = self.write(
            "trap_combo.md",
            """
```mermaid
flowchart TD
  Entry --> LoopA --> LoopB --> LoopA
```
""",
        )
        res_combo_trap = self.run_cli("--json", "--acyclic", "--control-flow", trap_doc)
        self.assertEqual(1, res_combo_trap.returncode)
        combo_codes = {f["code"] for f in json.loads(res_combo_trap.stdout)["findings"]}
        self.assertEqual({"trap_cycle", "dependency_cycle"}, combo_codes)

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

    def test_acyclic_cli_flag(self) -> None:
        cyclic_doc = self.write(
            "deps.md",
            """
```mermaid
flowchart LR
  Api --> Service --> Repo --> Api
  Service --> Cache
```
""",
        )
        res_cyclic = self.run_cli("--json", "--acyclic", cyclic_doc)
        self.assertEqual(1, res_cyclic.returncode)
        payload = json.loads(res_cyclic.stdout)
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
                "checked",
                "skipped_diagram_type",
                "skipped_diagram_type",
                "checked",
                "checked",
                "checked",
            ],
            statuses,
        )

        res_idx_skip = self.run_cli("--block-index", "0", doc)
        self.assertEqual(2, res_idx_skip.returncode)
        self.assertIn("unsupported diagram type", res_idx_skip.stderr)

        res_idx_ok = self.run_cli("--json", "--block-index", "6", doc)
        self.assertEqual(0, res_idx_ok.returncode, res_idx_ok.stdout)
        self.assertEqual(1, len(json.loads(res_idx_ok.stdout)["blocks"]))

    def test_raw_mmd_stdin_and_empty_markdown(self) -> None:
        mmd = self.write(
            "raw.mmd",
            """%% leading comment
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

        bad_cases: list[tuple[list[str], str]] = [
            (["--block-index", "-1", str(real_doc)], "must be >= 0"),
            (["--block-index", "5", str(real_doc)], "out of range"),
        ]
        for flags, expected in bad_cases:
            with self.subTest(flags=flags):
                res = self.run_cli(*flags)
                self.assertEqual(2, res.returncode, res.stdout + res.stderr)
                self.assertIn(expected, res.stderr)

        empty_mmd = self.write("empty.mmd", "%% only comments\n")
        res_empty_mmd = self.run_cli(empty_mmd)
        self.assertEqual(2, res_empty_mmd.returncode)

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
        standalone_dir = self.root / "isolated"
        standalone_dir.mkdir(parents=True)
        for name in ("check_mermaid.py", "_preflight_io.py", "_mermaid_models.py"):
            (standalone_dir / name).write_text(
                (SCRIPT.parent / name).read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        standalone = standalone_dir / "check_mermaid.py"
        doc = self.write(
            "standalone.md",
            "```mermaid\nflowchart TD\n  A --> B\n```\n",
        )
        res = self.run_cli("--json", doc, script=standalone)
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        self.assertIs(json.loads(res.stdout)["ok"], True)

    def test_erd_and_class_diagram_structural_lints(self) -> None:
        bad = self.write(
            "bad_models.md",
            """
```mermaid
erDiagram
  INVOICE }o--o{ CUSTOMER
  ORDER_BUYER_LINK ||--o{ CUSTOMER
  INVOICE["Customer Invoice"] {
    list~string~ tags
    string invoice_id PK
    int invoice_id
  }
  INVOICE {
    string[] extra
  }
```

```mermaid
classDiagram
  class OrderItemMapping {
    +string order_id
    +int order_id
    +getTotal() int
  }
  class OrderItemMapping {
    +string extra
  }
  class Order
  OrderItemMapping --> Order
```
""",
        )
        res_bad = self.run_cli("--json", bad)
        self.assertEqual(1, res_bad.returncode)
        findings = json.loads(res_bad.stdout)["findings"]
        codes = [f["code"] for f in findings]
        self.assertEqual(1, codes.count("erd_many_to_many"), findings)
        self.assertEqual(2, codes.count("erd_unlabeled_relationship"), findings)
        self.assertEqual(2, codes.count("erd_type_conflict"), findings)
        self.assertEqual(2, codes.count("erd_duplicate_entity"), findings)
        self.assertEqual(1, codes.count("class_unlabeled_association"), findings)

        # Conceptual ERD with plain attributes (no PK/FK keys) allows many-to-many by default.
        conceptual_m2m = self.write(
            "conceptual_m2m.md",
            """
```mermaid
erDiagram
  BOOKING }o--o{ PASSENGER : carries
  BOOKING {
    string reference_code "PK in legacy notes"
    date travel_date
  }
  PASSENGER {
    string full_name
  }
```
""",
        )
        self.assertEqual(0, self.run_cli("--json", conceptual_m2m).returncode)
        res_conc_norm = self.run_cli("--json", "--normalized-erd", conceptual_m2m)
        self.assertEqual(1, res_conc_norm.returncode)
        self.assertEqual(
            ["erd_many_to_many"],
            [f["code"] for f in json.loads(res_conc_norm.stdout)["findings"]],
        )

        good = self.write(
            "good_models.md",
            """
```mermaid
erDiagram
  CONVERSION_ATTRIBUTION }o--o{ SEAT_MAP : maps_click_to
  NETWORK_BRIDGE ||--o{ SEAT_MAP : routes_for
```

```mermaid
erDiagram
  INVOICE ||--o{ INVOICE_LINE : contains
  CUSTOMER ||--o{ INVOICE_LINE : billed_in
  CONVERSION_ATTRIBUTION ||--o{ CUSTOM_LINK : references
  INVOICE["Customer Invoice"] {
    string invoice_id PK
    list~string~ tags
  }
  INVOICE_LINE {
    string invoice_id PK,FK
    string customer_id PK,FK
  }
```

```mermaid
classDiagram
  class Document
  class CustomsDeclaration
  class FieldMapping
  Document <|-- CustomsDeclaration
  CustomsDeclaration *-- Document
```
""",
        )
        res_good = self.run_cli("--json", good)
        self.assertEqual(0, res_good.returncode, res_good.stdout)

        res_norm = self.run_cli("--json", "--normalized-erd", good)
        self.assertEqual(1, res_norm.returncode)
        norm_codes = [f["code"] for f in json.loads(res_norm.stdout)["findings"]]
        self.assertEqual(["erd_many_to_many"], norm_codes)

    def test_c4_context_birel_check_and_cross_domain_near_misses(self) -> None:
        # Cross-domain near-miss 1: e-commerce checkout (unidirectional Rel + quoted "BiRel")
        commerce = self.write(
            "commerce.md",
            """
```mermaid
C4Context
  UpdateLayoutConfig($c4ShapeInRow="3")
  Person(shopper, "Shopper")
  System(checkout, "Checkout service", "Handles cart and BiRel-free payment routing")
  System_Ext(psp, "Payment gateway")
  Rel(shopper, checkout, "Submits order")
  Rel_D(checkout, psp, "Authorises card payment")
```
""",
        )
        # Cross-domain near-miss 2: hospital appointment scheduling (with multiline string + Rel_Neighbor)
        clinic = self.write(
            "clinic.md",
            """
```mermaid
C4Context
  Person(patient, "Patient")
  System(booking, "Clinic scheduler", "Line 1
BiRel(patient, booking, 'literal text inside multiline string')
Line 3")
  SystemDb_Ext(ehr, "Hospital EHR")
  %% BiRel(patient, booking, "commented out")
  Rel(patient, booking, "Requests appointment slot")
  Rel_Neighbor(booking, ehr, "Reads clinic availability")
```
""",
        )
        # Failing C4Context with BiRel, BiRel_D, BiRel_Neighbor, and BiRelIndex
        bad_c4 = self.write(
            "bad_c4.md",
            """
```mermaid
C4Context
  Person(operator, "Operator")
  System(core, "Core platform")
  System_Ext(feed, "External feed")
  BiRel(operator, core, "Syncs state")
  BiRel_D(core, feed, "Exchanges messages")
  BiRel_Neighbor(operator, feed, "Monitors directly")
  BiRelIndex(1, core, feed, "Indexed link")
```
""",
        )
        res_multi_ok = self.run_cli("--json", commerce, clinic)
        self.assertEqual(
            0, res_multi_ok.returncode, res_multi_ok.stdout + res_multi_ok.stderr
        )
        ok_payload = json.loads(res_multi_ok.stdout)
        self.assertIs(ok_payload["ok"], True)
        self.assertEqual(2, len(ok_payload["files"]))
        self.assertEqual(3, ok_payload["files"][0]["blocks"][0]["node_count"])
        self.assertEqual(2, ok_payload["files"][0]["blocks"][0]["edge_count"])

        res_bad = self.run_cli("--json", bad_c4)
        self.assertEqual(1, res_bad.returncode)
        bad_payload = json.loads(res_bad.stdout)
        self.assertIs(bad_payload["ok"], False)
        self.assertEqual(
            [
                "c4_bidirectional_rel",
                "c4_bidirectional_rel",
                "c4_bidirectional_rel",
                "c4_bidirectional_rel",
            ],
            [f["code"] for f in bad_payload["findings"]],
        )
        self.assertEqual(
            ["BiRel", "BiRel_D", "BiRel_Neighbor", "BiRelIndex"],
            [f["witness"]["macro"] for f in bad_payload["findings"]],
        )

        # Multi-file batching: mixed pass + fail text and JSON modes
        res_mixed_txt = self.run_cli(commerce, bad_c4)
        self.assertEqual(1, res_mixed_txt.returncode)
        self.assertIn(f"PASS {commerce}", res_mixed_txt.stdout)
        self.assertIn("c4_bidirectional_rel", res_mixed_txt.stdout)

        res_mixed_json = self.run_cli("--json", commerce, bad_c4)
        self.assertEqual(1, res_mixed_json.returncode)
        mixed_payload = json.loads(res_mixed_json.stdout)
        self.assertIs(mixed_payload["ok"], False)
        self.assertIs(mixed_payload["files"][0]["ok"], True)
        self.assertIs(mixed_payload["files"][1]["ok"], False)

        # --block-index with multiple paths and duplicate stdin both exit 2
        res_idx_multi = self.run_cli("--block-index", "0", commerce, clinic)
        self.assertEqual(2, res_idx_multi.returncode)
        self.assertIn("--block-index requires a single PATH", res_idx_multi.stderr)

        res_dup_stdin = self.run_cli("-", "-", stdin_text="flowchart LR\nA-->B\n")
        self.assertEqual(2, res_dup_stdin.returncode)
        self.assertIn("stdin ('-') may only be passed once", res_dup_stdin.stderr)


if __name__ == "__main__":
    unittest.main()
