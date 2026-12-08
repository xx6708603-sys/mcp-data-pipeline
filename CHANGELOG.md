# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-08

### Added

- CSV/JSON conversion from strings and files (`csv_to_json`, `json_to_csv`,
  `parse_csv`/`dump_csv`, `parse_json`/`dump_json`, `convert_file`), with
  optional type coercion and stable round-trips.
- Schema inference (`infer_schema`, `infer_type`) for `int`, `float`,
  `bool`, `str`, `null` and `date`, plus validation (`validate`,
  `validate_or_raise`) whose errors locate the row and column.
- Deduplication by full row or key columns (`dedup`, `keep="first"|"last"`)
  and null handling with `fill` / `drop` / `error` strategies
  (`handle_nulls`, `find_nulls`).
- Pipeline orchestration (`Pipeline`, `Step`) with per-step failure policies
  (`fail-fast`, `skip-row`, `collect-errors`), row-wise and whole-dataset
  steps, and a run report (`RunReport`) with per-step row counts, error
  counts and durations. Completed steps keep their report entries when a
  later step fails.
- MCP-style tool interface: `list_tools()` and `call_tool()` dispatch with
  JSON-Schema argument validation and MCP-shaped results.
- `unittest` test suite and a runnable `examples/demo.py`.
