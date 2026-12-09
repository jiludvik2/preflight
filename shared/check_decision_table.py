#!/usr/bin/env python3
"""Deterministically compile Markdown decision tables and verify them with Z3."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
from pathlib import Path
import shutil
import subprocess as subprocess
import sys
from typing import Any

_SHARED_DIR = Path(__file__).resolve().parent
if str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from _dt_model import (  # noqa: E402
    DEFAULT_TIMEOUT_MS,
    MAX_BYTES as MAX_BYTES,
    BoolDomain,
    DecisionTable,
    Domain,
    InputError as InputError,
    IntDomain,
    SolverError as SolverError,
    TableFinding,
    TriDomain,
    _read_source_text as _read_source_text_impl,
    read_regular_text as _read_regular_text_impl,
    read_stdin_text as _read_stdin_text_impl,
)
from _dt_parse import parse_tables as parse_tables  # noqa: E402
from _dt_smt import (  # noqa: E402
    emit_smt2 as emit_smt2,
    verify_table as _verify_table_impl,
)


def read_regular_text(path: Path) -> str:
    """Read UTF-8 text from a regular, non-symlink file within MAX_BYTES."""
    return _read_regular_text_impl(path, max_bytes=MAX_BYTES)


def read_stdin_text() -> str:
    """Read UTF-8 text from standard input within MAX_BYTES."""
    return _read_stdin_text_impl(max_bytes=MAX_BYTES)


def _read_source_text(source: str) -> str:
    return _read_source_text_impl(source, max_bytes=MAX_BYTES)


def verify_table(
    table: DecisionTable, *, timeout_ms: int = DEFAULT_TIMEOUT_MS
) -> list[TableFinding]:
    """Run Z3 satisfiability, policy, and completeness checks on one decision table."""
    return _verify_table_impl(table, timeout_ms=timeout_ms, run_process=subprocess.run)


def _format_domain(domain: Domain) -> str:
    if isinstance(domain, BoolDomain):
        return "bool"
    if isinstance(domain, TriDomain):
        return "tri"
    if isinstance(domain, IntDomain):
        if domain.lo is None and domain.hi is None:
            return "int"
        lo_str = "" if domain.lo is None else str(domain.lo)
        hi_str = "" if domain.hi is None else str(domain.hi)
        return f"int({lo_str}..{hi_str})"
    return f"enum({', '.join(domain.values)})"


def _finding_to_dict(finding: TableFinding) -> dict[str, Any]:
    return {
        "table_index": finding.table_index,
        "line": finding.line,
        "code": finding.code,
        "message": finding.message,
        "witness": finding.witness,
    }


def _format_json_report(
    source: str,
    reports: Sequence[tuple[DecisionTable, list[TableFinding]]],
) -> str:
    all_findings = [f for _, findings in reports for f in findings]
    ok = not all_findings
    payload: dict[str, Any] = {
        "ok": ok,
        "status": "verified" if ok else "failed",
        "path": source,
        "tables": [
            {
                "table_index": table.table_index,
                "header_line": table.header_line,
                "hit_policy": table.hit_policy,
                "inputs": [
                    {"name": col.name, "domain": _format_domain(col.domain)}
                    for col in table.inputs
                ],
                "outputs": list(table.outputs),
                "row_count": len(table.rows),
                "findings": [_finding_to_dict(f) for f in findings],
            }
            for table, findings in reports
        ],
        "findings": [_finding_to_dict(f) for f in all_findings],
    }
    return json.dumps(payload, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        metavar="PATH",
        help="Markdown file path or '-' for standard input",
    )
    parser.add_argument(
        "--hit-policy",
        choices=("unique", "first", "all"),
        default=None,
        help="override table hit policy (default: comment metadata or 'unique')",
    )
    parser.add_argument(
        "--inputs",
        dest="inputs_spec",
        default=None,
        help="override input column domains (e.g. 'member:bool,age:int(0..120)')",
    )
    parser.add_argument(
        "--outputs",
        dest="outputs_spec",
        default=None,
        help="comma-separated output column names",
    )
    parser.add_argument(
        "--table-index",
        type=int,
        default=None,
        help="0-based index of a single Markdown table to verify",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit JSON verification report",
    )
    parser.add_argument(
        "--emit-smt2",
        action="store_true",
        help="emit deterministic SMT-LIB2 scripts to stdout without invoking z3",
    )
    parser.add_argument(
        "--timeout-ms",
        type=int,
        default=DEFAULT_TIMEOUT_MS,
        help=f"per-query Z3 timeout in milliseconds (default: {DEFAULT_TIMEOUT_MS})",
    )
    args = parser.parse_args(argv)

    try:
        if args.timeout_ms < 1:
            raise InputError(f"--timeout-ms must be >= 1, got {args.timeout_ms}")
        if args.table_index is not None and args.table_index < 0:
            raise InputError(f"--table-index must be >= 0, got {args.table_index}")
        text = _read_source_text(args.path)
        tables = parse_tables(
            text,
            hit_policy=args.hit_policy,
            inputs_spec=args.inputs_spec,
            outputs_spec=args.outputs_spec,
            table_index=args.table_index,
        )
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.emit_smt2:
        sys.stdout.write(emit_smt2(tables))
        return 0

    if shutil.which("z3") is None:
        if args.as_json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "status": "unavailable",
                        "error": "z3 executable not found on PATH",
                        "path": args.path,
                        "tables": [],
                        "findings": [],
                    },
                    indent=2,
                )
            )
        else:
            print("error: z3 executable not found on PATH", file=sys.stderr)
        return 2

    reports: list[tuple[DecisionTable, list[TableFinding]]] = []
    try:
        for table in tables:
            findings = verify_table(table, timeout_ms=args.timeout_ms)
            reports.append((table, findings))
    except (InputError, SolverError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.as_json:
        print(_format_json_report(args.path, reports))
    else:
        for table, findings in reports:
            if not findings:
                print(
                    f"PASS {args.path} (table {table.table_index}: "
                    f"{table.hit_policy}, {len(table.rows)} rows)"
                )
            else:
                for finding in findings:
                    loc = (
                        f"{args.path}:{finding.line}"
                        if finding.line is not None
                        else args.path
                    )
                    witness_suffix = (
                        f" witness={json.dumps(finding.witness, sort_keys=True)}"
                        if finding.witness is not None
                        else ""
                    )
                    print(
                        f"{loc}: [{finding.code}] (table {finding.table_index}) "
                        f"{finding.message}{witness_suffix}"
                    )

    return 0 if all(not findings for _, findings in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
