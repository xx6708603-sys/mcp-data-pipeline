"""MCP-style tool interface: a tools list plus ``call_tool`` dispatch.

The shapes mirror the Model Context Protocol's tool listing (name,
description, JSON-Schema ``inputSchema``) and tool results (``content``
blocks plus ``structuredContent``), without depending on any MCP SDK.
Arguments are validated against each tool's schema before dispatch.
"""
from __future__ import annotations

import copy
import json
from typing import Any, Callable

from .clean import dedup, handle_nulls
from .convert import csv_to_json, dump_csv, dump_json, json_to_csv, parse_csv, parse_json
from .errors import ToolError
from .pipeline import Pipeline, Step, coerce_types_step, dedup_step, drop_nulls_step, fill_nulls_step, validate_step
from .schema import infer_schema, validate

_ROWS_SCHEMA = {
    "type": "array",
    "items": {"type": "object"},
    "description": "Rows as an array of objects.",
}

TOOLS: list[dict] = [
    {
        "name": "csv_to_json",
        "description": "Convert CSV text to JSON text, coercing cell types by default.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "coerce": {"type": "boolean", "default": True},
            },
            "required": ["csv_text"],
        },
    },
    {
        "name": "json_to_csv",
        "description": "Convert JSON text (array of objects) to CSV text.",
        "inputSchema": {
            "type": "object",
            "properties": {"json_text": {"type": "string"}},
            "required": ["json_text"],
        },
    },
    {
        "name": "infer_schema",
        "description": "Infer a {column: type} schema from rows (int/float/bool/str/null/date).",
        "inputSchema": {
            "type": "object",
            "properties": {"rows": _ROWS_SCHEMA},
            "required": ["rows"],
        },
    },
    {
        "name": "validate_rows",
        "description": "Validate rows against a schema; errors locate row and column.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": _ROWS_SCHEMA,
                "schema": {"type": "object"},
            },
            "required": ["rows", "schema"],
        },
    },
    {
        "name": "dedup_rows",
        "description": "Remove duplicate rows, by full row or by key columns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": _ROWS_SCHEMA,
                "keys": {"type": "array", "items": {"type": "string"}},
                "keep": {"type": "string", "enum": ["first", "last"]},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "handle_nulls",
        "description": "Apply a null strategy: fill, drop or error.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": _ROWS_SCHEMA,
                "strategy": {"type": "string", "enum": ["fill", "drop", "error"]},
                "fill_value": {},
                "fill_by_column": {"type": "object"},
                "columns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["rows", "strategy"],
        },
    },
    {
        "name": "run_pipeline",
        "description": "Run a declarative pipeline (dedup, fill_nulls, drop_nulls, validate, coerce_types) and return rows plus a run report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": _ROWS_SCHEMA,
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rows", "steps"],
        },
    },
]


def list_tools() -> list[dict]:
    """Return the MCP-style tools list (deep copy; safe to mutate)."""
    return copy.deepcopy(TOOLS)


def _check_type(name: str, value: Any, spec: dict) -> None:
    expected = spec.get("type")
    if expected is None:
        return
    ok = {
        "string": isinstance(value, str),
        "boolean": isinstance(value, bool),
        "array": isinstance(value, list),
        "object": isinstance(value, dict),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "integer": isinstance(value, int) and not isinstance(value, bool),
    }.get(expected, True)
    if not ok:
        raise ToolError(f"argument '{name}' must be of type {expected}, got {type(value).__name__}")
    if expected == "array" and spec.get("items", {}).get("type") == "string":
        for item in value:
            if not isinstance(item, str):
                raise ToolError(f"argument '{name}' must contain only strings")
    if expected == "array" and spec.get("items", {}).get("type") == "object":
        for item in value:
            if not isinstance(item, dict):
                raise ToolError(f"argument '{name}' must contain only objects")
    if "enum" in spec and value not in spec["enum"]:
        raise ToolError(f"argument '{name}' must be one of {spec['enum']}, got {value!r}")


def _validate_arguments(tool: dict, arguments: Any) -> dict:
    if not isinstance(arguments, dict):
        raise ToolError("arguments must be an object")
    schema = tool["inputSchema"]
    props: dict = schema.get("properties", {})
    for required in schema.get("required", []):
        if required not in arguments:
            raise ToolError(f"missing required argument '{required}' for tool '{tool['name']}'")
    for key, value in arguments.items():
        if key not in props:
            raise ToolError(f"unknown argument '{key}' for tool '{tool['name']}'")
        _check_type(key, value, props[key])
    return arguments


def _build_step(spec: dict) -> Step:
    if not isinstance(spec, dict) or "op" not in spec:
        raise ToolError("each pipeline step must be an object with an 'op' field")
    op = spec["op"]
    on_error = spec.get("on_error", "fail-fast")
    name = spec.get("name", op)
    if op == "dedup":
        return dedup_step(spec.get("keys"), on_error=on_error, name=name)
    if op == "fill_nulls":
        return fill_nulls_step(spec.get("fill_value"), fill_by_column=spec.get("fill_by_column"), on_error=on_error, name=name)
    if op == "drop_nulls":
        return drop_nulls_step(on_error=on_error, name=name)
    if op == "validate":
        if "schema" not in spec:
            raise ToolError("validate step requires a 'schema' field")
        return validate_step(spec["schema"], on_error=spec.get("on_error", "collect-errors"), name=name)
    if op == "coerce_types":
        return coerce_types_step(on_error=on_error, name=name)
    raise ToolError(f"unknown pipeline op {op!r}; expected dedup, fill_nulls, drop_nulls, validate or coerce_types")


def _run_pipeline(args: dict) -> dict:
    pipeline = Pipeline([_build_step(s) for s in args["steps"]])
    result = pipeline.run(args["rows"])
    return {"rows": result.rows, "report": result.report.to_dict()}


_HANDLERS: dict[str, Callable[[dict], Any]] = {
    "csv_to_json": lambda a: {"json_text": csv_to_json(a["csv_text"], coerce=a.get("coerce", True))},
    "json_to_csv": lambda a: {"csv_text": json_to_csv(a["json_text"])},
    "infer_schema": lambda a: {"schema": infer_schema(a["rows"])},
    "validate_rows": lambda a: {"valid": not validate(a["rows"], a["schema"]), "errors": validate(a["rows"], a["schema"])},
    "dedup_rows": lambda a: {"rows": dedup(a["rows"], a.get("keys"), keep=a.get("keep", "first"))},
    "handle_nulls": lambda a: {"rows": handle_nulls(a["rows"], a["strategy"], fill_value=a.get("fill_value"), fill_by_column=a.get("fill_by_column"), columns=a.get("columns"))},
    "run_pipeline": _run_pipeline,
}


def call_tool(name: str, arguments: dict | None = None) -> dict:
    """Dispatch an MCP-style tool call.

    Returns ``{"content": [{"type": "text", "text": ...}],
    "structuredContent": {...}, "isError": False}`` on success.
    Raises :class:`ToolError` for an unknown tool or invalid arguments;
    execution failures return ``isError: True`` with the message as text.
    """
    tool = next((t for t in TOOLS if t["name"] == name), None)
    if tool is None:
        raise ToolError(f"unknown tool {name!r}; available: {[t['name'] for t in TOOLS]}")
    args = _validate_arguments(tool, arguments if arguments is not None else {})
    try:
        structured = _HANDLERS[name](args)
    except ToolError:
        raise
    except Exception as exc:  # noqa: BLE001 - reported MCP-style, not raised
        return {
            "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
            "structuredContent": {},
            "isError": True,
        }
    return {
        "content": [{"type": "text", "text": json.dumps(structured, ensure_ascii=False, indent=2)}],
        "structuredContent": structured,
        "isError": False,
    }


__all__ = ["TOOLS", "list_tools", "call_tool", "parse_csv", "parse_json", "dump_csv", "dump_json"]
