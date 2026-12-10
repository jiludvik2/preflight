#!/usr/bin/env python3
"""Mechanically verify Markdown decision tables for overlap, shadowing, and completeness."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

_SHARED_DIR = Path(__file__).resolve().parent
if str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from _dt_model import (  # noqa: E402
    DEFAULT_MAX_STEPS as DEFAULT_MAX_STEPS,
    DEFAULT_TIMEOUT_MS as DEFAULT_TIMEOUT_MS,
    MAX_BYTES as MAX_BYTES,
    BoolDomain as BoolDomain,
    ColumnSpec as ColumnSpec,
    DecisionRow as DecisionRow,
    DecisionTable as DecisionTable,
    Domain as Domain,
    EnumDomain as EnumDomain,
    HitPolicy as HitPolicy,
    InputError as InputError,
    IntDomain as IntDomain,
    TableFinding as TableFinding,
    TableResult as TableResult,
    TriDomain as TriDomain,
    read_source_text,
)
from _dt_parse import _validate_hit_policy, parse_tables as parse_tables  # noqa: E402
from _dt_solve import emit_smt2 as emit_smt2, verify_table as verify_table  # noqa: E402


def _domain_label(domain: Domain) -> str:
    if isinstance(domain, BoolDomain):
        return "bool"
    if isinstance(domain, TriDomain):
        return "tri"
    if isinstance(domain, IntDomain):
        if domain.lo is None and domain.hi is None:
            return "int"
        lo_s = "" if domain.lo is None else str(domain.lo)
        hi_s = "" if domain.hi is None else str(domain.hi)
        return f"int({lo_s}..{hi_s})"
    return f"enum({', '.join(domain.values)})"


def _finding_to_dict(finding: TableFinding) -> dict[str, object]:
    payload: dict[str, object] = {
        "table_index": finding.table_index,
        "line": finding.line,
        "code": finding.code,
        "message": finding.message,
    }
    if finding.witness is not None:
        payload["witness"] = finding.witness
    return payload


def _emit_json(
    source: str, results: list[TableResult], *, error: str | None = None
) -> None:
    all_findings = [f for r in results for f in r.findings]
    ok = error is None and not all_findings
    payload: dict[str, object] = {
        "ok": ok,
        "status": "error" if error is not None else ("verified" if ok else "failed"),
        "path": source,
        "tables": [
            {
                "table_index": r.table.table_index,
                "header_line": r.table.header_line,
                "hit_policy": r.table.hit_policy,
                "inputs": [
                    {"name": col.name, "domain": _domain_label(col.domain)}
                    for col in r.table.inputs
                ],
                "outputs": list(r.table.outputs),
                "row_count": len(r.table.rows),
                "findings": [_finding_to_dict(f) for f in r.findings],
            }
            for r in results
        ],
        "findings": [_finding_to_dict(f) for f in all_findings],
    }
    if error is not None:
        payload["error"] = error
    print(json.dumps(payload, indent=2))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", metavar="PATH", help="Markdown file or '-' for stdin")
    parser.add_argument(
        "--table-index", type=int, default=None, help="0-based table index"
    )
    parser.add_argument(
        "--hit-policy", default=None, help="override policy (unique|first|all)"
    )
    parser.add_argument("--inputs", default=None, help="override input column domains")
    parser.add_argument(
        "--outputs", default=None, help="override comma-separated output columns"
    )
    parser.add_argument(
        "--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS, help="solver timeout ms"
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=DEFAULT_MAX_STEPS,
        help="maximum solver DFS steps",
    )
    parser.add_argument(
        "--emit-smt2", action="store_true", help="emit SMT-LIB2 without checking"
    )
    parser.add_argument(
        "--json", dest="as_json", action="store_true", help="emit JSON report"
    )
    return parser


def _fail_input(source: str, message: str, *, as_json: bool) -> int:
    if as_json:
        _emit_json(source, [], error=message)
    else:
        print(f"error: {message}", file=sys.stderr)
    return 2


def _emit_text(source: str, results: list[TableResult]) -> None:
    for res in results:
        if not res.findings:
            print(
                f"PASS {source} [table {res.table.table_index}, hit_policy={res.table.hit_policy}]"
            )
        for f in res.findings:
            loc = f"{source}:{f.line}" if f.line is not None else source
            wit = (
                f" witness={json.dumps(asdict(f)['witness'], sort_keys=True)}"
                if f.witness is not None
                else ""
            )
            print(f"{loc}: [{f.code}] {f.message}{wit}")


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    for flag, value in (
        ("--timeout-ms", args.timeout_ms),
        ("--max-steps", args.max_steps),
    ):
        if value < 0:
            return _fail_input(
                args.source,
                f"invalid {flag} {value}: must be >= 0",
                as_json=args.as_json,
            )
    try:
        hit_policy = (
            _validate_hit_policy(args.hit_policy, None)
            if args.hit_policy is not None
            else None
        )
        text = read_source_text(args.source)
        tables = parse_tables(
            text,
            hit_policy=hit_policy,
            inputs_spec=args.inputs,
            outputs_spec=args.outputs,
            table_index=args.table_index,
        )
        if args.emit_smt2:
            sys.stdout.write(emit_smt2(tables))
            return 0
        results = [
            TableResult(
                table=t,
                findings=tuple(
                    verify_table(
                        t, timeout_ms=args.timeout_ms, max_steps=args.max_steps
                    )
                ),
            )
            for t in tables
        ]
    except InputError as error:
        return _fail_input(args.source, str(error), as_json=args.as_json)
    if args.as_json:
        _emit_json(args.source, results)
    else:
        _emit_text(args.source, results)
    return 1 if any(r.findings for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
