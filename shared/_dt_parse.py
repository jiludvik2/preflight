"""Markdown decision-table extraction, directive parsing, and domain normalization."""

from __future__ import annotations

from collections.abc import Sequence

from _dt_model import (
    _BOOL_LITERALS,
    _DISALLOWED_BARE_WORDS,
    _DOMAIN_ENUM_RE,
    _DOMAIN_INT_BOUNDS_RE,
    _ENUM_LITERAL_RE,
    _FENCE_CLOSE_RE,
    _FENCE_OPEN_RE,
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
    TriDomain,
    Wildcard,
    _CommentMeta,
    _RawTable,
)


def _has_unescaped_pipe(line: str) -> bool:
    idx = 0
    while idx < len(line):
        ch = line[idx]
        if ch == "\\":
            idx += 2
            continue
        if ch == "|":
            return True
        idx += 1
    return False


def _split_table_row(line: str) -> tuple[list[str], list[int]] | None:
    """Split a Markdown pipe-table row, tracking unescaped `||` boundaries."""
    stripped = line.strip()
    if not stripped or not _has_unescaped_pipe(stripped):
        return None
    if stripped.startswith("||"):
        return None
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not _is_escaped_at(stripped, len(stripped) - 1):
        stripped = stripped[:-1]

    cells: list[str] = []
    double_splits: list[int] = []
    buf: list[str] = []
    idx = 0
    while idx < len(stripped):
        ch = stripped[idx]
        if ch == "\\":
            if idx + 1 < len(stripped) and stripped[idx + 1] in ("|", "\\"):
                buf.append(stripped[idx + 1])
                idx += 2
                continue
            buf.append(ch)
            idx += 1
            continue
        if ch == "|":
            cells.append("".join(buf).strip())
            buf = []
            if idx + 1 < len(stripped) and stripped[idx + 1] == "|":
                double_splits.append(len(cells))
                idx += 2
                continue
            idx += 1
            continue
        buf.append(ch)
        idx += 1
    cells.append("".join(buf).strip())
    return cells, double_splits


def _is_escaped_at(text: str, index: int) -> bool:
    backslashes = 0
    pos = index - 1
    while pos >= 0 and text[pos] == "\\":
        backslashes += 1
        pos -= 1
    return (backslashes % 2) == 1


def _is_separator_row(cells: Sequence[str]) -> bool:
    return bool(cells) and all(
        _SEPARATOR_CELL_RE.fullmatch(cell.strip()) is not None for cell in cells
    )


def _consume_html_comment(
    lines: Sequence[str], start_idx: int
) -> tuple[int, tuple[int, str] | None]:
    comment_start_line = start_idx + 1
    first_stripped = lines[start_idx].strip()
    comment_chunks = [first_stripped]
    end_pos = first_stripped.find("-->", 4)
    idx = start_idx
    while end_pos == -1:
        idx += 1
        if idx >= len(lines):
            if _META_START_RE.match("\n".join(comment_chunks).strip()) is not None:
                raise InputError(
                    f"line {comment_start_line}: unclosed decision-table HTML comment"
                )
            return idx + 1, None
        next_line = lines[idx]
        comment_chunks.append(next_line)
        end_pos = next_line.find("-->")

    full_comment = "\n".join(comment_chunks)
    before_close, trailing_after = full_comment.split("-->", 1)
    meta_match = _META_START_RE.match(before_close.strip())
    if meta_match is not None:
        if trailing_after.strip():
            raise InputError(
                f"line {comment_start_line}: unexpected trailing text after decision-table comment"
            )
        return idx + 1, (comment_start_line, meta_match.group(1).strip())
    return idx + 1, None


def _parse_raw_table_rows(
    lines: Sequence[str],
    start_row_idx: int,
    num_cols: int,
    double_split: int | None,
) -> tuple[tuple[tuple[int, tuple[str, ...]], ...], int]:
    table_rows: list[tuple[int, tuple[str, ...]]] = []
    row_idx = start_row_idx
    n = len(lines)
    while row_idx < n:
        row_line = lines[row_idx]
        if (
            not row_line.strip()
            or _FENCE_OPEN_RE.match(row_line) is not None
            or row_line.lstrip().startswith("<!--")
        ):
            break
        row_parsed = _split_table_row(row_line)
        if row_parsed is None:
            break
        row_cells, row_splits = row_parsed
        if len(row_cells) != num_cols:
            raise InputError(
                f"line {row_idx + 1}: expected {num_cols} columns, got {len(row_cells)}"
            )
        if row_splits and (double_split is None or row_splits != [double_split]):
            raise InputError(
                f"line {row_idx + 1}: row '||' boundary does not match header"
            )
        table_rows.append((row_idx + 1, tuple(row_cells)))
        row_idx += 1
    return tuple(table_rows), row_idx


def _try_parse_raw_table(
    lines: Sequence[str],
    start_idx: int,
    table_index: int,
    active_meta: tuple[int, str] | None,
) -> tuple[_RawTable, int] | None:
    if start_idx + 1 >= len(lines):
        return None
    header_parsed = _split_table_row(lines[start_idx])
    if header_parsed is None:
        return None
    next_line = lines[start_idx + 1]
    if _FENCE_OPEN_RE.match(next_line) is not None:
        return None
    sep_parsed = _split_table_row(next_line)
    if (
        sep_parsed is None
        or not _is_separator_row(sep_parsed[0])
        or len(header_parsed[0]) != len(sep_parsed[0])
    ):
        return None

    header_cells, header_splits = header_parsed
    _, sep_splits = sep_parsed
    line_no = start_idx + 1
    if len(header_splits) > 1:
        raise InputError(
            f"line {line_no}: header has multiple '||' input/output separators"
        )
    if len(sep_splits) > 1 or (sep_splits and header_splits != sep_splits):
        raise InputError(f"line {line_no + 1}: separator '||' does not match header")
    double_split = header_splits[0] if header_splits else None
    table_rows, next_idx = _parse_raw_table_rows(
        lines, start_idx + 2, len(header_cells), double_split
    )
    raw_table = _RawTable(
        table_index=table_index,
        header_line=line_no,
        headers=tuple(header_cells),
        double_pipe_split=double_split,
        rows=table_rows,
        comment_meta=active_meta,
    )
    return raw_table, next_idx


def _extract_raw_tables(text: str) -> list[_RawTable]:
    lines = text.splitlines()
    n = len(lines)
    raw_tables: list[_RawTable] = []

    fence_char: str | None = None
    fence_len = 0
    active_meta: tuple[int, str] | None = None
    idx = 0

    while idx < n:
        line = lines[idx]

        if fence_char is not None:
            close_match = _FENCE_CLOSE_RE.match(line)
            if (
                close_match is not None
                and close_match.group(1)[0] == fence_char
                and len(close_match.group(1)) >= fence_len
            ):
                fence_char = None
                fence_len = 0
            idx += 1
            continue

        open_match = _FENCE_OPEN_RE.match(line)
        if open_match is not None:
            run, rest = open_match.groups()
            if not (run[0] == "`" and "`" in rest):
                fence_char = run[0]
                fence_len = len(run)
                active_meta = None
                idx += 1
                continue

        stripped = line.strip()
        if not stripped:
            idx += 1
            continue

        if stripped.startswith("<!--"):
            idx, active_meta = _consume_html_comment(lines, idx)
            continue

        parsed_table = _try_parse_raw_table(lines, idx, len(raw_tables), active_meta)
        if parsed_table is not None:
            raw_table, idx = parsed_table
            raw_tables.append(raw_table)
            active_meta = None
            continue

        active_meta = None
        idx += 1

    return raw_tables


def _split_top_level(text: str, separators: frozenset[str], context: str) -> list[str]:
    """Split text on separator characters outside parentheses."""
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise InputError(f"unmatched ')' in {context}")
            current.append(ch)
        elif depth == 0 and ch in separators:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    if depth != 0:
        raise InputError(f"unclosed '(' in {context}")
    parts.append("".join(current))
    return parts


def _find_directive_key_spans(body: str, line_no: int) -> list[tuple[int, int, str]]:
    depth_zero_spans: list[tuple[int, int, str]] = []
    depth = 0
    idx = 0
    while idx < len(body):
        ch = body[idx]
        if ch == "(":
            depth += 1
            idx += 1
            continue
        if ch == ")":
            depth -= 1
            if depth < 0:
                raise InputError(
                    f"line {line_no}: unmatched ')' in decision-table metadata"
                )
            idx += 1
            continue
        if depth == 0:
            match = _KEY_START_RE.match(body, idx)
            if match is not None and (
                idx == 0 or body[idx - 1] in (";", ",", " ", "\t", "\n", "\r")
            ):
                depth_zero_spans.append((match.start(), match.end(), match.group(1)))
                idx = match.end()
                continue
        idx += 1

    if depth != 0:
        raise InputError(f"line {line_no}: unclosed '(' in decision-table metadata")
    return depth_zero_spans


def _split_directives(body: str, line_no: int) -> dict[str, str]:
    """Parse `key=value` directives separated by `;` or `,` at paren depth 0."""
    if not body.strip():
        raise InputError(f"line {line_no}: empty decision-table metadata comment")

    depth_zero_spans = _find_directive_key_spans(body, line_no)
    if not depth_zero_spans:
        raise InputError(
            f"line {line_no}: invalid decision-table metadata {body!r}; expected hit_policy=, inputs=, or outputs="
        )

    leading = body[: depth_zero_spans[0][0]].strip()
    if leading:
        raise InputError(
            f"line {line_no}: unexpected metadata token {leading!r} before first directive"
        )

    directives: dict[str, str] = {}
    for pos, (_, val_start, key) in enumerate(depth_zero_spans):
        val_end = (
            depth_zero_spans[pos + 1][0]
            if pos + 1 < len(depth_zero_spans)
            else len(body)
        )
        raw_val = body[val_start:val_end].strip().rstrip(";,").strip()
        if not raw_val:
            raise InputError(f"line {line_no}: empty value for metadata key {key!r}")
        if key not in _VALID_DIRECTIVE_KEYS:
            raise InputError(f"line {line_no}: unknown metadata key {key!r}")
        if key in directives:
            raise InputError(f"line {line_no}: duplicate metadata key {key!r}")
        directives[key] = raw_val
    return directives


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


def _parse_domain_spec(raw: str, col_name: str, line_no: int | None) -> Domain:
    spec = raw.strip()
    loc = f"line {line_no}: " if line_no is not None else ""
    lower = spec.lower()
    if lower == "bool":
        return BoolDomain()
    if lower == "tri":
        return TriDomain()
    if lower == "int":
        return IntDomain()

    int_match = _DOMAIN_INT_BOUNDS_RE.fullmatch(spec)
    if int_match is not None:
        lo_raw, hi_raw = int_match.groups()
        if lo_raw is None and hi_raw is None:
            raise InputError(
                f"{loc}invalid int domain {spec!r} for column {col_name!r}; specify bounds like int(0..120)"
            )
        lo = int(lo_raw) if lo_raw is not None else None
        hi = int(hi_raw) if hi_raw is not None else None
        return IntDomain(lo=lo, hi=hi)

    enum_match = _DOMAIN_ENUM_RE.fullmatch(spec)
    if enum_match is not None:
        inner = enum_match.group(1).strip()
        if not inner:
            raise InputError(
                f"{loc}empty enum domain for column {col_name!r}; expected enum(a, b)"
            )
        raw_items = [item.strip() for item in inner.split(",")]
        values: list[str] = []
        for item in raw_items:
            if not item:
                raise InputError(
                    f"{loc}empty value in enum domain {spec!r} for column {col_name!r}"
                )
            if item in ("*", "-") or item.lower() in (
                "any",
                *_DISALLOWED_BARE_WORDS,
            ):
                raise InputError(
                    f"{loc}reserved token {item!r} cannot be an enum value for column {col_name!r}"
                )
            if ".." in item or _ENUM_LITERAL_RE.fullmatch(item) is None:
                raise InputError(
                    f"{loc}invalid enum value {item!r} for column {col_name!r}"
                )
            values.append(item)
        return EnumDomain(values=tuple(values))

    raise InputError(
        f"{loc}unsupported domain {spec!r} for column {col_name!r}; expected bool, tri, int, int(lo..hi), or enum(...)"
    )


def _parse_inputs_spec(spec: str, line_no: int | None) -> dict[str, Domain]:
    loc = f"line {line_no}: " if line_no is not None else ""
    tokens = _split_top_level(spec, frozenset({",", ";"}), "inputs specification")
    parsed: dict[str, Domain] = {}
    for token in tokens:
        entry = token.strip()
        if not entry:
            raise InputError(f"{loc}empty entry in inputs specification {spec!r}")
        if ":" not in entry:
            raise InputError(
                f"{loc}invalid input column spec {entry!r}; expected '<name>:<domain>'"
            )
        col_name, dom_spec = entry.split(":", 1)
        col_name = col_name.strip()
        dom_spec = dom_spec.strip()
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
    tokens = _split_top_level(spec, frozenset({",", ";"}), "outputs specification")
    cols: list[str] = []
    seen: set[str] = set()
    for token in tokens:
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


def _parse_comment_meta(line_no: int, body: str) -> _CommentMeta:
    directives = _split_directives(body, line_no)
    hit_policy = (
        _validate_hit_policy(directives["hit_policy"], line_no)
        if "hit_policy" in directives
        else None
    )
    inputs = (
        _parse_inputs_spec(directives["inputs"], line_no)
        if "inputs" in directives
        else None
    )
    outputs = (
        _parse_outputs_spec(directives["outputs"], line_no)
        if "outputs" in directives
        else None
    )
    return _CommentMeta(
        line=line_no,
        hit_policy=hit_policy,
        inputs=inputs,
        outputs=outputs,
    )


def _unwrap_input_cell(raw: str, line_no: int, col_name: str) -> str:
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
                f"line {line_no} column {col_name!r}: malformed backtick quoting in {raw!r}"
            )
    if not text:
        raise InputError(f"line {line_no} column {col_name!r}: empty input cell")
    return text


def _parse_atomic_literal(text: str, line_no: int, col_name: str) -> str:
    token = text.strip()
    if not token:
        raise InputError(f"line {line_no} column {col_name!r}: empty literal")
    if token == "?":
        return "unknown"
    lower = token.lower()
    if token in ("*", "-") or lower == "any":
        raise InputError(
            f"line {line_no} column {col_name!r}: wildcard {token!r} cannot be used as a literal"
        )
    if lower in _DISALLOWED_BARE_WORDS:
        raise InputError(
            f"line {line_no} column {col_name!r}: unexpected keyword {token!r}"
        )
    if _INT_LITERAL_RE.fullmatch(token) is not None:
        return token
    if ".." in token or _ENUM_LITERAL_RE.fullmatch(token) is None:
        raise InputError(
            f"line {line_no} column {col_name!r}: invalid literal {token!r}"
        )
    return token


def _parse_one_of_items(
    items: Sequence[str], line_no: int, col_name: str, raw_cell: str
) -> OneOf:
    parsed: list[str] = []
    for item in items:
        part = item.strip()
        if not part:
            raise InputError(
                f"line {line_no} column {col_name!r}: empty item in set {raw_cell!r}"
            )
        parsed.append(_parse_atomic_literal(part, line_no, col_name))
    return OneOf(values=tuple(parsed))


def _parse_braced_one_of(token: str, line_no: int, col_name: str) -> OneOf:
    if not (token.startswith("{") and token.endswith("}")):
        raise InputError(
            f"line {line_no} column {col_name!r}: unbalanced braces in {token!r}"
        )
    inner = token[1:-1].strip()
    if not inner or "{" in inner or "}" in inner:
        raise InputError(
            f"line {line_no} column {col_name!r}: invalid set predicate {token!r}"
        )
    return _parse_one_of_items(inner.split(","), line_no, col_name, token)


def _parse_operator_predicate(
    token: str, line_no: int, col_name: str
) -> CellPred | None:
    for bad_op in ("===", "!==", "<>", "=>", "=<", "~="):
        if token.startswith(bad_op):
            raise InputError(
                f"line {line_no} column {col_name!r}: unsupported operator {bad_op!r} in {token!r}"
            )

    if token.startswith("!="):
        rest = token[2:].strip()
        if not rest:
            raise InputError(
                f"line {line_no} column {col_name!r}: missing value after '!=' in {token!r}"
            )
        return Neq(value=_parse_atomic_literal(rest, line_no, col_name))

    if token.startswith("=="):
        rest = token[2:].strip()
        if not rest:
            raise InputError(
                f"line {line_no} column {col_name!r}: missing value after '==' in {token!r}"
            )
        return Eq(value=_parse_atomic_literal(rest, line_no, col_name))

    for cmp_op in ("<=", ">=", "<", ">"):
        if token.startswith(cmp_op):
            rest = token[len(cmp_op) :].strip()
            if _INT_LITERAL_RE.fullmatch(rest) is None:
                raise InputError(
                    f"line {line_no} column {col_name!r}: expected integer after {cmp_op!r} in {token!r}"
                )
            typed_op: IntCmpOp = cmp_op
            return IntCmp(op=typed_op, value=int(rest))

    if token.startswith("="):
        rest = token[1:].strip()
        if not rest:
            raise InputError(
                f"line {line_no} column {col_name!r}: missing value after '=' in {token!r}"
            )
        return Eq(value=_parse_atomic_literal(rest, line_no, col_name))

    return None


def _parse_single_predicate(
    text: str, line_no: int, col_name: str, *, allow_unbraced_comma: bool
) -> CellPred:
    token = text.strip()
    if not token:
        raise InputError(f"line {line_no} column {col_name!r}: empty predicate")

    if token in ("*", "-") or token.lower() == "any":
        return Wildcard()

    if token.startswith("{") or token.endswith("}"):
        return _parse_braced_one_of(token, line_no, col_name)

    if "," in token:
        if not allow_unbraced_comma:
            raise InputError(
                f"line {line_no} column {col_name!r}: wrap comma list in '{{...}}' when combining with 'and'/'&' in {token!r}"
            )
        return _parse_one_of_items(token.split(","), line_no, col_name, token)

    op_pred = _parse_operator_predicate(token, line_no, col_name)
    if op_pred is not None:
        return op_pred

    range_match = _INT_RANGE_RE.fullmatch(token)
    if range_match is not None:
        lo = int(range_match.group(1))
        hi = int(range_match.group(2))
        return IntRange(lo=lo, hi=hi)

    if ".." in token:
        raise InputError(
            f"line {line_no} column {col_name!r}: malformed integer range {token!r}"
        )

    if token.startswith("!"):
        raise InputError(
            f"line {line_no} column {col_name!r}: unsupported '!' syntax in {token!r}; use '!=' for negation"
        )

    return Eq(value=_parse_atomic_literal(token, line_no, col_name))


def _split_conjunction(text: str, line_no: int, col_name: str) -> list[str]:
    """Split conjunctions on `and` or `&` outside `{...}` braces."""
    parts: list[str] = []
    buf: list[str] = []
    brace_depth = 0
    idx = 0
    n = len(text)
    while idx < n:
        ch = text[idx]
        if ch == "{":
            brace_depth += 1
            buf.append(ch)
            idx += 1
            continue
        if ch == "}":
            brace_depth -= 1
            if brace_depth < 0:
                raise InputError(
                    f"line {line_no} column {col_name!r}: unmatched '}}' in {text!r}"
                )
            buf.append(ch)
            idx += 1
            continue
        if brace_depth == 0:
            if ch == "&":
                if idx + 1 < n and text[idx + 1] == "&":
                    raise InputError(
                        f"line {line_no} column {col_name!r}: unsupported '&&' in {text!r}; use 'and' or '&'"
                    )
                parts.append("".join(buf))
                buf = []
                idx += 1
                continue
            if (
                text[idx : idx + 3].lower() == "and"
                and (idx == 0 or text[idx - 1].isspace())
                and (idx + 3 == n or text[idx + 3].isspace())
            ):
                parts.append("".join(buf))
                buf = []
                idx += 3
                continue
        buf.append(ch)
        idx += 1
    if brace_depth != 0:
        raise InputError(
            f"line {line_no} column {col_name!r}: unclosed '{{' in {text!r}"
        )
    parts.append("".join(buf))
    return parts


def _parse_cell_predicate(raw: str, line_no: int, col_name: str) -> CellPred:
    text = _unwrap_input_cell(raw, line_no, col_name)
    conjuncts = _split_conjunction(text, line_no, col_name)
    if len(conjuncts) == 1:
        return _parse_single_predicate(
            conjuncts[0], line_no, col_name, allow_unbraced_comma=True
        )
    parsed: list[CellPred] = []
    for part in conjuncts:
        part_stripped = part.strip()
        if not part_stripped:
            raise InputError(
                f"line {line_no} column {col_name!r}: empty operand in conjunction {text!r}"
            )
        pred = _parse_single_predicate(
            part_stripped, line_no, col_name, allow_unbraced_comma=False
        )
        if isinstance(pred, Wildcard):
            raise InputError(
                f"line {line_no} column {col_name!r}: wildcard cannot appear inside conjunction {text!r}"
            )
        parsed.append(pred)
    return AllOf(predicates=tuple(parsed))


def _iter_atomic_preds(pred: CellPred) -> list[CellPred]:
    if isinstance(pred, AllOf):
        items: list[CellPred] = []
        for sub in pred.predicates:
            items.extend(_iter_atomic_preds(sub))
        return items
    if isinstance(pred, Wildcard):
        return []
    return [pred]


def _infer_column_domain(
    col_name: str, preds: Sequence[CellPred], header_line: int
) -> Domain:
    atoms: list[CellPred] = []
    for pred in preds:
        atoms.extend(_iter_atomic_preds(pred))
    if not atoms:
        raise InputError(
            f"line {header_line}: cannot infer domain for wildcard-only column {col_name!r}; declare it in metadata or --inputs"
        )

    has_int_ops = False
    literals: list[str] = []
    for atom in atoms:
        if isinstance(atom, (IntCmp, IntRange)):
            has_int_ops = True
        elif isinstance(atom, (Eq, Neq)):
            literals.append(atom.value)
        elif isinstance(atom, OneOf):
            literals.extend(atom.values)

    int_lits = [lit for lit in literals if _INT_LITERAL_RE.fullmatch(lit) is not None]
    non_int_lits = [lit for lit in literals if _INT_LITERAL_RE.fullmatch(lit) is None]

    if has_int_ops or int_lits:
        if non_int_lits:
            raise InputError(
                f"line {header_line}: column {col_name!r} mixes integers with non-integer literals {sorted(set(non_int_lits))}"
            )
        return IntDomain()

    distinct_lits = tuple(dict.fromkeys(non_int_lits))
    if all(lit.lower() in _TRI_LITERALS for lit in distinct_lits):
        if any(lit.lower() == "unknown" for lit in distinct_lits):
            return TriDomain()
        return BoolDomain()

    return EnumDomain(values=distinct_lits)


def _normalize_bool_tri_pred(
    pred: CellPred, domain: BoolDomain | TriDomain, line_no: int, col_name: str
) -> CellPred:
    allowed_lits = _BOOL_LITERALS if isinstance(domain, BoolDomain) else _TRI_LITERALS
    kind = "bool" if isinstance(domain, BoolDomain) else "tri"
    if isinstance(pred, (Eq, Neq)):
        low = pred.value.lower()
        if low not in allowed_lits:
            raise InputError(
                f"line {line_no} column {col_name!r}: invalid {kind} literal {pred.value!r}"
            )
        return Eq(value=low) if isinstance(pred, Eq) else Neq(value=low)
    if isinstance(pred, OneOf):
        normed: list[str] = []
        for v in pred.values:
            low = v.lower()
            if low not in allowed_lits:
                raise InputError(
                    f"line {line_no} column {col_name!r}: invalid {kind} literal {v!r}"
                )
            normed.append(low)
        return OneOf(values=tuple(normed))
    raise InputError(
        f"line {line_no} column {col_name!r}: integer predicate {pred!r} is invalid for {kind} column"
    )


def _normalize_int_pred(pred: CellPred, line_no: int, col_name: str) -> CellPred:
    if isinstance(pred, (IntCmp, IntRange)):
        return pred
    if isinstance(pred, (Eq, Neq)):
        if _INT_LITERAL_RE.fullmatch(pred.value) is None:
            raise InputError(
                f"line {line_no} column {col_name!r}: expected integer literal, got {pred.value!r}"
            )
        norm = str(int(pred.value))
        return Eq(value=norm) if isinstance(pred, Eq) else Neq(value=norm)
    if isinstance(pred, OneOf):
        bad = [v for v in pred.values if _INT_LITERAL_RE.fullmatch(v) is None]
        if bad:
            raise InputError(
                f"line {line_no} column {col_name!r}: expected integer literals in set, got {bad!r}"
            )
        return OneOf(values=tuple(str(int(v)) for v in pred.values))
    raise AssertionError(f"unhandled integer predicate: {pred!r}")


def _normalize_enum_pred(
    pred: CellPred, domain: EnumDomain, line_no: int, col_name: str
) -> CellPred:
    allowed = set(domain.values)
    if isinstance(pred, (Eq, Neq)):
        if pred.value not in allowed:
            raise InputError(
                f"line {line_no} column {col_name!r}: value {pred.value!r} not in enum {domain.values!r}"
            )
        return pred
    if isinstance(pred, OneOf):
        bad = [v for v in pred.values if v not in allowed]
        if bad:
            raise InputError(
                f"line {line_no} column {col_name!r}: values {bad!r} not in enum {domain.values!r}"
            )
        return pred
    raise InputError(
        f"line {line_no} column {col_name!r}: integer predicate {pred!r} is invalid for enum column"
    )


def _normalize_and_validate_pred(
    pred: CellPred, domain: Domain, line_no: int, col_name: str
) -> CellPred:
    if isinstance(pred, Wildcard):
        return pred
    if isinstance(pred, AllOf):
        return AllOf(
            predicates=tuple(
                _normalize_and_validate_pred(sub, domain, line_no, col_name)
                for sub in pred.predicates
            )
        )
    if isinstance(domain, (BoolDomain, TriDomain)):
        return _normalize_bool_tri_pred(pred, domain, line_no, col_name)
    if isinstance(domain, IntDomain):
        return _normalize_int_pred(pred, line_no, col_name)
    if isinstance(domain, EnumDomain):
        return _normalize_enum_pred(pred, domain, line_no, col_name)
    raise AssertionError(f"unhandled domain: {domain!r}")


def _resolve_columns(
    headers: tuple[str, ...],
    header_line: int,
    double_pipe_split: int | None,
    explicit_outputs: tuple[str, ...] | None,
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    seen: set[str] = set()
    for name in headers:
        if not name:
            raise InputError(f"line {header_line}: empty header column name")
        if name in seen:
            raise InputError(f"line {header_line}: duplicate header column {name!r}")
        seen.add(name)

    if len(headers) < 2:
        raise InputError(
            f"line {header_line}: decision table requires at least 1 input column and 1 output column"
        )

    if explicit_outputs is not None:
        name_to_idx = {name: idx for idx, name in enumerate(headers)}
        output_indices: list[int] = []
        for out_name in explicit_outputs:
            if out_name not in name_to_idx:
                raise InputError(
                    f"line {header_line}: declared output column {out_name!r} not found in headers {headers!r}"
                )
            output_indices.append(name_to_idx[out_name])
        output_set = set(output_indices)
        input_indices = [idx for idx in range(len(headers)) if idx not in output_set]
    elif double_pipe_split is not None:
        if double_pipe_split <= 0 or double_pipe_split >= len(headers):
            raise InputError(f"line {header_line}: invalid '||' column split position")
        input_indices = list(range(double_pipe_split))
        output_indices = list(range(double_pipe_split, len(headers)))
    else:
        input_indices = list(range(len(headers) - 1))
        output_indices = [len(headers) - 1]

    if not input_indices or not output_indices:
        raise InputError(
            f"line {header_line}: decision table requires >= 1 input column and >= 1 output column"
        )
    return tuple(input_indices), tuple(output_indices)


def _build_decision_table(
    raw: _RawTable,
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
        if raw.comment_meta is not None
        else None
    )

    hit_policy: HitPolicy = (
        cli_hit_policy
        if cli_hit_policy is not None
        else (meta.hit_policy if meta is not None and meta.hit_policy else "unique")
    )
    explicit_outputs = (
        cli_outputs
        if cli_outputs is not None
        else (meta.outputs if meta is not None else None)
    )
    declared_inputs = (
        cli_inputs
        if cli_inputs is not None
        else (meta.inputs if meta is not None else None)
    )

    input_indices, output_indices = _resolve_columns(
        raw.headers, raw.header_line, raw.double_pipe_split, explicit_outputs
    )
    input_names = tuple(raw.headers[idx] for idx in input_indices)
    output_names = tuple(raw.headers[idx] for idx in output_indices)

    if declared_inputs is not None:
        input_name_set = set(input_names)
        unknown_inputs = [
            name for name in declared_inputs if name not in input_name_set
        ]
        if unknown_inputs:
            raise InputError(
                f"line {raw.header_line}: declared input columns {unknown_inputs!r} do not match table inputs {input_names!r}"
            )

    parsed_inputs_per_col: list[list[CellPred]] = [[] for _ in input_indices]
    parsed_outputs_per_row: list[tuple[str, ...]] = []

    for row_line, cells in raw.rows:
        for pos, col_idx in enumerate(input_indices):
            pred = _parse_cell_predicate(cells[col_idx], row_line, raw.headers[col_idx])
            parsed_inputs_per_col[pos].append(pred)
        out_vals: list[str] = []
        for col_idx in output_indices:
            out_val = cells[col_idx].strip()
            if not out_val:
                raise InputError(
                    f"line {row_line} column {raw.headers[col_idx]!r}: empty output cell"
                )
            out_vals.append(out_val)
        parsed_outputs_per_row.append(tuple(out_vals))

    columns: list[ColumnSpec] = []
    for pos, col_name in enumerate(input_names):
        if declared_inputs is not None and col_name in declared_inputs:
            domain = declared_inputs[col_name]
        else:
            domain = _infer_column_domain(
                col_name, parsed_inputs_per_col[pos], raw.header_line
            )
        for row_idx, pred in enumerate(parsed_inputs_per_col[pos]):
            row_line = raw.rows[row_idx][0]
            parsed_inputs_per_col[pos][row_idx] = _normalize_and_validate_pred(
                pred, domain, row_line, col_name
            )
        columns.append(ColumnSpec(name=col_name, domain=domain))

    rows = tuple(
        DecisionRow(
            line=raw.rows[r][0],
            row_num=r + 1,
            inputs=tuple(
                parsed_inputs_per_col[c][r] for c in range(len(input_indices))
            ),
            outputs=parsed_outputs_per_row[r],
        )
        for r in range(len(raw.rows))
    )

    return DecisionTable(
        table_index=raw.table_index,
        header_line=raw.header_line,
        hit_policy=hit_policy,
        inputs=tuple(columns),
        outputs=output_names,
        rows=rows,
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
    cli_inputs = (
        _parse_inputs_spec(inputs_spec, None) if inputs_spec is not None else None
    )
    cli_outputs = (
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
        selected = [raw_tables[table_index]]
    else:
        selected = raw_tables

    return [
        _build_decision_table(
            raw,
            cli_hit_policy=hit_policy,
            cli_inputs=cli_inputs,
            cli_outputs=cli_outputs,
        )
        for raw in selected
    ]
