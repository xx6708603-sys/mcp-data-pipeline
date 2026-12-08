"""Pipeline orchestration with per-step failure policies and a run report.

Policies:
- ``fail-fast``: stop at the first failing step; completed steps keep their
  report entries and the result rows are the last successful output.
- ``skip-row``: drop rows that fail, continue with the rest.
- ``collect-errors``: like ``skip-row`` but every failure is recorded in the
  step report and the step ends as ``completed_with_errors``.

A step is either whole-dataset (``func(rows) -> rows``) or row-wise
(``func(row) -> row | None``, ``None`` drops the row). For a whole-dataset
step under ``skip-row``/``collect-errors``, a failure falls back to applying
the function one row at a time so good rows survive.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .clean import dedup, handle_nulls
from .convert import coerce_rows
from .errors import PipelineError
from .schema import validate_or_raise

POLICIES = ("fail-fast", "skip-row", "collect-errors")

Rows = list[dict[str, Any]]


@dataclass
class Step:
    name: str
    func: Callable[..., Any]
    on_error: str = "fail-fast"
    row_wise: bool = False

    def __post_init__(self) -> None:
        if self.on_error not in POLICIES:
            raise ValueError(f"on_error must be one of {POLICIES}, got {self.on_error!r}")
        if not callable(self.func):
            raise TypeError("step func must be callable")


@dataclass
class StepReport:
    name: str
    rows_in: int
    rows_out: int
    error_count: int
    duration_ms: float
    status: str  # ok | failed | skipped | completed_with_errors
    errors: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "rows_in": self.rows_in,
            "rows_out": self.rows_out,
            "error_count": self.error_count,
            "duration_ms": round(self.duration_ms, 3),
            "status": self.status,
            "errors": self.errors,
        }


@dataclass
class RunReport:
    steps: list[StepReport] = field(default_factory=list)
    status: str = "ok"  # ok | failed | completed_with_errors

    @property
    def total_duration_ms(self) -> float:
        return sum(s.duration_ms for s in self.steps)

    @property
    def total_errors(self) -> int:
        return sum(s.error_count for s in self.steps)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "total_duration_ms": round(self.total_duration_ms, 3),
            "total_errors": self.total_errors,
            "steps": [s.to_dict() for s in self.steps],
        }

    def summary(self) -> str:
        lines = [f"pipeline status: {self.status}  total_errors={self.total_errors}  total_ms={self.total_duration_ms:.1f}"]
        for s in self.steps:
            lines.append(
                f"  [{s.status}] {s.name}: rows {s.rows_in} -> {s.rows_out}, "
                f"errors={s.error_count}, {s.duration_ms:.1f} ms"
            )
        return "\n".join(lines)


@dataclass
class PipelineResult:
    rows: Rows
    report: RunReport


class Pipeline:
    """An ordered chain of steps."""

    def __init__(self, steps: list[Step] | None = None) -> None:
        self.steps: list[Step] = list(steps or [])

    def add_step(self, step: Step) -> "Pipeline":
        self.steps.append(step)
        return self

    def _run_row_wise(self, step: Step, rows: Rows, report: StepReport) -> Rows | None:
        out: Rows = []
        for idx, row in enumerate(rows, start=1):
            try:
                result = step.func(dict(row))
            except Exception as exc:  # noqa: BLE001 - policy decides what happens
                err = {"row": idx, "error": f"{type(exc).__name__}: {exc}"}
                report.errors.append(err)
                if step.on_error == "fail-fast":
                    return None
                continue  # skip-row and collect-errors both drop the row
            if result is not None:
                out.append(result)
        return out

    def _run_whole(self, step: Step, rows: Rows, report: StepReport) -> Rows | None:
        try:
            result = step.func([dict(r) for r in rows])
            if not isinstance(result, list):
                raise TypeError(f"step {step.name!r} must return a list of rows")
            return result
        except Exception as exc:  # noqa: BLE001
            if step.on_error == "fail-fast":
                report.errors.append({"row": None, "error": f"{type(exc).__name__}: {exc}"})
                return None
            # Fall back to one row at a time so good rows survive.
            out: Rows = []
            for idx, row in enumerate(rows, start=1):
                try:
                    single = step.func([dict(row)])
                except Exception as row_exc:  # noqa: BLE001
                    report.errors.append({"row": idx, "error": f"{type(row_exc).__name__}: {row_exc}"})
                    continue
                out.extend(single)
            if not report.errors:
                report.errors.append({"row": None, "error": f"{type(exc).__name__}: {exc}"})
            return out

    def run(self, rows: Rows, *, raise_on_fail: bool = False) -> PipelineResult:
        """Run the chain. Completed steps always keep their report entries."""
        report = RunReport()
        current: Rows = [dict(r) for r in rows]
        failed = False
        for step in self.steps:
            if failed:
                report.steps.append(StepReport(step.name, len(current), len(current), 0, 0.0, "skipped"))
                continue
            step_report = StepReport(step.name, len(current), len(current), 0, 0.0, "ok")
            start = time.perf_counter()
            result = self._run_row_wise(step, current, step_report) if step.row_wise else self._run_whole(step, current, step_report)
            step_report.duration_ms = (time.perf_counter() - start) * 1000.0
            step_report.error_count = len(step_report.errors)
            if result is None:
                step_report.status = "failed"
                step_report.rows_out = len(current)
                report.steps.append(step_report)
                failed = True
                report.status = "failed"
                continue
            current = result
            step_report.rows_out = len(current)
            if step_report.error_count:
                step_report.status = "completed_with_errors"
                if report.status == "ok":
                    report.status = "completed_with_errors"
            report.steps.append(step_report)
        if failed and raise_on_fail:
            raise PipelineError("pipeline failed (fail-fast); see report", report=report)
        return PipelineResult(rows=current, report=report)


# --- Step factories -------------------------------------------------------

def dedup_step(keys: list[str] | None = None, *, on_error: str = "fail-fast", name: str = "dedup") -> Step:
    return Step(name, lambda rows: dedup(rows, keys), on_error=on_error)


def fill_nulls_step(fill_value: Any = None, *, fill_by_column: dict | None = None,
                    on_error: str = "fail-fast", name: str = "fill_nulls") -> Step:
    return Step(name, lambda rows: handle_nulls(rows, "fill", fill_value=fill_value, fill_by_column=fill_by_column), on_error=on_error)


def drop_nulls_step(*, on_error: str = "fail-fast", name: str = "drop_nulls") -> Step:
    return Step(name, lambda rows: handle_nulls(rows, "drop"), on_error=on_error)


def validate_step(schema: dict[str, str], *, on_error: str = "collect-errors", name: str = "validate") -> Step:
    def _validate_row(row: dict) -> dict:
        return validate_or_raise([row], schema)[0]
    return Step(name, _validate_row, on_error=on_error, row_wise=True)


def coerce_types_step(*, on_error: str = "fail-fast", name: str = "coerce_types") -> Step:
    return Step(name, coerce_rows, on_error=on_error)


def map_step(func: Callable[[dict], dict | None], *, on_error: str = "skip-row", name: str = "map") -> Step:
    return Step(name, func, on_error=on_error, row_wise=True)


def filter_step(predicate: Callable[[dict], bool], *, on_error: str = "skip-row", name: str = "filter") -> Step:
    return Step(name, lambda row: row if predicate(row) else None, on_error=on_error, row_wise=True)
