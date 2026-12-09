"""SMT-LIB2 compilation, Z3 batch runner, and decision-table verification."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import re
import subprocess
from typing import Any

from _dt_model import (
    _INT_LITERAL_RE,
    DEFAULT_TIMEOUT_MS,
    AllOf,
    BoolDomain,
    CellPred,
    ColumnSpec,
    DecisionTable,
    Domain,
    Eq,
    InputError,
    IntCmp,
    IntDomain,
    IntRange,
    Neq,
    OneOf,
    SmtVerdict,
    SolverError,
    TableFinding,
    TriDomain,
    Wildcard,
    _CompiledTable,
    _SmtCheck,
)

_RunProcessFn = Callable[..., subprocess.CompletedProcess[str]]


def _smt_int(value: int) -> str:
    return f"(- {-value})" if value < 0 else str(value)


def _smt_slug(name: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name).strip("_")
    return cleaned[:24] if cleaned else fallback


def _compile_pred(
    var: str, domain: Domain, pred: CellPred, enum_map: dict[str, str]
) -> str:
    if isinstance(pred, Wildcard):
        return "true"
    if isinstance(pred, AllOf):
        parts = [_compile_pred(var, domain, sub, enum_map) for sub in pred.predicates]
        if len(parts) == 1:
            return parts[0]
        return f"(and {' '.join(parts)})"
    if isinstance(pred, Eq):
        if isinstance(domain, BoolDomain):
            return f"(= {var} {pred.value})"
        if isinstance(domain, TriDomain):
            return f"(= {var} tri_{pred.value})"
        if isinstance(domain, IntDomain):
            return f"(= {var} {_smt_int(int(pred.value))})"
        return f"(= {var} {enum_map[pred.value]})"
    if isinstance(pred, Neq):
        eq_expr = _compile_pred(var, domain, Eq(value=pred.value), enum_map)
        return f"(not {eq_expr})"
    if isinstance(pred, OneOf):
        clauses = [
            _compile_pred(var, domain, Eq(value=val), enum_map) for val in pred.values
        ]
        if len(clauses) == 1:
            return clauses[0]
        return f"(or {' '.join(clauses)})"
    if isinstance(pred, IntCmp):
        lit = _smt_int(pred.value)
        if pred.op == "=":
            return f"(= {var} {lit})"
        if pred.op == "!=":
            return f"(not (= {var} {lit}))"
        return f"({pred.op} {var} {lit})"
    if isinstance(pred, IntRange):
        return f"(and (<= {_smt_int(pred.lo)} {var}) (<= {var} {_smt_int(pred.hi)}))"
    raise AssertionError(f"unhandled predicate: {pred!r}")


def _compile_table_context(table: DecisionTable) -> _CompiledTable:
    preamble: list[str] = ["(set-logic ALL)"]
    domain_assertions: list[str] = []
    col_vars: list[str] = []
    var_to_col: dict[str, ColumnSpec] = {}
    enum_to_ctor: list[dict[str, str]] = []
    ctor_to_enum: dict[str, str] = {}

    if any(isinstance(col.domain, TriDomain) for col in table.inputs):
        preamble.append("(declare-datatypes () ((Tri tri_true tri_false tri_unknown)))")

    for idx, col in enumerate(table.inputs):
        var = f"c_{idx}_{_smt_slug(col.name, 'col')}"
        col_vars.append(var)
        var_to_col[var] = col
        dom = col.domain
        if isinstance(dom, BoolDomain):
            preamble.append(f"(declare-const {var} Bool)")
            enum_to_ctor.append({})
        elif isinstance(dom, TriDomain):
            preamble.append(f"(declare-const {var} Tri)")
            enum_to_ctor.append({})
        elif isinstance(dom, IntDomain):
            preamble.append(f"(declare-const {var} Int)")
            if dom.lo is not None:
                domain_assertions.append(f"(assert (<= {_smt_int(dom.lo)} {var}))")
            if dom.hi is not None:
                domain_assertions.append(f"(assert (<= {var} {_smt_int(dom.hi)}))")
            enum_to_ctor.append({})
        else:
            sort_name = f"Enum_{idx}"
            val_map: dict[str, str] = {}
            ctors: list[str] = []
            for v_idx, val in enumerate(dom.values):
                ctor = f"e_{idx}_{v_idx}_{_smt_slug(val, 'v')}"
                val_map[val] = ctor
                ctor_to_enum[ctor] = val
                ctors.append(ctor)
            preamble.append(f"(declare-datatypes () (({sort_name} {' '.join(ctors)})))")
            preamble.append(f"(declare-const {var} {sort_name})")
            enum_to_ctor.append(val_map)

    row_exprs: list[str] = []
    for row in table.rows:
        col_exprs = [
            _compile_pred(col_vars[i], col.domain, row.inputs[i], enum_to_ctor[i])
            for i, col in enumerate(table.inputs)
        ]
        if len(col_exprs) == 1:
            row_exprs.append(col_exprs[0])
        else:
            row_exprs.append(f"(and {' '.join(col_exprs)})")

    return _CompiledTable(
        table=table,
        preamble=tuple(preamble),
        domain_assertions=tuple(domain_assertions),
        col_vars=tuple(col_vars),
        var_to_col=var_to_col,
        enum_to_ctor=tuple(enum_to_ctor),
        ctor_to_enum=ctor_to_enum,
        row_exprs=tuple(row_exprs),
    )


@dataclass(frozen=True)
class _PendingWitnessFinding:
    query: _SmtCheck
    line: int | None
    code: str
    message: str
    unknown_message: str


def _first_prefix_defs(n_rows: int) -> tuple[str, ...]:
    if n_rows < 2:
        return ()
    defs = ["(define-fun _prefix_0 () Bool _row_0)"]
    for k in range(1, n_rows - 1):
        defs.append(f"(define-fun _prefix_{k} () Bool (or _prefix_{k - 1} _row_{k}))")
    return tuple(defs)


def _format_smt_batch(
    ctx: _CompiledTable,
    checks: Sequence[_SmtCheck],
    *,
    timeout_ms: int | None = None,
    extra_defs: Sequence[str] = (),
    include_get_value: bool = False,
    include_labels: bool = False,
) -> str:
    lines: list[str] = []
    if timeout_ms is not None:
        lines.append(f"(set-option :timeout {timeout_ms})")
    lines.extend(ctx.preamble)
    lines.extend(ctx.domain_assertions)
    for i, expr in enumerate(ctx.row_exprs):
        lines.append(f"(define-fun _row_{i} () Bool {expr})")
    lines.extend(extra_defs)
    for check in checks:
        if include_labels and check.label:
            lines.append(f"; {check.label}")
        lines.append("(push 1)")
        lines.extend(check.assertions)
        lines.append("(check-sat)")
        if include_get_value:
            lines.append(f"(get-value ({' '.join(ctx.col_vars)}))")
        lines.append("(pop 1)")
    return "\n".join(lines) + "\n"


def _build_all_checks(ctx: _CompiledTable) -> list[_SmtCheck]:
    table = ctx.table
    checks: list[_SmtCheck] = []
    for i, row in enumerate(table.rows):
        checks.append(
            _SmtCheck(
                kind="row_sat",
                label=f"table {table.table_index} row {row.row_num} premise sat",
                line=row.line,
                assertions=(f"(assert _row_{i})",),
            )
        )

    n_rows = len(table.rows)
    if table.hit_policy == "unique":
        for i in range(n_rows):
            for j in range(i + 1, n_rows):
                checks.append(
                    _SmtCheck(
                        kind="overlap",
                        label=(
                            f"table {table.table_index} rows {table.rows[i].row_num} "
                            f"and {table.rows[j].row_num} overlap"
                        ),
                        line=table.rows[j].line,
                        assertions=(f"(assert (and _row_{i} _row_{j}))",),
                    )
                )
    elif table.hit_policy == "first":
        for k in range(1, n_rows):
            checks.append(
                _SmtCheck(
                    kind="shadowed_row",
                    label=(
                        f"table {table.table_index} row {table.rows[k].row_num} reachability"
                    ),
                    line=table.rows[k].line,
                    assertions=(f"(assert (and _row_{k} (not _prefix_{k - 1})))",),
                )
            )
    elif table.hit_policy == "all":
        for i in range(n_rows):
            for j in range(i + 1, n_rows):
                if table.rows[i].outputs == table.rows[j].outputs:
                    continue
                checks.append(
                    _SmtCheck(
                        kind="conflicting_overlap",
                        label=(
                            f"table {table.table_index} rows {table.rows[i].row_num} "
                            f"and {table.rows[j].row_num} conflicting overlap"
                        ),
                        line=table.rows[j].line,
                        assertions=(f"(assert (and _row_{i} _row_{j}))",),
                    )
                )

    all_disj = (
        "_row_0"
        if n_rows == 1
        else f"(or {' '.join(f'_row_{i}' for i in range(n_rows))})"
    )
    checks.append(
        _SmtCheck(
            kind="gap",
            label=f"table {table.table_index} completeness",
            line=table.header_line,
            assertions=(f"(assert (not {all_disj}))",),
        )
    )
    return checks


def emit_smt2(tables: Sequence[DecisionTable]) -> str:
    """Emit deterministic SMT-LIB2 scripts for all checks across the given tables."""
    sections: list[str] = []
    for table in tables:
        ctx = _compile_table_context(table)
        extra_defs = (
            _first_prefix_defs(len(table.rows)) if table.hit_policy == "first" else ()
        )
        checks = _build_all_checks(ctx)
        sections.append(
            _format_smt_batch(
                ctx,
                checks,
                extra_defs=extra_defs,
                include_get_value=False,
                include_labels=True,
            )
        )
    return "\n(reset)\n\n".join(sections)


def _tokenize_sexpr(text: str) -> list[str]:
    tokens: list[str] = []
    idx = 0
    n = len(text)
    while idx < n:
        ch = text[idx]
        if ch.isspace():
            idx += 1
            continue
        if ch in ("(", ")"):
            tokens.append(ch)
            idx += 1
            continue
        if ch == "|":
            end = text.find("|", idx + 1)
            if end == -1:
                raise SolverError("unclosed quoted SMT symbol in Z3 output")
            tokens.append(text[idx : end + 1])
            idx = end + 1
            continue
        if ch == '"':
            buf = ['"']
            idx += 1
            while idx < n:
                c = text[idx]
                buf.append(c)
                if c == '"' and idx + 1 < n and text[idx + 1] == '"':
                    buf.append('"')
                    idx += 2
                    continue
                if c == '"':
                    idx += 1
                    break
                idx += 1
            else:
                raise SolverError("unclosed string literal in Z3 output")
            tokens.append("".join(buf))
            continue
        start = idx
        while idx < n and not text[idx].isspace() and text[idx] not in ("(", ")"):
            idx += 1
        tokens.append(text[start:idx])
    return tokens


def _parse_sexprs(text: str) -> list[Any]:
    tokens = _tokenize_sexpr(text)
    pos = 0

    def parse_one() -> Any:
        nonlocal pos
        if pos >= len(tokens):
            raise SolverError("unexpected end of Z3 S-expression")
        tok = tokens[pos]
        if tok == "(":
            pos += 1
            items: list[Any] = []
            while pos < len(tokens) and tokens[pos] != ")":
                items.append(parse_one())
            if pos >= len(tokens):
                raise SolverError("unclosed '(' in Z3 S-expression")
            pos += 1
            return items
        if tok == ")":
            raise SolverError("unexpected ')' in Z3 S-expression")
        pos += 1
        return tok

    exprs: list[Any] = []
    while pos < len(tokens):
        exprs.append(parse_one())
    return exprs


def _decode_witness(value_expr: Any, ctx: _CompiledTable) -> dict[str, str]:
    if not isinstance(value_expr, list):
        raise SolverError(
            f"expected S-expression list from get-value, got {value_expr!r}"
        )

    witness: dict[str, str] = {}
    for pair in value_expr:
        if not isinstance(pair, list) or len(pair) != 2:
            raise SolverError(f"malformed get-value entry {pair!r}")
        var_sym, raw_val = pair
        if not isinstance(var_sym, str) or var_sym not in ctx.var_to_col:
            raise SolverError(f"unexpected variable symbol {var_sym!r} in Z3 witness")
        col = ctx.var_to_col[var_sym]
        dom = col.domain
        if isinstance(dom, BoolDomain):
            if raw_val not in ("true", "false"):
                raise SolverError(f"unexpected Bool witness value {raw_val!r}")
            witness[col.name] = raw_val
        elif isinstance(dom, TriDomain):
            tri_map = {
                "tri_true": "true",
                "tri_false": "false",
                "tri_unknown": "unknown",
            }
            if not isinstance(raw_val, str) or raw_val not in tri_map:
                raise SolverError(f"unexpected Tri witness value {raw_val!r}")
            witness[col.name] = tri_map[raw_val]
        elif isinstance(dom, IntDomain):
            if (
                isinstance(raw_val, str)
                and _INT_LITERAL_RE.fullmatch(raw_val) is not None
            ):
                witness[col.name] = str(int(raw_val))
            elif (
                isinstance(raw_val, list)
                and len(raw_val) == 2
                and raw_val[0] == "-"
                and isinstance(raw_val[1], str)
                and raw_val[1].isdigit()
            ):
                witness[col.name] = str(-int(raw_val[1]))
            else:
                raise SolverError(f"unexpected Int witness value {raw_val!r}")
        else:
            if not isinstance(raw_val, str) or raw_val not in ctx.ctor_to_enum:
                raise SolverError(f"unexpected Enum witness value {raw_val!r}")
            witness[col.name] = ctx.ctor_to_enum[raw_val]

    expected_cols = [col.name for col in ctx.table.inputs]
    if set(witness.keys()) != set(expected_cols):
        raise SolverError(
            f"incomplete Z3 witness: expected {expected_cols!r}, got {list(witness.keys())!r}"
        )
    return {name: witness[name] for name in expected_cols}


def _parse_batch_results(
    exprs: Sequence[Any],
    expected_count: int,
    ctx: _CompiledTable,
    *,
    include_get_value: bool,
) -> list[tuple[SmtVerdict, dict[str, str] | None]]:
    idx = 0
    results: list[tuple[SmtVerdict, dict[str, str] | None]] = []
    for _ in range(expected_count):
        if idx >= len(exprs):
            raise SolverError(
                f"expected {expected_count} z3 verdicts, got {len(results)}"
            )
        verdict_raw = exprs[idx]
        idx += 1
        if verdict_raw not in ("sat", "unsat", "unknown"):
            raise SolverError(f"unexpected z3 verdict {verdict_raw!r}")
        verdict: SmtVerdict = verdict_raw
        witness: dict[str, str] | None = None
        if include_get_value and verdict == "sat":
            if idx >= len(exprs):
                raise SolverError(
                    "expected (get-value ...) output after sat, got end of output"
                )
            witness = _decode_witness(exprs[idx], ctx)
            idx += 1
        results.append((verdict, witness))
    if idx != len(exprs):
        raise SolverError(f"unexpected extra S-expressions from z3: {exprs[idx:]!r}")
    return results


def _run_z3_batch(
    ctx: _CompiledTable,
    checks: Sequence[_SmtCheck],
    *,
    timeout_ms: int,
    extra_defs: Sequence[str] = (),
    include_get_value: bool = False,
    run_process: _RunProcessFn = subprocess.run,
) -> list[tuple[SmtVerdict, dict[str, str] | None]]:
    if not checks:
        return []
    smt = _format_smt_batch(
        ctx,
        checks,
        timeout_ms=timeout_ms,
        extra_defs=extra_defs,
        include_get_value=include_get_value,
    )
    wall_timeout = max(30.0, (timeout_ms / 1000.0) * max(1, len(checks)) + 15.0)
    try:
        proc = run_process(
            ["z3", "-smt2", "-in"],
            input=smt,
            text=True,
            capture_output=True,
            check=False,
            timeout=wall_timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise SolverError(f"z3 timed out after {wall_timeout:.1f}s") from error
    except OSError as error:
        raise SolverError(f"failed to execute z3: {error}") from error

    combined_lines = (proc.stdout + "\n" + proc.stderr).splitlines()
    error_lines = [
        line.strip() for line in combined_lines if line.lstrip().startswith("(error")
    ]
    if proc.returncode != 0 or error_lines or proc.stderr.strip():
        detail = "; ".join(error_lines) or proc.stderr.strip() or proc.stdout.strip()
        raise SolverError(
            f"z3 exited with status {proc.returncode}: {detail or 'unknown solver error'}"
        )

    exprs = _parse_sexprs(proc.stdout)
    if not exprs:
        raise SolverError("z3 returned empty output")
    return _parse_batch_results(
        exprs, len(checks), ctx, include_get_value=include_get_value
    )


def _format_outputs(outputs: tuple[str, ...]) -> str:
    return ", ".join(outputs)


@dataclass(frozen=True)
class _Phase1Plan:
    checks: list[_SmtCheck]
    extra_defs: list[str]
    gap_idx: int
    guard_idx: int | None
    first_start_idx: int | None


def _append_all_policy_guard(
    table: DecisionTable,
    phase1_checks: list[_SmtCheck],
    extra_defs: list[str],
) -> int | None:
    groups: dict[tuple[str, ...], list[int]] = {}
    for i, row in enumerate(table.rows):
        groups.setdefault(row.outputs, []).append(i)
    if len(groups) < 2:
        return None
    for g, row_idxs in enumerate(groups.values()):
        grp_expr = (
            f"_row_{row_idxs[0]}"
            if len(row_idxs) == 1
            else f"(or {' '.join(f'_row_{idx}' for idx in row_idxs)})"
        )
        extra_defs.append(f"(define-fun _grp_{g} () Bool {grp_expr})")
    sum_terms = " ".join(f"(ite _grp_{g} 1 0)" for g in range(len(groups)))
    guard_idx = len(phase1_checks)
    phase1_checks.append(
        _SmtCheck(
            kind="all_guard",
            label="all_guard",
            line=table.header_line,
            assertions=(f"(assert (>= (+ {sum_terms}) 2))",),
        )
    )
    return guard_idx


def _build_phase1_plan(table: DecisionTable) -> _Phase1Plan:
    n_rows = len(table.rows)
    extra_defs: list[str] = []
    phase1_checks: list[_SmtCheck] = [
        _SmtCheck(
            kind="row_sat",
            label=f"row_{i}",
            line=row.line,
            assertions=(f"(assert _row_{i})",),
        )
        for i, row in enumerate(table.rows)
    ]

    all_disj = (
        "_row_0"
        if n_rows == 1
        else f"(or {' '.join(f'_row_{i}' for i in range(n_rows))})"
    )
    gap_idx = len(phase1_checks)
    phase1_checks.append(
        _SmtCheck(
            kind="gap",
            label="gap",
            line=table.header_line,
            assertions=(f"(assert (not {all_disj}))",),
        )
    )

    guard_idx: int | None = None
    first_start_idx: int | None = None
    if table.hit_policy == "unique" and n_rows >= 2:
        sum_terms = " ".join(f"(ite _row_{i} 1 0)" for i in range(n_rows))
        guard_idx = len(phase1_checks)
        phase1_checks.append(
            _SmtCheck(
                kind="unique_guard",
                label="unique_guard",
                line=table.header_line,
                assertions=(f"(assert (>= (+ {sum_terms}) 2))",),
            )
        )
    elif table.hit_policy == "first" and n_rows >= 2:
        extra_defs.extend(_first_prefix_defs(n_rows))
        first_start_idx = len(phase1_checks)
        for k in range(1, n_rows):
            phase1_checks.append(
                _SmtCheck(
                    kind="shadowed_row",
                    label=f"shadowed_{k}",
                    line=table.rows[k].line,
                    assertions=(f"(assert (and _row_{k} (not _prefix_{k - 1})))",),
                )
            )
    elif table.hit_policy == "all" and n_rows >= 2:
        guard_idx = _append_all_policy_guard(table, phase1_checks, extra_defs)

    return _Phase1Plan(
        checks=phase1_checks,
        extra_defs=extra_defs,
        gap_idx=gap_idx,
        guard_idx=guard_idx,
        first_start_idx=first_start_idx,
    )


def _collect_row_findings(
    table: DecisionTable,
    p1_results: Sequence[tuple[SmtVerdict, dict[str, str] | None]],
) -> tuple[list[TableFinding], set[int], set[int]]:
    row_findings: list[TableFinding] = []
    unsat_rows: set[int] = set()
    unknown_rows: set[int] = set()
    for i, row in enumerate(table.rows):
        verdict = p1_results[i][0]
        if verdict == "unsat":
            unsat_rows.add(i)
            row_findings.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row.line,
                    code="row_unsat",
                    message=f"row {row.row_num} premise is unsatisfiable",
                    witness=None,
                )
            )
        elif verdict == "unknown":
            unknown_rows.add(i)
            row_findings.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row.line,
                    code="unknown",
                    message=f"row {row.row_num} satisfiability returned unknown",
                    witness=None,
                )
            )
    return row_findings, unsat_rows, unknown_rows


def _collect_first_policy_slots(
    table: DecisionTable,
    p1_results: Sequence[tuple[SmtVerdict, dict[str, str] | None]],
    first_start_idx: int,
    unsat_rows: set[int],
    unknown_rows: set[int],
) -> list[TableFinding | _PendingWitnessFinding]:
    slots: list[TableFinding | _PendingWitnessFinding] = []
    for k in range(1, len(table.rows)):
        if k in unsat_rows or k in unknown_rows:
            continue
        verdict = p1_results[first_start_idx + (k - 1)][0]
        row_k = table.rows[k]
        if verdict == "unsat":
            slots.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row_k.line,
                    code="shadowed_row",
                    message=f"row {row_k.row_num} is unreachable (shadowed by earlier rows)",
                    witness=None,
                )
            )
        elif verdict == "unknown":
            slots.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row_k.line,
                    code="unknown",
                    message=f"reachability check for row {row_k.row_num} returned unknown",
                    witness=None,
                )
            )
    return slots


def _collect_overlap_policy_slots(
    ctx: _CompiledTable,
    table: DecisionTable,
    unsat_rows: set[int],
    *,
    timeout_ms: int,
    run_process: _RunProcessFn = subprocess.run,
) -> list[TableFinding | _PendingWitnessFinding]:
    is_unique = table.hit_policy == "unique"
    n_rows = len(table.rows)
    pairs = [
        (i, j)
        for i in range(n_rows)
        if i not in unsat_rows
        for j in range(i + 1, n_rows)
        if j not in unsat_rows
        and (is_unique or table.rows[i].outputs != table.rows[j].outputs)
    ]
    pair_checks = [
        _SmtCheck(
            kind="overlap" if is_unique else "conflicting_overlap",
            label=f"pair_{i}_{j}",
            line=table.rows[j].line,
            assertions=(f"(assert (and _row_{i} _row_{j}))",),
        )
        for i, j in pairs
    ]
    p2_results = _run_z3_batch(
        ctx,
        pair_checks,
        timeout_ms=timeout_ms,
        include_get_value=False,
        run_process=run_process,
    )
    slots: list[TableFinding | _PendingWitnessFinding] = []
    code = "overlap" if is_unique else "conflicting_overlap"
    kind_label = "overlap" if is_unique else "conflicting overlap"
    for (i, j), check, (verdict, _) in zip(pairs, pair_checks, p2_results, strict=True):
        row_i = table.rows[i]
        row_j = table.rows[j]
        unk_msg = f"{kind_label} check for rows {row_i.row_num} and {row_j.row_num} returned unknown"
        if verdict == "sat":
            if is_unique and row_i.outputs == row_j.outputs:
                detail = f"matching outputs ({_format_outputs(row_i.outputs)})"
            else:
                detail = (
                    f"conflicting outputs ({_format_outputs(row_i.outputs)} "
                    f"vs {_format_outputs(row_j.outputs)})"
                )
            msg = (
                f"rows {row_i.row_num} (line {row_i.line}) and "
                f"{row_j.row_num} (line {row_j.line}) overlap with {detail}"
            )
            slots.append(
                _PendingWitnessFinding(
                    query=check,
                    line=row_j.line,
                    code=code,
                    message=msg,
                    unknown_message=unk_msg,
                )
            )
        elif verdict == "unknown":
            slots.append(
                TableFinding(
                    table_index=table.table_index,
                    line=row_j.line,
                    code="unknown",
                    message=unk_msg,
                    witness=None,
                )
            )
    return slots


def _collect_gap_slots(
    table: DecisionTable,
    gap_check: _SmtCheck,
    comp_verdict: SmtVerdict,
) -> list[TableFinding | _PendingWitnessFinding]:
    if comp_verdict == "sat":
        return [
            _PendingWitnessFinding(
                query=gap_check,
                line=table.header_line,
                code="gap",
                message="table does not cover full input domain (completeness gap)",
                unknown_message="completeness check returned unknown",
            )
        ]
    if comp_verdict == "unknown":
        return [
            TableFinding(
                table_index=table.table_index,
                line=table.header_line,
                code="unknown",
                message="completeness check returned unknown",
                witness=None,
            )
        ]
    return []


def _resolve_pending_witnesses(
    ctx: _CompiledTable,
    table: DecisionTable,
    ordered_slots: Sequence[TableFinding | _PendingWitnessFinding],
    *,
    timeout_ms: int,
    run_process: _RunProcessFn = subprocess.run,
) -> list[TableFinding]:
    pending = [
        slot for slot in ordered_slots if isinstance(slot, _PendingWitnessFinding)
    ]
    resolved_pending: dict[int, TableFinding] = {}
    if pending:
        p3_results = _run_z3_batch(
            ctx,
            [slot.query for slot in pending],
            timeout_ms=timeout_ms,
            include_get_value=True,
            run_process=run_process,
        )
        for slot, (w_verdict, w_dict) in zip(pending, p3_results, strict=True):
            if w_verdict == "unknown":
                resolved_pending[id(slot)] = TableFinding(
                    table_index=table.table_index,
                    line=slot.line,
                    code="unknown",
                    message=slot.unknown_message,
                    witness=None,
                )
            elif w_verdict != "sat" or w_dict is None:
                raise SolverError(
                    f"z3 returned {w_verdict!r} while retrieving witness model"
                )
            else:
                resolved_pending[id(slot)] = TableFinding(
                    table_index=table.table_index,
                    line=slot.line,
                    code=slot.code,
                    message=slot.message,
                    witness=w_dict,
                )

    return [
        entry if isinstance(entry, TableFinding) else resolved_pending[id(entry)]
        for entry in ordered_slots
    ]


def verify_table(
    table: DecisionTable,
    *,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    run_process: _RunProcessFn = subprocess.run,
) -> list[TableFinding]:
    """Run Z3 satisfiability, policy, and completeness checks on one decision table."""
    if timeout_ms < 1:
        raise InputError(f"timeout_ms must be >= 1, got {timeout_ms}")

    ctx = _compile_table_context(table)
    plan = _build_phase1_plan(table)
    p1_results = _run_z3_batch(
        ctx,
        plan.checks,
        timeout_ms=timeout_ms,
        extra_defs=plan.extra_defs,
        include_get_value=False,
        run_process=run_process,
    )

    row_findings, unsat_rows, unknown_rows = _collect_row_findings(table, p1_results)

    policy_slots: list[TableFinding | _PendingWitnessFinding] = []
    if table.hit_policy == "first" and plan.first_start_idx is not None:
        policy_slots = _collect_first_policy_slots(
            table, p1_results, plan.first_start_idx, unsat_rows, unknown_rows
        )
    elif (
        table.hit_policy in ("unique", "all")
        and plan.guard_idx is not None
        and p1_results[plan.guard_idx][0] in ("sat", "unknown")
    ):
        policy_slots = _collect_overlap_policy_slots(
            ctx, table, unsat_rows, timeout_ms=timeout_ms, run_process=run_process
        )

    comp_slots = _collect_gap_slots(
        table, plan.checks[plan.gap_idx], p1_results[plan.gap_idx][0]
    )
    resolved_slots = _resolve_pending_witnesses(
        ctx,
        table,
        (*policy_slots, *comp_slots),
        timeout_ms=timeout_ms,
        run_process=run_process,
    )
    return [*row_findings, *resolved_slots]
