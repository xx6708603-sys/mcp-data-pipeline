import unittest

from mcp_data_pipeline import (
    Pipeline,
    PipelineError,
    Step,
    dedup_step,
    fill_nulls_step,
    map_step,
    validate_step,
)

ROWS = [
    {"id": "1", "name": "Ada", "note": ""},
    {"id": "2", "name": "Grace", "note": "hi"},
    {"id": "1", "name": "Ada", "note": ""},
    {"id": "bad", "name": "Lin", "note": "x"},
]


def explode(rows):
    raise RuntimeError("boom")


class PipelineTests(unittest.TestCase):
    def test_happy_path_report(self):
        result = Pipeline([dedup_step(keys=["id"]), fill_nulls_step("n/a")]).run(ROWS)
        self.assertEqual(result.report.status, "ok")
        self.assertEqual(len(result.rows), 3)
        steps = result.report.to_dict()["steps"]
        self.assertEqual([(s["name"], s["rows_in"], s["rows_out"]) for s in steps],
                         [("dedup", 4, 3), ("fill_nulls", 3, 3)])
        self.assertTrue(all(s["duration_ms"] >= 0 for s in steps))
        self.assertIn("pipeline status: ok", result.report.summary())

    def test_fail_fast_preserves_completed_step_reports(self):
        pipeline = Pipeline([
            dedup_step(keys=["id"]),
            Step("explode", explode, on_error="fail-fast"),
            fill_nulls_step("n/a"),
        ])
        result = pipeline.run(ROWS)
        self.assertEqual(result.report.status, "failed")
        statuses = [(s.name, s.status) for s in result.report.steps]
        self.assertEqual(statuses, [("dedup", "ok"), ("explode", "failed"), ("fill_nulls", "skipped")])
        # The completed step's numbers survive the later failure.
        self.assertEqual((result.report.steps[0].rows_in, result.report.steps[0].rows_out), (4, 3))
        # Rows are the last successful output.
        self.assertEqual(len(result.rows), 3)

    def test_fail_fast_raise_on_fail_carries_report(self):
        pipeline = Pipeline([dedup_step(keys=["id"]), Step("explode", explode)])
        with self.assertRaises(PipelineError) as ctx:
            pipeline.run(ROWS, raise_on_fail=True)
        self.assertEqual(ctx.exception.report.steps[0].status, "ok")

    def test_skip_row_drops_failing_rows(self):
        def parse_id(row):
            row["id"] = int(row["id"])  # raises on "bad"
            return row

        result = Pipeline([map_step(parse_id, on_error="skip-row", name="parse_id")]).run(ROWS)
        self.assertEqual([r["id"] for r in result.rows], [1, 2, 1])
        step = result.report.steps[0]
        self.assertEqual(step.error_count, 1)
        self.assertEqual(step.errors[0]["row"], 4)

    def test_collect_errors_validate_step(self):
        schema = {"id": "int", "name": "str", "note": "str"}
        result = Pipeline([validate_step(schema, on_error="collect-errors")]).run(ROWS)
        self.assertEqual(result.report.status, "completed_with_errors")
        self.assertEqual(len(result.rows), 3)  # "bad" id row dropped, rest kept
        step = result.report.steps[0]
        self.assertEqual(step.status, "completed_with_errors")
        self.assertEqual(step.error_count, 1)

    def test_whole_step_collect_errors_falls_back_per_row(self):
        def require_int_id(rows):
            for r in rows:
                int(r["id"])  # raises for the whole batch on "bad"
            return rows

        result = Pipeline([Step("require_int", require_int_id, on_error="collect-errors")]).run(ROWS)
        self.assertEqual(len(result.rows), 3)
        self.assertEqual(result.report.steps[0].error_count, 1)
        self.assertEqual(result.report.steps[0].errors[0]["row"], 4)

    def test_row_wise_none_drops_row(self):
        result = Pipeline([map_step(lambda r: r if r["name"] != "Lin" else None)]).run(ROWS)
        self.assertEqual([r["name"] for r in result.rows], ["Ada", "Grace", "Ada"])

    def test_invalid_policy_rejected(self):
        with self.assertRaises(ValueError):
            Step("x", lambda rows: rows, on_error="retry-forever")

    def test_empty_pipeline(self):
        result = Pipeline().run(ROWS)
        self.assertEqual(result.report.status, "ok")
        self.assertEqual(result.rows, ROWS)


if __name__ == "__main__":
    unittest.main()
