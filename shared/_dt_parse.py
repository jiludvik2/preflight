"""Markdown decision-table extraction, directive parsing, and domain normalization."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import assert_never

from _dt_model import (
    _BOOL_LITERALS,
    _DISALLOWED_BARE_WORDS,
    _DOMAIN_ENUM_RE,
    _DOMAIN_INT_BOUNDS_RE,
    _ENUM_LITERAL_RE,
    _INT_LITERAL_RE,
    _INT_RANGE_RE,
    _KEY_START_RE,
    _META_START_RE,
    _SEPARATOR_CELL_RE,
    _TRI_LITERALS,
    _VALID_DIRECTIVE_KEYS,
    AllOf,
    BoolDomain,
    CellPred,
    ColumnSpec,
    CommentMeta,
    DecisionRow,
    DecisionTable,
    Domain,
    EnumDomain,
    Eq,
    HitPolicy,
    InputError,
    IntCmp,
    IntCmpOp,
    IntDomain,
    IntRange,
    Neq,
    OneOf,
    RawTable,
    TriDomain,
    Wildcard,
)
from _preflight_io import consume_html_comment, iter_markdown_outside_fences


def _strip_outer_pipes(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("||"):
        return None
    has_pipe, i = False, 0
    while i < len(stripped):
        if stripped[i] == "\\":
            i += 2
            continue
        if stripped[i] == "|":
            has_pipe = True
            break
        i += 1
    if not has_pipe:
        return None
    if stripped.startswith("|"):
        stripped = stripped[1:]
    bs = 0
    pos = len(stripped) - 2
    while pos >= 0 and stripped[pos] == "\\":
        bs += 1
        pos -= 1
    return stripped[:-1] if stripped.endswith("|") and bs % 2 == 0 else stripped


def _split_table_row(line: str) -> tuple[list[str], list[int]] | None:
    stripped = _strip_outer_pipes(line)
    if stripped is None:
        return None
    cells: list[str] = []
    splits: list[int] = []
    buf: list[str] = []
    idx = 0
    while idx < len(stripped):
        ch = stripped[idx]
        if ch == "\\" and idx + 1 < len(stripped) and stripped[idx + 1] in ("|", "\\"):
            buf.append(stripped[idx + 1])
            idx += 2
        elif ch == "|":
            cells.append("".join(buf).strip())
            buf = []
            if idx + 1 < len(stripped) and stripped[idx + 1] == "|":
                splits.append(len(cells))
                idx += 2
            else:
                idx += 1
        else:
            buf.append(ch)
            idx += 1
    cells.append("".join(buf).strip())
    return cells, splits


def _is_sep(cells: Sequence[str]) -> bool:
    return bool(cells) and all(
        _SEPARATOR_CELL_RE.fullmatch(c.strip()) is not None for c in cells
    )


def _consume_meta_comment(
    lines: Sequence[tuple[int, str]], idx: int
) -> tuple[int, tuple[int, str] | None]:
    start_ln = lines[idx][0]
    raw_comment, next_idx = consume_html_comment(lines, idx)
    if "-->" not in raw_comment:
        if _META_START_RE.match(raw_comment.strip()) is not None:
            raise InputError(f"line {start_ln}: unclosed decision-table HTML comment")
        return next_idx, None
    before, trailing = raw_comment.split("-->", 1)
    if (m := _META_START_RE.match(before.strip())) is None:
        return next_idx, None
    if trailing.strip():
        raise InputError(
            f"line {start_ln}: unexpected trailing text after decision-table comment"
        )
    return next_idx, (start_ln, m.group(1).strip())


def _consume_data_rows(
    lines: Sequence[tuple[int, str]],
    start_idx: int,
    prev_ln: int,
    num_cols: int,
    split: int | None,
) -> tuple[tuple[tuple[int, tuple[str, ...]], ...], int]:
    rows: list[tuple[int, tuple[str, ...]]] = []
    r_idx = start_idx
    while r_idx < len(lines):
        r_ln, r_line = lines[r_idx]
        if (
            r_ln != prev_ln + 1
            or not r_line.strip()
            or r_line.lstrip().startswith("<!--")
        ):
            break
        r_parsed = _split_table_row(r_line)
        if r_parsed is None:
            break
        cells, r_splits = r_parsed
        if len(cells) != num_cols:
            raise InputError(
                f"line {r_ln}: expected {num_cols} columns, got {len(cells)}"
            )
        if r_splits and (split is None or r_splits != [split]):
            raise InputError(f"line {r_ln}: row '||' boundary does not match header")
        rows.append((r_ln, tuple(cells)))
        prev_ln = r_ln
        r_idx += 1
    return tuple(rows), r_idx


def _consume_raw_table(
    lines: Sequence[tuple[int, str]],
    start_idx: int,
    table_idx: int,
    meta: tuple[int, str] | None,
) -> tuple[RawTable, int] | None:
    if start_idx + 1 >= len(lines):
        return None
    ln_h, line_h = lines[start_idx]
    ln_s, line_s = lines[start_idx + 1]
    if ln_s != ln_h + 1:
        return None
    h_parsed, s_parsed = _split_table_row(line_h), _split_table_row(line_s)
    if (
        h_parsed is None
        or s_parsed is None
        or not _is_sep(s_parsed[0])
        or len(h_parsed[0]) != len(s_parsed[0])
    ):
        return None
    h_cells, h_splits = h_parsed
    if len(h_splits) > 1:
        raise InputError(
            f"line {ln_h}: header has multiple '||' input/output separators"
        )
    if len(s_parsed[1]) > 1 or (s_parsed[1] and h_splits != s_parsed[1]):
        raise InputError(f"line {ln_h + 1}: separator '||' does not match header")
    split = h_splits[0] if h_splits else None
    rows, r_idx = _consume_data_rows(lines, start_idx + 2, ln_s, len(h_cells), split)
    return RawTable(table_idx, ln_h, tuple(h_cells), split, rows, meta), r_idx


def _extract_raw_tables(text: str) -> list[RawTable]:
    lines = list(iter_markdown_outside_fences(text))
    raw_tables: list[RawTable] = []
    meta: tuple[int, str] | None = None
    prev_ln, idx = 0, 0
    while idx < len(lines):
        ln, line = lines[idx]
        if prev_ln and ln != prev_ln + 1:
            meta = None
        if not line.strip():
            prev_ln = ln
            idx += 1
            continue
        if line.strip().startswith("<!--"):
            idx, meta = _consume_meta_comment(lines, idx)
            prev_ln = lines[idx - 1][0] if 0 < idx <= len(lines) else ln
            continue
        parsed = _consume_raw_table(lines, idx, len(raw_tables), meta)
        meta = None
        if parsed is not None:
            raw, idx = parsed
            raw_tables.append(raw)
            prev_ln = lines[idx - 1][0]
        else:
            prev_ln = ln
            idx += 1
    return raw_tables


def _split_top_level(text: str, seps: frozenset[str], context: str) -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise InputError(f"unmatched ')' in {context}")
        elif depth == 0 and ch in seps:
            parts.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    if depth != 0:
        raise InputError(f"unclosed '(' in {context}")
    parts.append("".join(cur))
    return parts


def _find_directive_spans(body: str, line_no: int) -> list[tuple[int, int, str]]:
    spans: list[tuple[int, int, str]] = []
    depth, idx = 0, 0
    while idx < len(body):
        ch = body[idx]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise InputError(
                    f"line {line_no}: unmatched ')' in decision-table metadata"
                )
        elif (
            depth == 0
            and (m := _KEY_START_RE.match(body, idx)) is not None
            and (idx == 0 or body[idx - 1] in (";", ",", " ", "\t", "\n", "\r"))
        ):
            spans.append((m.start(), m.end(), m.group(1)))
            idx = m.end()
            continue
        idx += 1
    if depth != 0:
        raise InputError(f"line {line_no}: unclosed '(' in decision-table metadata")
    return spans


def _split_directives(body: str, line_no: int) -> dict[str, str]:
    if not body.strip():
        raise InputError(f"line {line_no}: empty decision-table metadata comment")
    spans = _find_directive_spans(body, line_no)
    if not spans:
        raise InputError(
            f"line {line_no}: invalid decision-table metadata {body!r}; expected hit_policy=, inputs=, or outputs="
        )
    if leading := body[: spans[0][0]].strip():
        raise InputError(
            f"line {line_no}: unexpected metadata token {leading!r} before first directive"
        )
    out: dict[str, str] = {}
    for pos, (_, v_start, key) in enumerate(spans):
        v_end = spans[pos + 1][0] if pos + 1 < len(spans) else len(body)
        val = body[v_start:v_end].strip().rstrip(";,").strip()
        if not val:
            raise InputError(f"line {line_no}: empty value for metadata key {key!r}")
        if key not in _VALID_DIRECTIVE_KEYS:
            raise InputError(f"line {line_no}: unknown metadata key {key!r}")
        if key in out:
            raise InputError(f"line {line_no}: duplicate metadata key {key!r}")
        out[key] = val
    return out


def _validate_hit_policy(raw: str, line_no: int | None) -> HitPolicy:
    policy = raw.strip().lower()
    if policy == "unique":
        return "unique"
    if policy == "first":
        return "first"
    if policy == "all":
        return "all"
    loc = f"line {line_no}: " if line_no is not None else ""
    raise InputError(
        f"{loc}invalid hit_policy {raw!r}; expected one of: unique, first, all"
    )


def _parse_enum_domain(spec: str, inner: str, col_name: str, loc: str) -> EnumDomain:
    if not inner.strip():
        raise InputError(
            f"{loc}empty enum domain for column {col_name!r}; expected enum(a, b)"
        )
    values: list[str] = []
    for raw_item in inner.split(","):
        item = raw_item.strip()
        if not item:
            raise InputError(
                f"{loc}empty value in enum domain {spec!r} for column {col_name!r}"
            )
        if item in ("*", "-") or item.lower() in ("any", *_DISALLOWED_BARE_WORDS):
            raise InputError(
                f"{loc}reserved token {item!r} cannot be an enum value for column {col_name!r}"
            )
        if ".." in item or _ENUM_LITERAL_RE.fullmatch(item) is None:
            raise InputError(
                f"{loc}invalid enum value {item!r} for column {col_name!r}"
            )
        values.append(item)
    return EnumDomain(values=tuple(values))


def _parse_domain_spec(raw: str, col_name: str, line_no: int | None) -> Domain:
    spec = raw.strip()
    loc = f"line {line_no}: " if line_no is not None else ""
    low = spec.lower()
    if low == "bool":
        return BoolDomain()
    if low == "tri":
        return TriDomain()
    if low == "int":
        return IntDomain()
    if (m := _DOMAIN_INT_BOUNDS_RE.fullmatch(spec)) is not None:
        lo_raw, hi_raw = m.groups()
        if lo_raw is None and hi_raw is None:
            raise InputError(
                f"{loc}invalid int domain {spec!r} for column {col_name!r}; specify bounds like int(0..120)"
            )
        return IntDomain(
            lo=int(lo_raw) if lo_raw is not None else None,
            hi=int(hi_raw) if hi_raw is not None else None,
        )
    if (em := _DOMAIN_ENUM_RE.fullmatch(spec)) is not None:
        return _parse_enum_domain(spec, em.group(1), col_name, loc)
    raise InputError(
        f"{loc}unsupported domain {spec!r} for column {col_name!r}; expected bool, tri, int, int(lo..hi), or enum(...)"
    )


def _parse_inputs_spec(spec: str, line_no: int | None) -> dict[str, Domain]:
    loc = f"line {line_no}: " if line_no is not None else ""
    parsed: dict[str, Domain] = {}
    for token in _split_top_level(spec, frozenset({",", ";"}), "inputs specification"):
        entry = token.strip()
        if not entry:
            raise InputError(f"{loc}empty entry in inputs specification {spec!r}")
        if ":" not in entry:
            raise InputError(
                f"{loc}invalid input column spec {entry!r}; expected '<name>:<domain>'"
            )
        col_name, dom_spec = (p.strip() for p in entry.split(":", 1))
        if not col_name:
            raise InputError(f"{loc}missing column name in input spec {entry!r}")
        if not dom_spec:
            raise InputError(f"{loc}missing domain in input spec {entry!r}")
        if col_name in parsed:
            raise InputError(f"{loc}duplicate column {col_name!r} in inputs spec")
        parsed[col_name] = _parse_domain_spec(dom_spec, col_name, line_no)
    return parsed


def _parse_outputs_spec(spec: str, line_no: int | None) -> tuple[str, ...]:
    loc = f"line {line_no}: " if line_no is not None else ""
    cols: list[str] = []
    seen: set[str] = set()
    for token in _split_top_level(spec, frozenset({",", ";"}), "outputs specification"):
        name = token.strip()
        if not name:
            raise InputError(
                f"{loc}empty column name in outputs specification {spec!r}"
            )
        if name in seen:
            raise InputError(f"{loc}duplicate output column {name!r}")
        seen.add(name)
        cols.append(name)
    return tuple(cols)


def _atomic_literal(text: str, ln: int, col: str) -> str:
    token = text.strip()
    if not token:
        raise InputError(f"line {ln} column {col!r}: empty literal")
    if token == "?":
        return "unknown"
    low = token.lower()
    if token in ("*", "-") or low == "any":
        raise InputError(
            f"line {ln} column {col!r}: wildcard {token!r} cannot be used as a literal"
        )
    if low in _DISALLOWED_BARE_WORDS:
        raise InputError(f"line {ln} column {col!r}: unexpected keyword {token!r}")
    if _INT_LITERAL_RE.fullmatch(token) is None and (
        ".." in token or _ENUM_LITERAL_RE.fullmatch(token) is None
    ):
        raise InputError(f"line {ln} column {col!r}: invalid literal {token!r}")
    return token


def _parse_op(token: str, ln: int, col: str) -> CellPred | None:
    for bad in ("===", "!==", "<>", "=>", "=<", "~="):
        if token.startswith(bad):
            raise InputError(
                f"line {ln} column {col!r}: unsupported operator {bad!r} in {token!r}"
            )
    for prefix, cls in (("!=", Neq), ("==", Eq), ("=", Eq)):
        if token.startswith(prefix):
            rest = token[len(prefix) :].strip()
            if not rest:
                raise InputError(
                    f"line {ln} column {col!r}: missing value after {prefix!r} in {token!r}"
                )
            return cls(value=_atomic_literal(rest, ln, col))
    for cmp_op in ("<=", ">=", "<", ">"):
        if token.startswith(cmp_op):
            rest = token[len(cmp_op) :].strip()
            if _INT_LITERAL_RE.fullmatch(rest) is None:
                raise InputError(
                    f"line {ln} column {col!r}: expected integer after {cmp_op!r} in {token!r}"
                )
            typed_op: IntCmpOp = cmp_op
            return IntCmp(op=typed_op, value=int(rest))
    return None


def _parse_set_pred(
    token: str, ln: int, col: str, *, allow_unbraced_comma: bool
) -> OneOf | None:
    if token.startswith("{") or token.endswith("}"):
        if not (token.startswith("{") and token.endswith("}")):
            raise InputError(
                f"line {ln} column {col!r}: unbalanced braces in {token!r}"
            )
        inner = token[1:-1].strip()
        if not inner or "{" in inner or "}" in inner:
            raise InputError(
                f"line {ln} column {col!r}: invalid set predicate {token!r}"
            )
        return OneOf(tuple(_atomic_literal(p, ln, col) for p in inner.split(",")))
    if "," in token:
        if not allow_unbraced_comma:
            raise InputError(
                f"line {ln} column {col!r}: wrap comma list in '{{...}}' when combining with 'and'/'&' in {token!r}"
            )
        return OneOf(tuple(_atomic_literal(p, ln, col) for p in token.split(",")))
    return None


def _parse_single_pred(
    text: str, ln: int, col: str, *, allow_unbraced_comma: bool
) -> CellPred:
    token = text.strip()
    if not token:
        raise InputError(f"line {ln} column {col!r}: empty predicate")
    if token in ("*", "-") or token.lower() == "any":
        return Wildcard()
    if (
        one_of := _parse_set_pred(
            token, ln, col, allow_unbraced_comma=allow_unbraced_comma
        )
    ) is not None:
        return one_of
    if (op := _parse_op(token, ln, col)) is not None:
        return op
    if (rm := _INT_RANGE_RE.fullmatch(token)) is not None:
        return IntRange(lo=int(rm.group(1)), hi=int(rm.group(2)))
    if ".." in token:
        raise InputError(f"line {ln} column {col!r}: malformed integer range {token!r}")
    if token.startswith("!"):
        raise InputError(
            f"line {ln} column {col!r}: unsupported '!' syntax in {token!r}; use '!=' for negation"
        )
    return Eq(value=_atomic_literal(token, ln, col))


def _split_conjunction(text: str, ln: int, col: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth, idx, n = 0, 0, len(text)
    while idx < n:
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                raise InputError(
                    f"line {ln} column {col!r}: unmatched '}}' in {text!r}"
                )
        elif depth == 0 and ch == "&":
            if idx + 1 < n and text[idx + 1] == "&":
                raise InputError(
                    f"line {ln} column {col!r}: unsupported '&&' in {text!r}; use 'and' or '&'"
                )
            parts.append("".join(buf))
            buf = []
            idx += 1
            continue
        elif (
            depth == 0
            and text[idx : idx + 3].lower() == "and"
            and (idx == 0 or text[idx - 1].isspace())
            and (idx + 3 == n or text[idx + 3].isspace())
        ):
            parts.append("".join(buf))
            buf = []
            idx += 3
            continue
        buf.append(ch)
        idx += 1
    if depth != 0:
        raise InputError(f"line {ln} column {col!r}: unclosed '{{' in {text!r}")
    parts.append("".join(buf))
    return parts


def _parse_cell_predicate(raw: str, ln: int, col: str) -> CellPred:
    text = raw.strip()
    if "`" in text:
        if (
            len(text) >= 2
            and text.startswith("`")
            and text.endswith("`")
            and "`" not in text[1:-1]
        ):
            text = text[1:-1].strip()
        else:
            raise InputError(
                f"line {ln} column {col!r}: malformed backtick quoting in {raw!r}"
            )
    if not text:
        raise InputError(f"line {ln} column {col!r}: empty input cell")
    conjs = _split_conjunction(text, ln, col)
    if len(conjs) == 1:
        return _parse_single_pred(conjs[0], ln, col, allow_unbraced_comma=True)
    parsed: list[CellPred] = []
    for part in conjs:
        p_str = part.strip()
        if not p_str:
            raise InputError(
                f"line {ln} column {col!r}: empty operand in conjunction {text!r}"
            )
        pred = _parse_single_pred(p_str, ln, col, allow_unbraced_comma=False)
        if isinstance(pred, Wildcard):
            raise InputError(
                f"line {ln} column {col!r}: wildcard cannot appear inside conjunction {text!r}"
            )
        parsed.append(pred)
    return AllOf(tuple(parsed))


def _collect_lits_and_ints(pred: CellPred, lits: list[str]) -> bool:
    match pred:
        case Wildcard():
            return False
        case AllOf(preds):
            found_int = False
            for sub in preds:
                found_int |= _collect_lits_and_ints(sub, lits)
            return found_int
        case Eq(val) | Neq(val):
            lits.append(val)
            return False
        case OneOf(vals):
            lits.extend(vals)
            return False
        case IntCmp() | IntRange():
            return True
        case _:
            assert_never(pred)


def _infer_domain(col: str, preds: Sequence[CellPred], hdr_ln: int) -> Domain:
    lits: list[str] = []
    has_int_ops = False
    for p in preds:
        has_int_ops |= _collect_lits_and_ints(p, lits)
    if not has_int_ops and not lits:
        raise InputError(
            f"line {hdr_ln}: cannot infer domain for wildcard-only column {col!r}; declare it in metadata or --inputs"
        )
    int_lits = [v for v in lits if _INT_LITERAL_RE.fullmatch(v) is not None]
    non_int = [v for v in lits if _INT_LITERAL_RE.fullmatch(v) is None]
    if has_int_ops or int_lits:
        if non_int:
            raise InputError(
                f"line {hdr_ln}: column {col!r} mixes integers with non-integer literals {sorted(set(non_int))}"
            )
        return IntDomain()
    distinct = tuple(dict.fromkeys(non_int))
    if all(v.lower() in _TRI_LITERALS for v in distinct):
        return (
            TriDomain()
            if any(v.lower() == "unknown" for v in distinct)
            else BoolDomain()
        )
    return EnumDomain(distinct)


def _map_atom(pred: Eq | Neq | OneOf, fn: Callable[[str], str]) -> CellPred:
    match pred:
        case Eq(val):
            return Eq(fn(val))
        case Neq(val):
            return Neq(fn(val))
        case OneOf(vals):
            return OneOf(tuple(fn(v) for v in vals))
        case _:
            assert_never(pred)


def _norm_atom(pred: Eq | Neq | OneOf, domain: Domain, ln: int, col: str) -> CellPred:
    vals = (pred.value,) if isinstance(pred, (Eq, Neq)) else pred.values
    match domain:
        case BoolDomain() | TriDomain():
            allowed = (
                _BOOL_LITERALS if isinstance(domain, BoolDomain) else _TRI_LITERALS
            )
            for v in vals:
                if v.lower() not in allowed:
                    raise InputError(
                        f"line {ln} column {col!r}: invalid {domain.kind} literal {v!r}"
                    )
            return _map_atom(pred, str.lower)
        case IntDomain():
            bad = [v for v in vals if _INT_LITERAL_RE.fullmatch(v) is None]
            if bad:
                raise InputError(
                    f"line {ln} column {col!r}: expected integer literal, got {bad[0]!r}"
                )
            return _map_atom(pred, lambda v: str(int(v)))
        case EnumDomain(values=enum_vals):
            allowed_set = set(enum_vals)
            bad = [v for v in vals if v not in allowed_set]
            if bad:
                raise InputError(
                    f"line {ln} column {col!r}: value {bad[0]!r} not in enum {enum_vals!r}"
                )
            return pred
        case _:
            assert_never(domain)


def _normalize_pred(pred: CellPred, domain: Domain, ln: int, col: str) -> CellPred:
    match pred:
        case Wildcard():
            return pred
        case AllOf(preds):
            return AllOf(tuple(_normalize_pred(s, domain, ln, col) for s in preds))
        case IntCmp() | IntRange():
            if not isinstance(domain, IntDomain):
                raise InputError(
                    f"line {ln} column {col!r}: integer predicate {pred!r} is invalid for {domain.kind} column"
                )
            return pred
        case Eq() | Neq() | OneOf():
            return _norm_atom(pred, domain, ln, col)
        case _:
            assert_never(pred)


def _resolve_columns(
    headers: tuple[str, ...],
    header_ln: int,
    split: int | None,
    explicit_outs: tuple[str, ...] | None,
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    seen: set[str] = set()
    for name in headers:
        if not name:
            raise InputError(f"line {header_ln}: empty header column name")
        if name in seen:
            raise InputError(f"line {header_ln}: duplicate header column {name!r}")
        seen.add(name)
    if len(headers) < 2:
        raise InputError(
            f"line {header_ln}: decision table requires at least 1 input column and 1 output column"
        )
    if explicit_outs is not None:
        by_name = {name: i for i, name in enumerate(headers)}
        out_idx = [
            by_name[o] if o in by_name else _raise_missing_out(header_ln, o, headers)
            for o in explicit_outs
        ]
        in_idx = [i for i in range(len(headers)) if i not in set(out_idx)]
    elif split is not None:
        if split <= 0 or split >= len(headers):
            raise InputError(f"line {header_ln}: invalid '||' column split position")
        in_idx, out_idx = list(range(split)), list(range(split, len(headers)))
    else:
        in_idx, out_idx = list(range(len(headers) - 1)), [len(headers) - 1]
    if not in_idx or not out_idx:
        raise InputError(
            f"line {header_ln}: decision table requires >= 1 input column and >= 1 output column"
        )
    return tuple(in_idx), tuple(out_idx)


def _raise_missing_out(ln: int, out_name: str, headers: tuple[str, ...]) -> int:
    raise InputError(
        f"line {ln}: declared output column {out_name!r} not found in headers {headers!r}"
    )


def _parse_comment_meta(ln: int, body: str) -> CommentMeta:
    d = _split_directives(body, ln)
    return CommentMeta(
        line=ln,
        hit_policy=_validate_hit_policy(d["hit_policy"], ln)
        if "hit_policy" in d
        else None,
        inputs=_parse_inputs_spec(d["inputs"], ln) if "inputs" in d else None,
        outputs=_parse_outputs_spec(d["outputs"], ln) if "outputs" in d else None,
    )


def _build_table(
    raw: RawTable,
    *,
    cli_hit_policy: HitPolicy | None,
    cli_inputs: dict[str, Domain] | None,
    cli_outputs: tuple[str, ...] | None,
) -> DecisionTable:
    if not raw.rows:
        raise InputError(
            f"line {raw.header_line}: decision table requires at least 1 data row"
        )
    meta = (
        _parse_comment_meta(raw.comment_meta[0], raw.comment_meta[1])
        if raw.comment_meta
        else None
    )
    policy: HitPolicy = cli_hit_policy or (
        meta.hit_policy if meta and meta.hit_policy else "unique"
    )
    outs = cli_outputs if cli_outputs is not None else (meta.outputs if meta else None)
    decl_in = cli_inputs if cli_inputs is not None else (meta.inputs if meta else None)
    in_idx, out_idx = _resolve_columns(
        raw.headers, raw.header_line, raw.double_pipe_split, outs
    )
    in_names = tuple(raw.headers[i] for i in in_idx)
    out_names = tuple(raw.headers[i] for i in out_idx)
    if decl_in is not None and (bad := [n for n in decl_in if n not in set(in_names)]):
        raise InputError(
            f"line {raw.header_line}: declared input columns {bad!r} do not match table inputs {in_names!r}"
        )
    col_preds: list[list[CellPred]] = [[] for _ in in_idx]
    row_outs: list[tuple[str, ...]] = []
    for r_ln, cells in raw.rows:
        for pos, ci in enumerate(in_idx):
            col_preds[pos].append(
                _parse_cell_predicate(cells[ci], r_ln, raw.headers[ci])
            )
        r_out = tuple(cells[ci].strip() for ci in out_idx)
        if any(not v for v in r_out):
            bad_ci = out_idx[next(k for k, v in enumerate(r_out) if not v)]
            raise InputError(
                f"line {r_ln} column {raw.headers[bad_ci]!r}: empty output cell"
            )
        row_outs.append(r_out)
    cols: list[ColumnSpec] = []
    for pos, name in enumerate(in_names):
        dom = (
            decl_in[name]
            if decl_in and name in decl_in
            else _infer_domain(name, col_preds[pos], raw.header_line)
        )
        col_preds[pos] = [
            _normalize_pred(p, dom, raw.rows[r][0], name)
            for r, p in enumerate(col_preds[pos])
        ]
        cols.append(ColumnSpec(name=name, domain=dom))
    rows = tuple(
        DecisionRow(
            raw.rows[r][0],
            r + 1,
            tuple(col_preds[c][r] for c in range(len(in_idx))),
            row_outs[r],
        )
        for r in range(len(raw.rows))
    )
    return DecisionTable(
        raw.table_index, raw.header_line, policy, tuple(cols), out_names, rows
    )


def parse_tables(
    text: str,
    *,
    hit_policy: HitPolicy | None = None,
    inputs_spec: str | None = None,
    outputs_spec: str | None = None,
    table_index: int | None = None,
) -> list[DecisionTable]:
    """Extract and validate Markdown decision tables from text."""
    cli_in = _parse_inputs_spec(inputs_spec, None) if inputs_spec is not None else None
    cli_out = (
        _parse_outputs_spec(outputs_spec, None) if outputs_spec is not None else None
    )
    raw_tables = _extract_raw_tables(text)
    if not raw_tables:
        raise InputError("no Markdown decision tables found")
    if table_index is not None:
        if table_index < 0 or table_index >= len(raw_tables):
            raise InputError(
                f"table index {table_index} out of range (found {len(raw_tables)} tables)"
            )
        raw_tables = [raw_tables[table_index]]
    return [
        _build_table(
            r, cli_hit_policy=hit_policy, cli_inputs=cli_in, cli_outputs=cli_out
        )
        for r in raw_tables
    ]
