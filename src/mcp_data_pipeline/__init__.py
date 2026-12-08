"""mcp-data-pipeline: a zero-dependency, MCP-style data pipeline toolkit.

Convert CSV/JSON, infer and validate schemas, deduplicate, handle nulls,
and run multi-step pipelines with per-step failure policies and a run
report — all with the Python standard library only.
"""
from .clean import dedup, find_nulls, handle_nulls, is_null
from .convert import (
    coerce_rows,
    convert_file,
    csv_to_json,
    dump_csv,
    dump_json,
    json_to_csv,
    parse_csv,
    parse_json,
)
from .errors import (
    ConversionError,
    DataPipelineError,
    NullValueError,
    PipelineError,
    ToolError,
    ValidationFailed,
)
from .pipeline import (
    Pipeline,
    PipelineResult,
    RunReport,
    Step,
    StepReport,
    coerce_types_step,
    dedup_step,
    drop_nulls_step,
    fill_nulls_step,
    filter_step,
    map_step,
    validate_step,
)
from .schema import coerce_value, infer_schema, infer_type, validate, validate_or_raise
from .tools import TOOLS, call_tool, list_tools

__version__ = "0.1.0"

__all__ = [
    "__version__",
    # convert
    "parse_csv", "dump_csv", "parse_json", "dump_json",
    "csv_to_json", "json_to_csv", "coerce_rows", "convert_file",
    # schema
    "infer_type", "infer_schema", "coerce_value", "validate", "validate_or_raise",
    # clean
    "dedup", "handle_nulls", "find_nulls", "is_null",
    # pipeline
    "Pipeline", "Step", "StepReport", "RunReport", "PipelineResult",
    "dedup_step", "fill_nulls_step", "drop_nulls_step", "validate_step",
    "coerce_types_step", "map_step", "filter_step",
    # tools
    "TOOLS", "list_tools", "call_tool",
    # errors
    "DataPipelineError", "ConversionError", "ValidationFailed",
    "NullValueError", "PipelineError", "ToolError",
]
