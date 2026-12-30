"""Reading an ESP-IDF partition CSV: the one parser for every place that needs it."""

from __future__ import annotations

from typing import Iterator


def parse_size(text: str) -> int | None:
    """A size or offset of a partition CSV: decimal, 0x..., or with the ESP-IDF suffixes K and M. None: not a number."""
    text = text.strip()
    factor = {"K": 1024, "M": 1024 * 1024}.get(text[-1:].upper(), 1)
    try:
        return int(text[:-1] if factor > 1 else text, 0) * factor
    except ValueError:
        return None


def rows(text: str) -> Iterator[list[str]]:
    """The columns (name, type, subtype, offset, size, ...) of every partition line; comments are left out."""
    for line in text.splitlines():
        cols = [c.strip() for c in line.split("#")[0].split(",")]
        if len(cols) >= 5:
            yield cols


def size_text(text: str, name: str) -> str | None:
    """The size column of the partition `name` as written, or None."""
    return next((cols[4] for cols in rows(text) if cols[0] == name), None)
