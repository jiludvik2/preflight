"""Pure-Python coordinate-compressed decision-table solver and SMT-LIB2 emitter."""

from __future__ import annotations

import operator
import re
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import assert_never

from _dt_model import (
    DEFAULT_MAX_STEPS,
    DEFAULT_TIMEOUT_MS,
    AllOf,
    BoolDomain,
    CellPred,
    ColumnSpec,
    DecisionTable,
    Domain,
    EnumDomain,
    Eq,
    FindingCode,
    IntCmp,
    IntCmpOp,
    IntDomain,
    IntRange,
    Neq,
    OneOf,
    TableFinding,
    TriDomain,
    Wildcard,
)

_CMP_OPS: dict[IntCmpOp, Callable[[int, int], bool]] = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "=": operator.eq,
    "!=": operator.ne,
}


class _BudgetExhausted(Exception):
    """Raised when solver step or time budget is exhausted."""


@dataclass
class _Budget:
    max_steps: int
    deadline: float | None
    steps: int = 0

    def tick(self) -> None:
        self.steps += 1
        if self.steps > self.max_steps:
            raise _BudgetExhausted
        if (
            self.deadline is not None
            and (self.steps & 63 == 0 or self.steps <= 1)
            and time.monotonic() >= self.deadline
        ):
            raise _BudgetExhausted


def _bits(flags: Iterable[bool]) -> int:
    mask = 0
    for idx, flag in enumerate(flags):
        if flag:
            mask |= 1 << idx
    return mask


def _collect_int_points(pred: CellPred, out: set[int]) -> None:
    match pred:
        case Wildcard():
            return
        case AllOf(preds):
            for sub in preds:
                _collect_int_points(sub, out)
        case Eq(val) | Neq(val):
            out.add(int(val))
        case OneOf(vals):
            out.update(int(val) for val in vals)
        case IntCmp(value=val):
            out.add(val)
        case IntRange(lo=lo, hi=hi):
            out.update((lo, hi))
        case _:
            assert_never(pred)


def _int_reps(dom: IntDomain, col_preds: Sequence[CellPred]) -> tuple[int, ...]:
    pts_set: set[int] = {x for x in (dom.lo, dom.hi) if x is not None}
    for pred in col_preds:
        _collect_int_points(pred, pts_set)
    if not pts_set:
        return (0,)
    pts = sorted(pts_set)
    reps: list[int] = [pts[0] - 1] if dom.lo is None else []
    for idx, pt in enumerate(pts):
        if (dom.lo is None or pt >= dom.lo) and (dom.hi is None or pt <= dom.hi):
            reps.append(pt)
        if idx + 1 < len(pts) and pts[idx + 1] - pt > 1:
            lo = pt + 1 if dom.lo is None else max(pt + 1, dom.lo)
            hi = pts[idx + 1] - 1 if dom.hi is None else min(pts[idx + 1] - 1, dom.hi)
            if lo <= hi:
                reps.append(lo)
    if dom.hi is None:
        reps.append(pts[-1] + 1)
    return tuple(reps)


def _eval_pred_tree(
    pred: CellPred, full: int, atom_mask: Callable[[Eq | IntCmp | IntRange], int]
) -> int:
    match pred:
        case Wildcard():
            return full
        case AllOf(preds):
            mask = full
            for sub in preds:
                mask &= _eval_pred_tree(sub, full, atom_mask)
            return mask
        case Eq() | IntCmp() | IntRange():
            return atom_mask(pred)
        case Neq(val):
            return full & ~atom_mask(Eq(val))
        case OneOf(vals):
            mask = 0
            for val in vals:
                mask |= atom_mask(Eq(val))
            return mask
        case _:
            assert_never(pred)


def _compile_column(
    col: ColumnSpec, preds: Sequence[CellPred]
) -> tuple[tuple[str, ...], int, tuple[int, ...]]:
    dom = col.domain
    witnesses: tuple[str, ...]
    if isinstance(dom, BoolDomain):
        witnesses = ("false", "true")
    elif isinstance(dom, TriDomain):
        witnesses = ("false", "true", "unknown")
    elif isinstance(dom, EnumDomain):
        witnesses = dom.values
    else:
        reps = _int_reps(dom, preds)
        witnesses = tuple(str(r) for r in reps)
        full = (1 << len(reps)) - 1

        def eval_int(atom: Eq | IntCmp | IntRange) -> int:
            if isinstance(atom, Eq):
                target = int(atom.value)
                return _bits(r == target for r in reps)
            if isinstance(atom, IntCmp):
                fn = _CMP_OPS[atom.op]
                return _bits(fn(r, atom.value) for r in reps)
            return _bits(atom.lo <= r <= atom.hi for r in reps)

        return witnesses, full, tuple(_eval_pred_tree(p, full, eval_int) for p in preds)
    lit_map = {val: 1 << idx for idx, val in enumerate(witnesses)}
    full = (1 << len(witnesses)) - 1

    def eval_disc(atom: Eq | IntCmp | IntRange) -> int:
        if isinstance(atom, Eq):
            return lit_map[atom.value]
        raise AssertionError(f"integer predicate {atom!r} on discrete column")

    return witnesses, full, tuple(_eval_pred_tree(p, full, eval_disc) for p in preds)


def _propagate_box(
    box: list[int], active: list[tuple[int, ...]]
) -> tuple[bool, list[tuple[int, ...]]]:
    """Prune disjoint blockers and propagate single-column exclusions to fixpoint."""
    changed = True
    while changed:
        changed = False
        kept: list[tuple[int, ...]] = []
        for blocker in active:
            if any((blocker[c] & box[c]) == 0 for c in range(len(box))):
                continue
            diffs = [c for c in range(len(box)) if (box[c] & ~blocker[c]) != 0]
            if not diffs:
                return False, []
            if len(diffs) == 1:
                c = diffs[0]
                box[c] &= ~blocker[c]
                if box[c] == 0:
                    return False, []
                changed = True
                continue
            kept.append(blocker)
        active = kept
    return True, active


def _uncovered_dfs(
    box: list[int], active: list[tuple[int, ...]], budget: _Budget
) -> list[int] | None:
    budget.tick()
    ok, reduced = _propagate_box(box, active)
    if not ok:
        return None
    if not reduced:
        return [m & -m for m in box]
    best_b = min(
        reduced, key=lambda b: sum((box[c] & ~b[c]) != 0 for c in range(len(box)))
    )
    diff_cols = [c for c in range(len(box)) if (box[c] & ~best_b[c]) != 0]
    split_c = min(diff_cols, key=lambda c: (box[c] & ~best_b[c]).bit_count())
    out_box = list(box)
    out_box[split_c] = box[split_c] & ~best_b[split_c]
    if (witness := _uncovered_dfs(out_box, reduced, budget)) is not None:
        return witness
    in_box = list(box)
    in_box[split_c] = box[split_c] & best_b[split_c]
    return _uncovered_dfs(in_box, reduced, budget)


def _decode_witness(
    col_names: Sequence[str],
    col_witnesses: Sequence[tuple[str, ...]],
    masks: Sequence[int],
) -> dict[str, str]:
    return {
        col_names[i]: col_witnesses[i][(mask & -mask).bit_length() - 1]
        for i, mask in enumerate(masks)
    }


def _check_overlaps(
    table: DecisionTable,
    row_masks: Sequence[tuple[int, ...]],
    sat_rows: Sequence[bool],
    col_names: Sequence[str],
    col_witnesses: Sequence[tuple[str, ...]],
) -> list[TableFinding]:
    if table.hit_policy == "first":
        return []
    findings: list[TableFinding] = []
    is_all = table.hit_policy == "all"
    code: FindingCode = "conflicting_overlap" if is_all else "overlap"
    kind = "conflicting rules" if is_all else "overlapping rules"
    n_rows, n_cols = len(table.rows), len(table.inputs)
    for i in range(n_rows):
        if not sat_rows[i]:
            continue
        for j in range(i + 1, n_rows):
            if not sat_rows[j] or (
                is_all and table.rows[i].outputs == table.rows[j].outputs
            ):
                continue
            shared = [row_masks[i][c] & row_masks[j][c] for c in range(n_cols)]
            if all(shared):
                if is_all:
                    msg = f"table {table.table_index}: rows {table.rows[i].row_num} and {table.rows[j].row_num} have {kind}"
                else:
                    out_desc = (
                        "matching outputs"
                        if table.rows[i].outputs == table.rows[j].outputs
                        else "conflicting outputs"
                    )
                    msg = f"table {table.table_index}: rows {table.rows[i].row_num} and {table.rows[j].row_num} overlap ({out_desc})"
                wit = _decode_witness(col_names, col_witnesses, shared)
                findings.append(
                    TableFinding(table.table_index, table.rows[j].line, code, msg, wit)
                )
    return findings


def _check_first_shadowed(
    table: DecisionTable,
    row_masks: Sequence[tuple[int, ...]],
    sat_rows: Sequence[bool],
    budget: _Budget,
) -> list[TableFinding]:
    findings: list[TableFinding] = []
    prior: list[tuple[int, ...]] = []
    for idx, row in enumerate(table.rows):
        if not sat_rows[idx]:
            continue
        if prior:
            try:
                uncov = _uncovered_dfs(list(row_masks[idx]), prior, budget)
            except _BudgetExhausted:
                msg = f"table {table.table_index}: solver budget exhausted checking row {row.row_num} reachability"
                findings.append(
                    TableFinding(table.table_index, row.line, "unknown", msg)
                )
            else:
                if uncov is None:
                    msg = f"table {table.table_index}: row {row.row_num} is shadowed by earlier rows"
                    findings.append(
                        TableFinding(table.table_index, row.line, "shadowed_row", msg)
                    )
        prior.append(row_masks[idx])
    return findings


def _check_completeness(
    table: DecisionTable,
    active_rows: list[tuple[int, ...]],
    col_specs: tuple[Sequence[str], Sequence[tuple[str, ...]], list[int]],
    budget: _Budget,
) -> list[TableFinding]:
    col_names, col_witnesses, full_masks = col_specs
    try:
        gap = _uncovered_dfs(list(full_masks), active_rows, budget)
    except _BudgetExhausted:
        msg = (
            f"table {table.table_index}: solver budget exhausted checking completeness"
        )
        return [TableFinding(table.table_index, table.header_line, "unknown", msg)]
    if gap is None:
        return []
    wit = _decode_witness(col_names, col_witnesses, gap)
    msg = f"table {table.table_index}: uncovered input combination exists (gap)"
    return [TableFinding(table.table_index, table.header_line, "gap", msg, wit)]


def verify_table(
    table: DecisionTable,
    *,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    max_steps: int = DEFAULT_MAX_STEPS,
) -> list[TableFinding]:
    """Verify row satisfiability, policy overlaps/shadowing, and completeness."""
    col_names = tuple(col.name for col in table.inputs)
    compiled = [
        _compile_column(c, [r.inputs[i] for r in table.rows])
        for i, c in enumerate(table.inputs)
    ]
    col_witnesses = [item[0] for item in compiled]
    full_masks = [item[1] for item in compiled]
    row_masks = [
        tuple(compiled[c][2][r] for c in range(len(table.inputs)))
        for r in range(len(table.rows))
    ]
    findings: list[TableFinding] = []
    sat_rows: list[bool] = []
    for r_idx, row in enumerate(table.rows):
        is_sat = all(row_masks[r_idx])
        sat_rows.append(is_sat)
        if not is_sat:
            msg = f"table {table.table_index}: row {row.row_num} has an unsatisfiable premise"
            findings.append(TableFinding(table.table_index, row.line, "row_unsat", msg))
    findings.extend(
        _check_overlaps(table, row_masks, sat_rows, col_names, col_witnesses)
    )
    deadline = time.monotonic() + timeout_ms / 1000.0
    budget = _Budget(max_steps=max_steps, deadline=deadline)
    if table.hit_policy == "first":
        findings.extend(_check_first_shadowed(table, row_masks, sat_rows, budget))
    active = [row_masks[i] for i in range(len(table.rows)) if sat_rows[i]]
    findings.extend(
        _check_completeness(
            table, active, (col_names, col_witnesses, full_masks), budget
        )
    )
    return findings


def _smt_int(value: int) -> str:
    return f"(- {-value})" if value < 0 else str(value)


def _smt_slug(name: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name).strip("_")
    return cleaned[:24] if cleaned else fallback


def _smt_eq(var: str, domain: Domain, value: str, enum_map: dict[str, str]) -> str:
    match domain:
        case BoolDomain():
            return f"(= {var} {value})"
        case TriDomain():
            return f"(= {var} tri_{value})"
        case IntDomain():
            return f"(= {var} {_smt_int(int(value))})"
        case EnumDomain():
            return f"(= {var} {enum_map[value]})"
        case _:
            assert_never(domain)


def _smt_cmp(var: str, pred: IntCmp) -> str:
    lit = _smt_int(pred.value)
    if pred.op == "=":
        return f"(= {var} {lit})"
    if pred.op == "!=":
        return f"(not (= {var} {lit}))"
    return f"({pred.op} {var} {lit})"


def _smt_pred(
    var: str, domain: Domain, pred: CellPred, enum_map: dict[str, str]
) -> str:
    match pred:
        case Wildcard():
            return "true"
        case AllOf(preds):
            parts = [_smt_pred(var, domain, sub, enum_map) for sub in preds]
            return parts[0] if len(parts) == 1 else f"(and {' '.join(parts)})"
        case Eq(val) | Neq(val):
            expr = _smt_eq(var, domain, val, enum_map)
            return expr if isinstance(pred, Eq) else f"(not {expr})"
        case OneOf(vals):
            clauses = [_smt_eq(var, domain, v, enum_map) for v in vals]
            return clauses[0] if len(clauses) == 1 else f"(or {' '.join(clauses)})"
        case IntCmp():
            return _smt_cmp(var, pred)
        case IntRange(lo=lo, hi=hi):
            return f"(and (<= {_smt_int(lo)} {var}) (<= {var} {_smt_int(hi)}))"
        case _:
            assert_never(pred)


def _smt_declarations(
    table: DecisionTable,
) -> tuple[list[str], list[str], list[dict[str, str]]]:
    lines: list[str] = ["(set-logic ALL)"]
    assertions: list[str] = []
    col_vars: list[str] = []
    enum_maps: list[dict[str, str]] = []
    if any(isinstance(c.domain, TriDomain) for c in table.inputs):
        lines.append("(declare-datatypes () ((Tri tri_true tri_false tri_unknown)))")
    for idx, col in enumerate(table.inputs):
        var = f"c_{idx}_{_smt_slug(col.name, 'col')}"
        col_vars.append(var)
        dom = col.domain
        if isinstance(dom, BoolDomain):
            lines.append(f"(declare-const {var} Bool)")
        elif isinstance(dom, TriDomain):
            lines.append(f"(declare-const {var} Tri)")
        elif isinstance(dom, IntDomain):
            lines.append(f"(declare-const {var} Int)")
            if dom.lo is not None:
                assertions.append(f"(assert (<= {_smt_int(dom.lo)} {var}))")
            if dom.hi is not None:
                assertions.append(f"(assert (<= {var} {_smt_int(dom.hi)}))")
        else:
            vmap = {
                v: f"e_{idx}_{vi}_{_smt_slug(v, 'v')}"
                for vi, v in enumerate(dom.values)
            }
            lines.append(
                f"(declare-datatypes () ((Enum_{idx} {' '.join(vmap.values())})))"
            )
            lines.append(f"(declare-const {var} Enum_{idx})")
            enum_maps.append(vmap)
            continue
        enum_maps.append({})
    return [*lines, *assertions], col_vars, enum_maps


def _smt_checks(table: DecisionTable) -> list[tuple[str, str]]:
    n_rows = len(table.rows)
    checks = [
        (f"table {table.table_index} row {r.row_num} premise sat", f"(assert _row_{i})")
        for i, r in enumerate(table.rows)
    ]
    if table.hit_policy == "unique":
        checks.extend(
            (
                f"table {table.table_index} rows {table.rows[i].row_num} and {table.rows[j].row_num} overlap",
                f"(assert (and _row_{i} _row_{j}))",
            )
            for i in range(n_rows)
            for j in range(i + 1, n_rows)
        )
    elif table.hit_policy == "first":
        checks.extend(
            (
                f"table {table.table_index} row {table.rows[k].row_num} reachability",
                f"(assert (and _row_{k} (not _prefix_{k - 1})))",
            )
            for k in range(1, n_rows)
        )
    elif table.hit_policy == "all":
        checks.extend(
            (
                f"table {table.table_index} rows {table.rows[i].row_num} and {table.rows[j].row_num} conflicting overlap",
                f"(assert (and _row_{i} _row_{j}))",
            )
            for i in range(n_rows)
            for j in range(i + 1, n_rows)
            if table.rows[i].outputs != table.rows[j].outputs
        )
    disj = (
        "_row_0"
        if n_rows == 1
        else f"(or {' '.join(f'_row_{i}' for i in range(n_rows))})"
    )
    checks.append((f"table {table.table_index} completeness", f"(assert (not {disj}))"))
    return checks


def _emit_table_smt2(table: DecisionTable) -> str:
    lines, col_vars, enum_maps = _smt_declarations(table)
    for r_i, row in enumerate(table.rows):
        exprs = [
            _smt_pred(col_vars[i], col.domain, row.inputs[i], enum_maps[i])
            for i, col in enumerate(table.inputs)
        ]
        body = exprs[0] if len(exprs) == 1 else f"(and {' '.join(exprs)})"
        lines.append(f"(define-fun _row_{r_i} () Bool {body})")
    n_rows = len(table.rows)
    if table.hit_policy == "first" and n_rows >= 2:
        lines.append("(define-fun _prefix_0 () Bool _row_0)")
        lines.extend(
            f"(define-fun _prefix_{k} () Bool (or _prefix_{k - 1} _row_{k}))"
            for k in range(1, n_rows - 1)
        )
    for label, assertion in _smt_checks(table):
        lines.extend((f"; {label}", "(push 1)", assertion, "(check-sat)", "(pop 1)"))
    return "\n".join(lines) + "\n"


def emit_smt2(tables: Sequence[DecisionTable]) -> str:
    """Emit deterministic SMT-LIB2 scripts for all checks across the given tables."""
    return "\n(reset)\n\n".join(_emit_table_smt2(table) for table in tables)
