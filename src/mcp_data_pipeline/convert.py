"""CSV <-> JSON conversion using only the standard library.

Rows are represented as ``list[dict[str, Any]]`` throughout the package.
CSV parsing yields raw strings (empty cells stay ``""``); type coercion is
an explicit, optional step so round-trips are predictable.
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from .errors import ConversionError
from .schema import coerce_value


def parse_csv(text: str) -> list[dict[str, Any]]:
    """Parse CSV text (with a header row) into a list of row dicts."""
    if not isinstance(text, str):
        raise ConversionError("CSV input must be a string")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return []
    rows: list[dict[str, Any]] = []
    for raw in reader:
        # DictReader uses None as key for surplus columns; reject those rows.
        if None in raw:
            raise ConversionError(f"CSV row has more fields than the header: {raw[None]!r}")
        rows.append({k: ("" if v is None else v) for k, v in raw.items()})
    return rows


def dump_csv(rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> str:
    """Serialize rows to CSV text. Field order follows first-seen keys."""
    if fieldnames is None:
        seen: list[str] = []
        for row in rows:
            for key in row:
                if key not in seen:
                    seen.append(key)
        fieldnames = seen
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fieldnames, lineterminator="\n")
    if fieldnames:
        writer.writeheader()
    for row in rows:
        writer.writerow({k: _csv_cell(row.get(k, "")) for k in fieldnames})
    return out.getvalue()


def _csv_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def parse_json(text: str) -> list[dict[str, Any]]:
    """Parse JSON text holding an array of objects (or a single object)."""
    if not isinstance(text, str):
        raise ConversionError("JSON input must be a string")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConversionError(f"invalid JSON: {exc}") from exc
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        for i, item in enumerate(data):
            if not isinstance(item, dict):
                raise ConversionError(f"JSON array item {i} is not an object")
        return data
    raise ConversionError("JSON input must be an object or an array of objects")


def dump_json(rows: list[dict[str, Any]], *, indent: int | None = 2) -> str:
    """Serialize rows to JSON text (array of objects)."""
    return json.dumps(rows, indent=indent, ensure_ascii=False)


def coerce_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return rows with string cells coerced to int/float/bool/null/date-str."""
    return [{k: coerce_value(v) for k, v in row.items()} for row in rows]


def csv_to_json(text: str, *, coerce: bool = True, indent: int | None = 2) -> str:
    """Convert CSV text to JSON text. Coerces cell types by default."""
    rows = parse_csv(text)
    if coerce:
        rows = coerce_rows(rows)
    return dump_json(rows, indent=indent)


def json_to_csv(text: str) -> str:
    """Convert JSON text (array of objects) to CSV text."""
    return dump_csv(parse_json(text))


def convert_file(input_path: str | Path, output_path: str | Path, *, coerce: bool = True) -> Path:
    """Convert a .csv file to .json or a .json file to .csv, by extension."""
    src, dst = Path(input_path), Path(output_path)
    text = src.read_text(encoding="utf-8")
    suffix = src.suffix.lower()
    if suffix == ".csv":
        result = csv_to_json(text, coerce=coerce)
    elif suffix == ".json":
        result = json_to_csv(text)
    else:
        raise ConversionError(f"unsupported input extension: {src.suffix!r} (expected .csv or .json)")
    dst.write_text(result, encoding="utf-8")
    return dst
