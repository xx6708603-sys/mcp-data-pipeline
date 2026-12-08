import tempfile
import unittest
from pathlib import Path

from mcp_data_pipeline import (
    ConversionError,
    convert_file,
    csv_to_json,
    dump_csv,
    dump_json,
    json_to_csv,
    parse_csv,
    parse_json,
)

CSV_TEXT = "id,name,score,active,joined\n1,Ada,9.5,true,2026-01-15\n2,Grace,8.0,false,2026-02-01\n"


class ConvertTests(unittest.TestCase):
    def test_csv_parse_and_dump_roundtrip(self):
        rows = parse_csv(CSV_TEXT)
        self.assertEqual(rows[0], {"id": "1", "name": "Ada", "score": "9.5", "active": "true", "joined": "2026-01-15"})
        self.assertEqual(dump_csv(rows), CSV_TEXT)

    def test_csv_to_json_coerces_types(self):
        rows = parse_json(csv_to_json(CSV_TEXT))
        self.assertEqual(rows[0]["id"], 1)
        self.assertEqual(rows[0]["score"], 9.5)
        self.assertIs(rows[0]["active"], True)
        self.assertEqual(rows[0]["joined"], "2026-01-15")

    def test_csv_to_json_without_coerce_keeps_strings(self):
        rows = parse_json(csv_to_json(CSV_TEXT, coerce=False))
        self.assertEqual(rows[0]["id"], "1")

    def test_json_csv_json_roundtrip(self):
        original = [{"id": 1, "name": "Ada", "ok": True}, {"id": 2, "name": "Grace", "ok": False}]
        back = parse_json(csv_to_json(json_to_csv(dump_json(original))))
        self.assertEqual(back, original)

    def test_json_single_object(self):
        self.assertEqual(parse_json('{"a": 1}'), [{"a": 1}])

    def test_invalid_json_raises(self):
        with self.assertRaises(ConversionError):
            parse_json("not json")

    def test_json_non_object_items_raise(self):
        with self.assertRaises(ConversionError):
            parse_json("[1, 2]")

    def test_empty_csv(self):
        self.assertEqual(parse_csv(""), [])

    def test_quoted_csv_fields(self):
        rows = parse_csv('name,note\nAda,"hello, world"\n')
        self.assertEqual(rows[0]["note"], "hello, world")
        self.assertEqual(parse_csv(dump_csv(rows)), rows)

    def test_convert_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.csv"
            mid = Path(tmp) / "mid.json"
            out = Path(tmp) / "out.csv"
            src.write_text(CSV_TEXT, encoding="utf-8")
            convert_file(src, mid)
            convert_file(mid, out)
            self.assertEqual(out.read_text(encoding="utf-8"), CSV_TEXT)

    def test_convert_file_bad_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.txt"
            src.write_text("x", encoding="utf-8")
            with self.assertRaises(ConversionError):
                convert_file(src, Path(tmp) / "out.json")


if __name__ == "__main__":
    unittest.main()
