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
                "skipped_diagram_type",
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

    def test_opaque_id_in_workflow_and_rfc_exemption(self) -> None:
        bad = self.write(
            "opaque.md",
            """
```mermaid
flowchart TD
  Start([Start]) --> D1{Meets ADR-002?}
  D1 -->|ADR-002| S1[Apply DESIGN-005]
  D1 -->|no| Fail[Stop]
  S1 --> Done[Done]
```

```mermaid
stateDiagram-v2
  [*] --> Open
  Open --> Closed : submit [ADR-003]
  Closed --> [*]
```
""",
        )
        res_bad = self.run_cli("--json", bad)
        self.assertEqual(1, res_bad.returncode)
        codes = [f["code"] for f in json.loads(res_bad.stdout)["findings"]]
        self.assertEqual(4, codes.count("opaque_id_in_workflow"))

        res_flag = self.run_cli("--json", "--allow-traceability-ids", bad)
        self.assertEqual(0, res_flag.returncode, res_flag.stdout)

        marked = self.write(
            "trace_marked.md",
            """
```mermaid
flowchart TD
  %% preflight:traceability-diagram
  Start([Start]) --> D1{Meets ADR-002?}
  D1 -->|yes| Done[Done]
  D1 -->|no| Fail[Stop]
```
""",
        )
        self.assertEqual(0, self.run_cli("--json", marked).returncode)

        good = self.write(
            "clear.md",
            """
```mermaid
flowchart TD
  Start([Start]) --> D1{Ledger coverage complete?}
  D1 -->|yes| S1["Canonicalize JSON (RFC-8785)"]
  D1 -->|no| S2["Verify SHA-256 (ADR-004)"]
  S1 --> S3["FxRateWorker (ADR-003)"]
  S2 --> S4["Fetch daily FX rates (ADR-003)"]
  S3 --> Done[Done]
  S4 --> Done
```
""",
        )
        res_good = self.run_cli("--json", good)
        self.assertEqual(0, res_good.returncode, res_good.stdout)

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
        self.assertEqual(2, codes.count("entity_wrapper_name"), findings)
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
  %% preflight:allow-entity-name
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

    def test_placeholder_labels_in_mermaid_workflows_and_approved_terms(self) -> None:
        bad = self.write(
            "bad_placeholders.md",
            """
```mermaid
flowchart TD
  Start([Start]) --> A["Split into Bucket A and Bucket B"]
  A -->|"Category 2"| Done["Publish Tier 1 output"]
```

```mermaid
stateDiagram-v2
  [*] --> Open
  Open --> Closed : escalate Tier 2
  Closed --> [*]
```
""",
        )
        res_bad = self.run_cli("--json", bad)
        self.assertEqual(1, res_bad.returncode)
        findings = json.loads(res_bad.stdout)["findings"]
        codes = [f["code"] for f in findings]
        self.assertEqual(5, codes.count("unapproved_placeholder_label"), findings)

        approved = self.write(
            "approved_placeholders.md",
            """
```mermaid
flowchart TD
  %% preflight:approved-terms Tier 1 capital, Category A; source=Basel-III
  Start([Start]) --> A["Measure Tier 1 capital under Category A"]
  A --> B["Write `bucket_a` column"]
  B --> Done[Done]
```
""",
        )
        res_app = self.run_cli("--json", approved)
        self.assertEqual(0, res_app.returncode, res_app.stdout)

        glossary = self.write(
            "glossary.md",
            "# Glossary\n\nTier 1, Tier 2, Bucket A, Bucket B, Category 2.\n",
        )
        res_glos = self.run_cli("--json", "--glossary", str(glossary), bad)
        self.assertEqual(0, res_glos.returncode, res_glos.stdout)

        # Multi-word glossary must NOT approve bare Tier 1 receipts
        multi_glos = self.write(
            "multi_glossary.md",
            "# Glossary\n\n- Tier 1 capital: core regulatory capital.\n",
        )
        bare_mermaid = self.write(
            "bare_tier.md",
            """
```mermaid
flowchart TD
  Start([Start]) --> A["Route Tier 1 receipts"]
  A --> Done["Publish Tier 1 capital"]
```
""",
        )
        res_bare = self.run_cli("--json", "--glossary", str(multi_glos), bare_mermaid)
        self.assertEqual(1, res_bare.returncode)
        bare_findings = json.loads(res_bare.stdout)["findings"]
        self.assertEqual(1, len(bare_findings), bare_findings)
        self.assertEqual("A", bare_findings[0]["witness"]["node"])

        # Markdown-string labels, subgraph titles, state aliases/descriptions, and Tier 0
        extended_bad = self.write(
            "extended_placeholders.md",
            """
```mermaid
flowchart TD
  subgraph S1["Wave 1 Bucket B"]
    Start([Start]) --> A["`Route to Bucket A and `bucket_a` for Tier 0`"]
    A -->|"`Category 2`"| Done[Done]
  end
```

```mermaid
stateDiagram-v2
  state "Tier 1 Review" as Review
  Review : Waiting for Bucket A
  [*] --> Review
  Review --> [*]
```
""",
        )
        res_ext = self.run_cli("--json", extended_bad)
        self.assertEqual(1, res_ext.returncode)
        ext_findings = json.loads(res_ext.stdout)["findings"]
        ext_placeholders = [f["witness"]["placeholder"] for f in ext_findings]
        self.assertEqual(
            [
                "Wave 1",
                "Bucket B",
                "Bucket A",
                "Tier 0",
                "Category 2",
                "Tier 1",
                "Bucket A",
            ],
            ext_placeholders,
            ext_findings,
        )

        # Pre-header approved-terms comment and prefix-qualified terms
        pre_header = self.write(
            "pre_header_approved.md",
            """
```mermaid
%% preflight:approved-terms Common Equity Tier 1, Additional Tier 1; source=Basel-III
flowchart TD
  Start([Start]) --> A["Compute Common Equity Tier 1 and Additional Tier 1"]
  A --> Done[Done]
```
""",
        )
        res_pre = self.run_cli("--json", pre_header)
        self.assertEqual(0, res_pre.returncode, res_pre.stdout)

        # Repeated --glossary flags and error paths (missing, symlink, non-UTF8 -> exit 2)
        glos_a = self.write("glos_a.md", "- Common Equity Tier 1: core capital.\n")
        glos_b = self.write("glos_b.md", "- Additional Tier 1: hybrid capital.\n")
        no_comment = self.write(
            "no_comment_prefix.md",
            """
```mermaid
flowchart TD
  Start([Start]) --> A["Compute Common Equity Tier 1 and Additional Tier 1"]
  A --> Done[Done]
```
""",
        )
        res_rep = self.run_cli(
            "--json",
            "--glossary",
            str(glos_a),
            "--glossary",
            str(glos_b),
            no_comment,
        )
        self.assertEqual(0, res_rep.returncode, res_rep.stdout)

        missing_g = self.root / "missing_glossary.md"
        symlink_g = self.root / "symlink_glossary.md"
        symlink_g.symlink_to(glos_a)
        bad_utf8_g = self.root / "bad_utf8_glossary.md"
        bad_utf8_g.write_bytes(b"\xff\xfe\x00")
        for bad_g in (missing_g, symlink_g, bad_utf8_g):
            res_err = self.run_cli("--glossary", str(bad_g), pre_header)
            self.assertEqual(2, res_err.returncode, f"{bad_g}: {res_err.stderr}")


if __name__ == "__main__":
    unittest.main()
