"""Error types for mcp-data-pipeline."""
from __future__ import annotations


class DataPipelineError(Exception):
    """Base error for this package."""


class ConversionError(DataPipelineError):
    """Raised when CSV/JSON conversion fails."""


class ValidationFailed(DataPipelineError):
    """Raised when schema validation fails and errors are requested as an exception."""

    def __init__(self, errors: list[dict]) -> None:
        self.errors = errors
        first = errors[0] if errors else {}
        super().__init__(
            f"validation failed with {len(errors)} error(s); first: {first}"
        )


class NullValueError(DataPipelineError):
    """Raised by the ``error`` null-handling strategy."""

    def __init__(self, locations: list[dict]) -> None:
        self.locations = locations
        super().__init__(f"null value(s) found at {locations}")


class PipelineError(DataPipelineError):
    """Raised (only when requested) when a pipeline step fails under fail-fast."""

    def __init__(self, message: str, report=None) -> None:
        super().__init__(message)
        self.report = report


class ToolError(DataPipelineError):
    """Raised for unknown tools or invalid tool arguments."""
