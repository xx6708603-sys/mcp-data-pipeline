import unittest

from mcp_data_pipeline import ToolError, call_tool, list_tools


class ListToolsTests(unittest.TestCase):
    def test_tools_list_shape(self):
        tools = list_tools()
        names = [t["name"] for t in tools]
        self.assertEqual(
            names,
            ["csv_to_json", "json_to_csv", "infer_schema", "validate_rows",
             "dedup_rows", "handle_nulls", "run_pipeline"],
        )
        for tool in tools:
            self.assertIn("description", tool)
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertIn("required", tool["inputSchema"])

    def test_list_tools_returns_copy(self):
        list_tools()[0]["name"] = "mutated"
        self.assertEqual(list_tools()[0]["name"], "csv_to_json")


class CallToolTests(unittest.TestCase):
    def test_csv_to_json_tool(self):
        result = call_tool("csv_to_json", {"csv_text": "id,name\n1,Ada\n"})
        self.assertFalse(result["isError"])
        self.assertIn('"id": 1', result["structuredContent"]["json_text"])
        self.assertEqual(result["content"][0]["type"], "text")

    def test_infer_and_validate_tools(self):
        rows = [{"id": "1", "name": "Ada"}, {"id": "x", "name": "Lin"}]
        schema = call_tool("infer_schema", {"rows": rows})["structuredContent"]["schema"]
        self.assertEqual(schema["id"], "str")  # mixed int-like and text
        checked = call_tool("validate_rows", {"rows": rows, "schema": {"id": "int", "name": "str"}})
        self.assertFalse(checked["structuredContent"]["valid"])
        self.assertEqual(checked["structuredContent"]["errors"][0]["row"], 2)

    def test_run_pipeline_tool(self):
        rows = [
            {"id": "1", "note": ""},
            {"id": "1", "note": ""},
            {"id": "2", "note": "hi"},
        ]
        result = call_tool("run_pipeline", {
            "rows": rows,
            "steps": [
                {"op": "dedup", "keys": ["id"]},
                {"op": "fill_nulls", "fill_value": "n/a"},
                {"op": "coerce_types"},
            ],
        })
        self.assertFalse(result["isError"])
        self.assertEqual(result["structuredContent"]["rows"],
                         [{"id": 1, "note": "n/a"}, {"id": 2, "note": "hi"}])
        self.assertEqual(result["structuredContent"]["report"]["status"], "ok")

    def test_unknown_tool_raises(self):
        with self.assertRaises(ToolError):
            call_tool("nope", {})

    def test_missing_required_argument_raises(self):
        with self.assertRaises(ToolError):
            call_tool("csv_to_json", {})

    def test_wrong_argument_type_raises(self):
        with self.assertRaises(ToolError):
            call_tool("csv_to_json", {"csv_text": 42})

    def test_unknown_argument_raises(self):
        with self.assertRaises(ToolError):
            call_tool("json_to_csv", {"json_text": "[]", "extra": 1})

    def test_bad_enum_raises(self):
        with self.assertRaises(ToolError):
            call_tool("handle_nulls", {"rows": [], "strategy": "ignore"})

    def test_rows_items_must_be_objects(self):
        with self.assertRaises(ToolError):
            call_tool("infer_schema", {"rows": [1, 2]})

    def test_execution_error_returns_is_error(self):
        result = call_tool("json_to_csv", {"json_text": "not json"})
        self.assertTrue(result["isError"])
        self.assertIn("ConversionError", result["content"][0]["text"])

    def test_unknown_pipeline_op_raises(self):
        with self.assertRaises(ToolError):
            call_tool("run_pipeline", {"rows": [], "steps": [{"op": "explode"}]})


if __name__ == "__main__":
    unittest.main()
