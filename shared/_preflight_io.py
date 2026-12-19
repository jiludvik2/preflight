"""Shared bounded file/stdin readers, Markdown fence/comment scanners, and safe YAML/atomic-write helpers."""

from __future__ import annotations

import errno
import os
import re
import stat
import sys
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

try:
    import yaml as _yaml_mod
except ImportError:  # pragma: no cover
    yaml_mod: ModuleType | None = None
else:
    yaml_mod = _yaml_mod

MAX_BYTES = 2 * 1024 * 1024

_FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
_FENCE_CLOSE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
PLACEHOLDER_LABEL_RE = re.compile(
    r"\b(?:"
    r"(?i:tier|bucket|band|lane|track|group|category|wave|batch)\s+\d{1,2}"
    r"|"
    r"(?:Tier|TIER|Bucket|BUCKET|Band|BAND|Lane|LANE|Track|TRACK|"
    r"Group|GROUP|Category|CATEGORY|Wave|WAVE|Batch|BATCH)\s+[A-F]"
    r")\b"
)
TRANSIENT_DELIVERY_ID_RE = re.compile(
    r"\b(?:"
    r"PLAN-(?=[A-Z0-9-]*\d)[A-Z0-9]{2,}(?:-[A-Z0-9]+)*"
    r"|(?:PR|MR)\s*#\d+"
    r"|(?i:sprint)\s+\d+"
    r"|(?:Unit|UNIT|Slice|SLICE)\s+(?:"
    r"[1-9]\d*[A-Z](?:\.\d+[A-Z]?)+(?:-\d+)?"
    r"|[1-9]\d*(?:\.\d+[A-Z])+(?:-\d+)?"
    r"|[1-9]\d*\.\d+(?:\.\d+|-\d+)"
    r")"
    r")\b"
)
HTML_APPROVED_TERMS_RE = re.compile(
    r"<!--\s*preflight:approved-terms\s+(?P<terms>[^;>]+?)"
    r";\s*(?:source|approved_by)\s*=\s*\S[^>]*-->",
    re.DOTALL,
)
MERMAID_APPROVED_TERMS_RE = re.compile(
    r"%%\s*preflight:approved-terms\s+(?P<terms>[^;\n]+?)"
    r";\s*(?:source|approved_by)\s*=\s*\S[^\n]*"
)
_HEADING_LINE_RE = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_LIST_PREFIX_RE = re.compile(r"^ {0,3}(?:[-*+]|\d+\.)\s+(.+)$")
_DEF_SPLIT_RE = re.compile(r"\s*(?::|\u2014|\u2013| - )\s*")
_LEADING_SEC_NUM_RE = re.compile(r"^\d+(?:\.\d+)*\.?\s+")
_TRAILING_PAREN_RE = re.compile(r"\s*\([^()]*\)\s*$")
_SENTENCE_BREAK_RE = re.compile(r"[.?!]\s")
_TABLE_SEP_RE = re.compile(r"^:?-{3,}:?$")
_MAX_GLOSSARY_TERM_WORDS = 6


class IoError(Exception):
    """Raised when input files cannot be safely opened, decoded, or written."""


@dataclass(frozen=True)
class FenceBlock:
    """Single Markdown fenced code block with 1-based starting line and content lines."""

    start_line: int
    info: str
    lines: tuple[tuple[int, str], ...]


def _open_regular_fd(path: Path, prefix: str) -> int:
    try:
        lstat_info = os.lstat(path)
    except OSError as error:
        raise IoError(f"{prefix}{path}: {error}") from error
    if stat.S_ISLNK(lstat_info.st_mode):
        raise IoError(f"{prefix}{path}: symlinks are not supported")
    if not stat.S_ISREG(lstat_info.st_mode):
        raise IoError(f"{prefix}{path}: not a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        return os.open(path, flags)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise IoError(f"{prefix}{path}: symlinks are not supported") from error
        raise IoError(f"{prefix}{path}: {error}") from error


def read_regular_bytes(
    path: Path, *, max_bytes: int = MAX_BYTES, label: str = ""
) -> bytes:
    """Read raw bytes from a regular, non-symlink file bounded by max_bytes."""
    prefix = f"cannot read {label} " if label else "cannot read "
    fd = _open_regular_fd(path, prefix)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise IoError(f"{prefix}{path}: not a regular file")
        if st.st_size > max_bytes:
            raise IoError(f"{prefix}{path}: file exceeds {max_bytes} bytes")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            data = bytes(stream.read(max_bytes + 1))
    except OSError as error:
        raise IoError(f"{prefix}{path}: {error}") from error
    finally:
        if fd >= 0:
            os.close(fd)
    if len(data) > max_bytes:
        raise IoError(f"{prefix}{path}: file exceeds {max_bytes} bytes")
    return data


def read_regular_text(
    path: Path, *, max_bytes: int = MAX_BYTES, label: str = ""
) -> str:
    """Read UTF-8 text from a regular, non-symlink file bounded by max_bytes."""
    data = read_regular_bytes(path, max_bytes=max_bytes, label=label)
    try:
        return data.decode("utf-8")
    except UnicodeError as error:
        raise IoError(f"cannot decode UTF-8 in {path}: {error}") from error


def read_stdin_text(*, max_bytes: int = MAX_BYTES) -> str:
    """Read UTF-8 text from standard input within max_bytes."""
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is not None:
        raw = bytes(buffer.read(max_bytes + 1))
        if len(raw) > max_bytes:
            raise IoError(f"cannot read stdin: input exceeds {max_bytes} bytes")
        try:
            return raw.decode("utf-8")
        except UnicodeError as error:
            raise IoError(f"cannot decode UTF-8 from stdin: {error}") from error
    text = sys.stdin.read(max_bytes + 1)
    if len(text.encode("utf-8")) > max_bytes:
        raise IoError(f"cannot read stdin: input exceeds {max_bytes} bytes")
    return text


def read_source_text(source: str, *, max_bytes: int = MAX_BYTES) -> str:
    """Read UTF-8 text from stdin ('-') or a regular, non-symlink file path."""
    if source == "-":
        return read_stdin_text(max_bytes=max_bytes)
    return read_regular_text(Path(source), max_bytes=max_bytes)


def _parse_fence_open(line: str) -> tuple[str, int, str] | None:
    match = _FENCE_OPEN_RE.match(line)
    if not match:
        return None
    delimiter = match.group(1)
    info = match.group(2).strip()
    if delimiter[0] == "`" and "`" in info:
        return None
    return delimiter[0], len(delimiter), info


def _is_fence_close(line: str, delim_char: str, min_len: int) -> bool:
    match = _FENCE_CLOSE_RE.match(line)
    return bool(
        match and match.group(1)[0] == delim_char and len(match.group(1)) >= min_len
    )


def iter_markdown_outside_fences(text: str) -> Iterator[tuple[int, str]]:
    """Yield 1-based (line_no, line_text) pairs outside Markdown code fences."""
    fence: tuple[str, int] | None = None
    for line_no, line in enumerate(text.splitlines(), start=1):
        if fence is not None:
            if _is_fence_close(line, fence[0], fence[1]):
                fence = None
            continue
        opened = _parse_fence_open(line)
        if opened is not None:
            fence = (opened[0], opened[1])
            continue
        yield line_no, line


def iter_fenced_blocks(text: str) -> Iterator[FenceBlock]:
    """Yield closed and EOF-terminated Markdown fenced code blocks."""
    fence_char = ""
    fence_len = 0
    fence_info = ""
    start_line = 0
    collected: list[tuple[int, str]] = []
    in_fence = False

    for line_no, line in enumerate(text.splitlines(), start=1):
        if not in_fence:
            opened = _parse_fence_open(line)
            if opened is None:
                continue
            fence_char, fence_len, fence_info = opened
            start_line = line_no
            collected = []
            in_fence = True
            continue
        if _is_fence_close(line, fence_char, fence_len):
            yield FenceBlock(
                start_line=start_line, info=fence_info, lines=tuple(collected)
            )
            in_fence = False
            continue
        collected.append((line_no, line))

    if in_fence:
        yield FenceBlock(start_line=start_line, info=fence_info, lines=tuple(collected))


def consume_html_comment(
    lines: Sequence[tuple[int, str]], start_idx: int
) -> tuple[str, int]:
    """Collect a single-line or multi-line HTML comment starting at start_idx."""
    chunks: list[str] = []
    idx = start_idx
    while idx < len(lines):
        _, line = lines[idx]
        chunks.append(line)
        if "-->" in line:
            return "\n".join(chunks), idx + 1
        idx += 1
    return "\n".join(chunks), idx


def atomic_write_bytes(target: Path, data: bytes, *, mode: int = 0o600) -> None:
    """Atomically write and fsync bytes to target via a same-directory temp file."""
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}-", dir=target.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            fd = -1
            os.fchmod(stream.fileno(), mode)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, target)
    except Exception:
        if fd >= 0:
            os.close(fd)
        temp_path.unlink(missing_ok=True)
        raise


def yaml_error_summary(error: Exception) -> str:
    """Format a compact line/column location summary for a PyYAML exception."""
    kind = type(error).__name__
    mark = getattr(error, "problem_mark", None)
    if mark is not None:
        line = getattr(mark, "line", None)
        column = getattr(mark, "column", None)
        if isinstance(line, int) and isinstance(column, int):
            return f"{kind} at line {line + 1}, column {column + 1}"
    return kind


def load_unique_yaml(
    text: str, *, path: Path | str, context: str = "YAML"
) -> dict[str, object]:
    """Load a top-level YAML mapping while rejecting non-string or duplicate keys."""
    if yaml_mod is None:
        raise IoError(f"PyYAML is required to load {context}")

    class UniqueKeyLoader(_yaml_mod.SafeLoader):
        pass

    def construct_mapping(
        loader: UniqueKeyLoader, node: _yaml_mod.MappingNode
    ) -> dict[str, object]:
        result: dict[str, object] = {}
        for key_node, value_node in node.value:
            key: object = loader.construct_object(key_node, deep=True)
            if not isinstance(key, str):
                raise IoError(
                    f"mapping key must be a string at line {key_node.start_mark.line + 1}"
                )
            if key in result:
                raise IoError(
                    f"duplicate YAML key {key!r} at line {key_node.start_mark.line + 1}"
                )
            result[key] = loader.construct_object(value_node, deep=True)
        return result

    UniqueKeyLoader.add_constructor(
        yaml_mod.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_mapping
    )
    try:
        value: object = yaml_mod.load(text, Loader=UniqueKeyLoader)
    except yaml_mod.YAMLError as error:
        raise IoError(
            f"invalid {context} in {path}: {yaml_error_summary(error)}"
        ) from error
    if not isinstance(value, dict):
        raise IoError(f"{context} must be a mapping: {path}")
    return {str(k): v for k, v in value.items()}


def norm_term(term: str) -> str:
    """Normalize whitespace and case for governed domain term matching."""
    return re.sub(r"\s+", " ", term.strip()).lower()


def _is_word_ch(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _has_word_bounds(text: str, start: int, end: int) -> bool:
    return (start == 0 or not _is_word_ch(text[start - 1])) and (
        end == len(text) or not _is_word_ch(text[end])
    )


def _phrase_matches_at(
    line_lower: str, start: int, label_norm: str, phrase: str
) -> bool:
    lbl_len = len(label_norm)
    search_pos = 0
    while (rel := phrase.find(label_norm, search_pos)) != -1:
        search_pos = rel + 1
        if not _has_word_bounds(phrase, rel, rel + lbl_len):
            continue
        p_start = start - rel
        p_end = p_start + len(phrase)
        if (
            p_start >= 0
            and p_end <= len(line_lower)
            and line_lower[p_start:p_end] == phrase
            and _has_word_bounds(line_lower, p_start, p_end)
        ):
            return True
    return False


def is_approved_at(
    line_lower: str, start: int, label_norm: str, approved: frozenset[str]
) -> bool:
    """Return True if label_norm at start is covered by an exact or multi-word approved term."""
    if label_norm in approved:
        return True
    return any(
        len(phrase) > len(label_norm)
        and label_norm in phrase
        and _phrase_matches_at(line_lower, start, label_norm, phrase)
        for phrase in approved
    )


def _find_next_comment_start(raw: str, pos: int) -> int:
    scan = pos
    while scan < len(raw):
        c_pos = raw.find("<!--", scan)
        if c_pos == -1:
            return -1
        b_pos = raw.find("`", scan, c_pos)
        if b_pos == -1:
            return c_pos
        b_end = raw.find("`", b_pos + 1)
        if b_end == -1:
            return c_pos
        scan = b_end + 1
    return -1


def _strip_comments_from_line(
    raw: str,
    *,
    in_comment: bool,
    buf: list[str],
    comments: list[str],
) -> tuple[str, bool]:
    parts: list[str] = []
    pos = 0
    while pos < len(raw):
        if in_comment:
            end = raw.find("-->", pos)
            if end == -1:
                buf.append(raw[pos:])
                break
            buf.append(raw[pos : end + 3])
            comments.append("\n".join(buf))
            buf.clear()
            in_comment = False
            pos = end + 3
        else:
            start = _find_next_comment_start(raw, pos)
            if start == -1:
                parts.append(raw[pos:])
                break
            parts.append(raw[pos:start])
            end = raw.find("-->", start + 4)
            if end != -1:
                comments.append(raw[start : end + 3])
                pos = end + 3
            else:
                buf.append(raw[start:])
                in_comment = True
                break
    return "".join(parts), in_comment


def strip_html_comments(
    body_lines: Sequence[tuple[int, str]],
) -> tuple[list[tuple[int, str]], list[str]]:
    """Strip inline and multi-line HTML comments while preserving code spans and trailing text."""
    visible_lines: list[tuple[int, str]] = []
    comments: list[str] = []
    in_comment = False
    buf: list[str] = []
    for line_no, raw in body_lines:
        visible, in_comment = _strip_comments_from_line(
            raw, in_comment=in_comment, buf=buf, comments=comments
        )
        visible_lines.append((line_no, visible))
    return visible_lines, comments


def extract_terms_from_comments(
    comments: Sequence[str], pattern: re.Pattern[str]
) -> set[str]:
    """Extract normalized approved terms from preflight:approved-terms comments."""
    terms: set[str] = set()
    for comment in comments:
        for match in pattern.finditer(comment):
            for raw_term in match.group("terms").split(","):
                if norm := norm_term(raw_term):
                    terms.add(norm)
    return terms


def _clean_term_candidate(raw: str) -> str | None:
    cand = raw.strip().strip("*_").rstrip(".,;:").strip()
    cand = _TRAILING_PAREN_RE.sub("", cand).strip().strip("*_").rstrip(".,;:").strip()
    if not cand or _SENTENCE_BREAK_RE.search(cand):
        return None
    if (
        PLACEHOLDER_LABEL_RE.search(cand) is None
        and TRANSIENT_DELIVERY_ID_RE.search(cand) is None
    ):
        return None
    norm = norm_term(cand)
    return norm if len(norm.split()) <= _MAX_GLOSSARY_TERM_WORDS else None


def _unwrap_declared_code(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == "`" == s[-1] and "`" not in s[1:-1]:
        return s[1:-1]
    return INLINE_CODE_RE.sub(" ", s)


def _split_term_list(raw: str, *, unwrap_code: bool = False) -> list[str]:
    out: list[str] = []
    for seg in re.split(r"[,;]", raw):
        s = seg.strip()
        if not s:
            continue
        if unwrap_code:
            cleaned = s.strip("*_").strip()
            s = _unwrap_declared_code(cleaned)
        if s.strip():
            out.append(s)
    return out


def extract_line_term_candidates(line: str, *, allow_plain_csv: bool) -> list[str]:
    """Return candidate term phrases declared on one Markdown glossary or definition line."""
    raw_stripped = line.strip()
    if not raw_stripped:
        return []
    if hm := _HEADING_LINE_RE.match(raw_stripped):
        head = _LEADING_SEC_NUM_RE.sub("", hm.group(1)).strip()
        return [_unwrap_declared_code(head)]
    if raw_stripped.startswith("|"):
        cells = [c.strip() for c in raw_stripped.strip("|").split("|")]
        if cells and not all(_TABLE_SEP_RE.match(c) for c in cells):
            return _split_term_list(cells[0], unwrap_code=True)
        return []
    if lm := _LIST_PREFIX_RE.match(raw_stripped):
        body = lm.group(1).strip()
    elif allow_plain_csv:
        body = raw_stripped
    else:
        return []
    lhs = (
        _DEF_SPLIT_RE.split(body, maxsplit=1)[0] if _DEF_SPLIT_RE.search(body) else body
    )
    return _split_term_list(lhs, unwrap_code=True)


def collect_declared_terms(
    lines: Sequence[tuple[int, str]], *, allow_plain_csv: bool
) -> set[str]:
    """Extract full governed term phrases containing placeholder tokens from visible lines."""
    terms: set[str] = set()
    for _, line in lines:
        for cand in extract_line_term_candidates(line, allow_plain_csv=allow_plain_csv):
            if clean := _clean_term_candidate(cand):
                terms.add(clean)
    return terms


def extract_glossary_terms(text: str) -> frozenset[str]:
    """Extract full governed term phrases from a glossary or dictionary document."""
    raw_lines = list(iter_markdown_outside_fences(text))
    visible_lines, comments = strip_html_comments(raw_lines)
    terms = extract_terms_from_comments(comments, HTML_APPROVED_TERMS_RE)
    terms.update(
        extract_terms_from_comments(
            [ln for _, ln in raw_lines], MERMAID_APPROVED_TERMS_RE
        )
    )
    terms.update(collect_declared_terms(visible_lines, allow_plain_csv=True))
    return frozenset(terms)


def unwrap_mermaid_label(raw_lbl: str) -> str:
    """Strip outer quotes and Mermaid v10+ markdown-string backtick wrappers."""
    lbl = raw_lbl.strip()
    if len(lbl) >= 2 and lbl[0] == '"' == lbl[-1]:
        inner = lbl[1:-1]
        return (
            inner[1:-1].strip()
            if len(inner) >= 2 and inner[0] == "`" == inner[-1]
            else inner.strip()
        )
    return lbl
