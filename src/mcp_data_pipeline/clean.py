"""Deduplication and null handling."""
from __future__ import annotations

import json
from typing import Any

from .errors import NullValueError

NULL_STRATEGIES = ("fill", "drop", "error")


def is_null(value: Any) -> bool:
    """A value is null when it is ``None`` or an empty string."""
    return value is None or value == ""


def _row_key(row: dict[str, Any], keys: list[str] | None) -> str:
    if keys is None:
        items = sorted(row.items())
    else:
        items = [(k, row.get(k)) for k in keys]
    # json with sort_keys gives a stable, hashable fingerprint for any scalars.
    return json.dumps(items, sort_keys=True, default=str)


def dedup(rows: list[dict[str, Any]], keys: list[str] | None = None, *, keep: str = "first") -> list[dict[str, Any]]:
    """Remove duplicate rows, by full row or by the given key columns.

    ``keep`` is ``"first"`` or ``"last"`` (order of kept rows is preserved).
    """
    if keep not in ("first", "last"):
        raise ValueError(f"keep must be 'first' or 'last', got {keep!r}")
    if keep == "first":
        seen: set[str] = set()
        out: list[dict[str, Any]] = []
        for row in rows:
            k = _row_key(row, keys)
            if k not in seen:
                seen.add(k)
                out.append(row)
        return out
    last_index: dict[str, int] = {}
    for i, row in enumerate(rows):
        last_index[_row_key(row, keys)] = i
    keep_idx = set(last_index.values())
    return [row for i, row in enumerate(rows) if i in keep_idx]


def find_nulls(rows: list[dict[str, Any]], columns: list[str] | None = None) -> list[dict]:
    """Return ``{row, column}`` locations (1-based row) of null cells."""
    locations: list[dict] = []
    for idx, row in enumerate(rows, start=1):
        cols = columns if columns is not None else list(row.keys())
        for col in cols:
            if col in row and is_null(row[col]):
                locations.append({"row": idx, "column": col})
    return locations


def handle_nulls(
    rows: list[dict[str, Any]],
    strategy: str = "fill",
    *,
    fill_value: Any = None,
    fill_by_column: dict[str, Any] | None = None,
    columns: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Apply a null strategy: ``fill``, ``drop`` (drop rows) or ``error``.

    ``fill_by_column`` overrides ``fill_value`` per column. ``columns``
    restricts which columns are considered (default: all).
    """
    if strategy not in NULL_STRATEGIES:
        raise ValueError(f"strategy must be one of {NULL_STRATEGIES}, got {strategy!r}")
    if strategy == "error":
        locations = find_nulls(rows, columns)
        if locations:
            raise NullValueError(locations)
        return [dict(r) for r in rows]
    if strategy == "drop":
        out: list[dict[str, Any]] = []
        for row in rows:
            cols = columns if columns is not None else list(row.keys())
            if any(col in row and is_null(row[col]) for col in cols):
                continue
            out.append(dict(row))
        return out
    # fill
    fill_by_column = fill_by_column or {}
    out = []
    for row in rows:
        new = dict(row)
        cols = columns if columns is not None else list(new.keys())
        for col in cols:
            if col in new and is_null(new[col]):
                new[col] = fill_by_column.get(col, fill_value)
        out.append(new)
    return out
