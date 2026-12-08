"""End-to-end demo: convert, infer, validate, clean and run a pipeline.

Run with:  PYTHONPATH=src python examples/demo.py
"""
import json

from mcp_data_pipeline import (
    Pipeline,
    call_tool,
    csv_to_json,
    dedup_step,
    fill_nulls_step,
    infer_schema,
    list_tools,
    parse_csv,
    validate,
    validate_step,
)

CSV_TEXT = """id,name,score,active,joined,note
1,Ada,9.5,true,2026-01-15,
2,Grace,8.0,false,2026-02-01,hi
1,Ada,9.5,true,2026-01-15,
oops,Lin,7.5,true,2026-03-01,x
"""

SCHEMA = {"id": "int", "name": "str", "score": "float", "active": "bool", "joined": "date", "note": "str"}


def main() -> None:
    rows = parse_csv(CSV_TEXT)
    print("== inferred schema ==")
    print(infer_schema(rows))

    print("\n== validation errors (row/column located) ==")
    for err in validate(rows, SCHEMA):
        print(err["message"])

    print("\n== pipeline: dedup -> validate (collect-errors) -> fill nulls ==")
    result = Pipeline([
        dedup_step(keys=["id"]),
        validate_step(SCHEMA, on_error="collect-errors"),
        fill_nulls_step("n/a"),
    ]).run(rows)
    print(result.report.summary())
    print(json.dumps(result.rows, indent=2))

    print("\n== csv_to_json (coerced) ==")
    print(csv_to_json("id,name\n1,Ada\n2,Grace\n"))

    print("== MCP-style tools ==")
    print([t["name"] for t in list_tools()])
    outcome = call_tool("dedup_rows", {"rows": rows, "keys": ["id"]})
    print("dedup_rows isError:", outcome["isError"], "| rows:", len(outcome["structuredContent"]["rows"]))


if __name__ == "__main__":
    main()
