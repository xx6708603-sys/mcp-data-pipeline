import unittest

from mcp_data_pipeline import ValidationFailed, infer_schema, infer_type, validate, validate_or_raise


class InferTypeTests(unittest.TestCase):
    def test_scalar_types(self):
        self.assertEqual(infer_type(3), "int")
        self.assertEqual(infer_type(3.5), "float")
        self.assertEqual(infer_type(True), "bool")
        self.assertEqual(infer_type(None), "null")
        self.assertEqual(infer_type("Ada"), "str")

    def test_string_types(self):
        self.assertEqual(infer_type("42"), "int")
        self.assertEqual(infer_type("-7"), "int")
        self.assertEqual(infer_type("3.14"), "float")
        self.assertEqual(infer_type("1e3"), "float")
        self.assertEqual(infer_type("true"), "bool")
        self.assertEqual(infer_type("False"), "bool")
        self.assertEqual(infer_type(""), "null")
        self.assertEqual(infer_type("2026-01-15"), "date")
        self.assertEqual(infer_type("2026-01-15T10:30:00"), "date")
        self.assertEqual(infer_type("2026-13-40"), "str")  # invalid date

    def test_bool_is_not_int(self):
        self.assertEqual(infer_type(True), "bool")


class InferSchemaTests(unittest.TestCase):
    def test_infer_schema(self):
        rows = [
            {"id": "1", "score": "9.5", "name": "Ada", "active": "true", "joined": "2026-01-15", "note": ""},
            {"id": "2", "score": "8", "name": "Grace", "active": "false", "joined": "2026-02-01", "note": "hi"},
        ]
        self.assertEqual(
            infer_schema(rows),
            {"id": "int", "score": "float", "name": "str", "active": "bool", "joined": "date", "note": "str"},
        )

    def test_mixed_int_and_text_becomes_str(self):
        self.assertEqual(infer_schema([{"a": "1"}, {"a": "x"}]), {"a": "str"})

    def test_all_null_column(self):
        self.assertEqual(infer_schema([{"a": ""}, {"a": None}]), {"a": "null"})


class ValidateTests(unittest.TestCase):
    SCHEMA = {"id": "int", "name": "str", "score": "float", "joined": "date"}

    def test_valid_rows(self):
        rows = [{"id": 1, "name": "Ada", "score": 9.5, "joined": "2026-01-15"}]
        self.assertEqual(validate(rows, self.SCHEMA), [])

    def test_error_locates_row_and_column(self):
        rows = [
            {"id": 1, "name": "Ada", "score": 9.5, "joined": "2026-01-15"},
            {"id": "oops", "name": "Grace", "score": 8.0, "joined": "2026-02-01"},
            {"id": 3, "name": "Lin", "score": 7.5, "joined": "not-a-date"},
        ]
        errors = validate(rows, self.SCHEMA)
        self.assertEqual(len(errors), 2)
        self.assertEqual((errors[0]["row"], errors[0]["column"], errors[0]["expected"], errors[0]["actual"]),
                         (2, "id", "int", "str"))
        self.assertEqual((errors[1]["row"], errors[1]["column"]), (3, "joined"))
        self.assertIn("row 2", errors[0]["message"])

    def test_missing_column_reported(self):
        errors = validate([{"id": 1}], self.SCHEMA)
        missing = {e["column"] for e in errors if e["actual"] == "missing"}
        self.assertEqual(missing, {"name", "score", "joined"})

    def test_null_fails_non_null_type(self):
        errors = validate([{"id": None, "name": "Ada", "score": 1.0, "joined": "2026-01-15"}], self.SCHEMA)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["actual"], "null")

    def test_int_accepted_as_float_but_bool_rejected_as_int(self):
        rows = [{"id": True, "name": "Ada", "score": 9, "joined": "2026-01-15"}]
        errors = validate(rows, self.SCHEMA)
        self.assertEqual([(e["column"], e["actual"]) for e in errors], [("id", "bool")])

    def test_validate_or_raise(self):
        with self.assertRaises(ValidationFailed) as ctx:
            validate_or_raise([{"id": "x", "name": "A", "score": 1.0, "joined": "2026-01-15"}], self.SCHEMA)
        self.assertEqual(ctx.exception.errors[0]["column"], "id")

    def test_unknown_schema_type_raises(self):
        with self.assertRaises(ValueError):
            validate([], {"a": "uuid"})


if __name__ == "__main__":
    unittest.main()
