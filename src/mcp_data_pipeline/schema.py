"""Schema inference and validation.

Supported types: ``int``, ``float``, ``bool``, ``str``, ``null``, ``date``.
Validation errors locate the offending cell by 1-based data row and column name.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

from .errors import ValidationFailed

TYPES = ("int", "float", "bool", "str", "null", "date")

_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$")

_BOOL_WORDS = {"true": True, "false": False}
_NULL_WORDS = {"null", "none"}


def _is_date_string(value: str) -> bool:
    if not _DATE_RE.match(value):
        return False
    text = value.replace("Z", "+00:00")
    try:
        if "T" in text or " " in text:
            _dt.datetime.fromisoformat(text)
        else:
            _dt.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def infer_type(value: Any) -> str:
    """Infer the schema type of a single value (strings are inspected)."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, (_dt.date, _dt.datetime)):
        return "date"
    if isinstance(value, str):
        s = value.strip()
        if s == "" or s.lower() in _NULL_WORDS:
            return "null"
        if s.lower() in _BOOL_WORDS:
            return "bool"
        if _INT_RE.match(s):
            return "int"
        if _FLOAT_RE.match(s) and ("." in s or "e" in s.lower()):
            return "float"
        if _is_date_string(s):
            return "date"
        return "str"
    return "str"


def coerce_value(value: Any) -> Any:
    """Coerce a string cell to its inferred Python value; pass others through."""
    if not isinstance(value, str):
        return value
    t = infer_type(value)
    s = value.strip()
    if t == "null":
        return None if s.lower() in _NULL_WORDS or s == "" else value
    if t == "bool":
        return _BOOL_WORDS[s.lower()]
    if t == "int":
        return int(s)
    if t == "float":
        return float(s)
    # date stays an ISO string (JSON-friendly); str is returned untouched.
    return value


def _merge_types(a: str, b: str) -> str:
    if a == b:
        return a
    if a == "null":
        return b
    if b == "null":
        return a
    if {a, b} == {"int", "float"}:
        return "float"
    return "str"


def infer_schema(rows: list[dict[str, Any]]) -> dict[str, str]:
    """Infer a ``{column: type}`` schema from rows. Nulls do not widen a type."""
    schema: dict[str, str] = {}
    for row in rows:
        for key, value in row.items():
            t = infer_type(value)
            schema[key] = _merge_types(schema[key], t) if key in schema else t
    return schema


def _matches(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None or value == ""
    if expected == "str":
        # An empty string is a valid string. Typed non-strings (numbers,
        # booleans from JSON) are not strings; string cells that merely look
        # numeric are fine because CSV has no other types.
        return isinstance(value, str)
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return False
    actual = infer_type(value)
    if expected == "float":
        return actual in ("int", "float")
    return actual == expected


def validate(rows: list[dict[str, Any]], schema: dict[str, str], *, allow_extra: bool = True) -> list[dict]:
    """Validate rows against a schema.

    Returns a list of error dicts, each with ``row`` (1-based data row),
    ``column``, ``expected``, ``actual``, ``value`` and ``message``.
    An empty list means the data is valid.
    """
    for col, t in schema.items():
        if t not in TYPES:
            raise ValueError(f"unknown schema type {t!r} for column {col!r}; expected one of {TYPES}")
    errors: list[dict] = []
    for idx, row in enumerate(rows, start=1):
        for col, expected in schema.items():
            if col not in row:
                errors.append({
                    "row": idx, "column": col, "expected": expected,
                    "actual": "missing", "value": None,
                    "message": f"row {idx}, column '{col}': missing column (expected {expected})",
                })
                continue
            value = row[col]
            if not _matches(value, expected):
                actual = infer_type(value)
                errors.append({
                    "row": idx, "column": col, "expected": expected,
                    "actual": actual, "value": value,
                    "message": f"row {idx}, column '{col}': expected {expected}, got {actual} ({value!r})",
                })
        if not allow_extra:
            for col in row:
                if col not in schema:
                    errors.append({
                        "row": idx, "column": col, "expected": "absent",
                        "actual": infer_type(row[col]), "value": row[col],
                        "message": f"row {idx}, column '{col}': unexpected column",
                    })
    return errors


def validate_or_raise(rows: list[dict[str, Any]], schema: dict[str, str], **kwargs: Any) -> list[dict[str, Any]]:
    """Validate and raise :class:`ValidationFailed` on any error; else return rows."""
    errors = validate(rows, schema, **kwargs)
    if errors:
        raise ValidationFailed(errors)
    return rows
