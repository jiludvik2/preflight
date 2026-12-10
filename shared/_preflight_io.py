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
