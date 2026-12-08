# mcp-data-pipeline

A zero-dependency, MCP-style data pipeline toolkit for Python 3.11+.
Convert CSV/JSON, infer and validate schemas, deduplicate rows, handle
nulls, and run multi-step pipelines with per-step failure policies and a
run report — using only the Python standard library (`csv`, `json`,
`dataclasses`, `re`, `time`, `pathlib`).

Rows are represented as `list[dict]` throughout. Every operation is also
exposed through an MCP-style tool interface (`list_tools()` / `call_tool()`)
so the same logic can sit behind a Model Context Protocol server without
rewriting it.

## Features

- **CSV <-> JSON conversion** from strings or files, with optional type
  coercion and stable round-trips (CSV -> JSON -> CSV, JSON -> CSV -> JSON).
- **Schema inference and validation** for `int`, `float`, `bool`, `str`,
  `null` and `date`. Validation errors locate the offending cell by row
  and column.
- **Deduplication** by full row or by key columns (`keep="first"` or `"last"`).
- **Null handling** with `fill`, `drop` and `error` strategies, optionally
  scoped to specific columns or per-column fill values.
- **Pipeline orchestration**: an ordered step chain where each step picks a
  failure policy — `fail-fast`, `skip-row` or `collect-errors`. Completed
  steps keep their report entries even when a later step fails.
- **Run reports**: per-step rows in/out, error counts and durations, as
  objects, dicts or a printable summary.
- **MCP-style tools**: `list_tools()` returns tool definitions with
  JSON-Schema `inputSchema`s; `call_tool(name, arguments)` validates
  arguments (required fields, types, enums, unknown keys) and returns
  MCP-shaped results (`content` + `structuredContent` + `isError`).

## Install

No runtime dependencies. From a checkout:

```bash
pip install .
# or, without installing:
PYTHONPATH=src python examples/demo.py
```

Requires Python 3.11 or newer.

## Quick start

```python
from mcp_data_pipeline import (
    Pipeline, dedup_step, fill_nulls_step, infer_schema,
    parse_csv, validate, validate_step,
)

rows = parse_csv("id,name,note\n1,Ada,\n2,Grace,hi\n1,Ada,\n")
print(infer_schema(rows))  # {'id': 'int', 'name': 'str', 'note': 'str'}

schema = {"id": "int", "name": "str", "note": "str"}
print(validate(rows, schema))  # [] when valid; errors locate row/column

result = Pipeline([
    dedup_step(keys=["id"]),
    validate_step(schema, on_error="collect-errors"),
    fill_nulls_step("n/a"),
]).run(rows)
print(result.report.summary())
print(result.rows)
```

## Demo

`examples/demo.py` runs the full flow — conversion, schema inference,
validation with row/column locations, a three-step pipeline, and an
MCP-style tool call. Real output (timings vary by machine):

```text
$ PYTHONPATH=src python examples/demo.py
== inferred schema ==
{'id': 'str', 'name': 'str', 'score': 'float', 'active': 'bool', 'joined': 'date', 'note': 'str'}

== validation errors (row/column located) ==
row 4, column 'id': expected int, got str ('oops')

== pipeline: dedup -> validate (collect-errors) -> fill nulls ==
pipeline status: completed_with_errors  total_errors=1  total_ms=0.1
  [ok] dedup: rows 4 -> 3, errors=0, 0.1 ms
  [completed_with_errors] validate: rows 3 -> 2, errors=1, 0.1 ms
  [ok] fill_nulls: rows 2 -> 2, errors=0, 0.0 ms
[
  {
    "id": "1",
    "name": "Ada",
    "score": "9.5",
    "active": "true",
    "joined": "2026-01-15",
    "note": "n/a"
  },
  {
    "id": "2",
    "name": "Grace",
    "score": "8.0",
    "active": "false",
    "joined": "2026-02-01",
    "note": "hi"
  }
]

== csv_to_json (coerced) ==
[
  {
    "id": 1,
    "name": "Ada"
  },
  {
    "id": 2,
    "name": "Grace"
  }
]
== MCP-style tools ==
['csv_to_json', 'json_to_csv', 'infer_schema', 'validate_rows', 'dedup_rows', 'handle_nulls', 'run_pipeline']
dedup_rows isError: False | rows: 3
```

## Failure policies

| Policy | Behavior |
| --- | --- |
| `fail-fast` | Stop at the first failing step. Later steps are marked `skipped`; completed steps keep their report entries, and the result rows are the last successful output. Pass `raise_on_fail=True` to raise `PipelineError` carrying the report. |
| `skip-row` | Drop rows that fail and continue with the rest. |
| `collect-errors` | Like `skip-row`, but every failure is recorded in the step report and the step ends as `completed_with_errors`. |

Steps can be row-wise (`func(row) -> row | None`, where `None` drops the
row) or whole-dataset (`func(rows) -> rows`). A whole-dataset step under
`skip-row`/`collect-errors` falls back to one-row-at-a-time execution so
good rows survive a batch failure. Built-in factories: `dedup_step`,
`fill_nulls_step`, `drop_nulls_step`, `validate_step`, `coerce_types_step`,
`map_step`, `filter_step`.

## MCP-style tool interface

```python
from mcp_data_pipeline import call_tool, list_tools

[t["name"] for t in list_tools()]
# ['csv_to_json', 'json_to_csv', 'infer_schema', 'validate_rows',
#  'dedup_rows', 'handle_nulls', 'run_pipeline']

result = call_tool("run_pipeline", {
    "rows": [{"id": "1", "note": ""}, {"id": "1", "note": ""}],
    "steps": [
        {"op": "dedup", "keys": ["id"]},
        {"op": "fill_nulls", "fill_value": "n/a"},
        {"op": "coerce_types"},
    ],
})
result["structuredContent"]["rows"]    # [{'id': 1, 'note': 'n/a'}]
result["structuredContent"]["report"]  # per-step rows, errors, durations
```

Unknown tools, missing required arguments, wrong types, bad enum values and
unknown argument keys raise `ToolError`. Execution failures (for example,
malformed JSON) return `isError: True` with the message as text content,
mirroring MCP tool-result conventions.

## Project layout

```text
src/mcp_data_pipeline/
  __init__.py    public API
  convert.py     CSV/JSON parsing, dumping, file conversion
  schema.py      type inference, coercion, validation
  clean.py       dedup and null handling
  pipeline.py    Pipeline, Step, RunReport, step factories
  tools.py       MCP-style list_tools / call_tool
  errors.py      exception types
tests/           unittest suite (convert, schema, clean, pipeline, tools)
examples/demo.py end-to-end demo
```

## Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

The suite covers conversion round-trips, validation error locations,
dedup correctness, all null strategies, pipeline failure isolation
(a failing step does not erase completed steps' reports), and tool
dispatch with argument validation.

## License

MIT — see [LICENSE](LICENSE).
