import unittest

from mcp_data_pipeline import NullValueError, dedup, find_nulls, handle_nulls

ROWS = [
    {"id": 1, "name": "Ada", "note": ""},
    {"id": 2, "name": "Grace", "note": "hi"},
    {"id": 1, "name": "Ada", "note": ""},
    {"id": 2, "name": "Grace Hopper", "note": None},
]


class DedupTests(unittest.TestCase):
    def test_dedup_full_row(self):
        out = dedup(ROWS)
        self.assertEqual(len(out), 3)
        self.assertEqual(out[0]["name"], "Ada")

    def test_dedup_by_keys_keep_first(self):
        out = dedup(ROWS, keys=["id"])
        self.assertEqual([(r["id"], r["name"]) for r in out], [(1, "Ada"), (2, "Grace")])

    def test_dedup_by_keys_keep_last(self):
        out = dedup(ROWS, keys=["id"], keep="last")
        self.assertEqual([(r["id"], r["name"]) for r in out], [(1, "Ada"), (2, "Grace Hopper")])

    def test_dedup_no_duplicates_unchanged(self):
        rows = [{"a": 1}, {"a": 2}]
        self.assertEqual(dedup(rows), rows)

    def test_dedup_bad_keep(self):
        with self.assertRaises(ValueError):
            dedup(ROWS, keep="middle")


class NullTests(unittest.TestCase):
    def test_find_nulls_locates_cells(self):
        self.assertEqual(
            find_nulls(ROWS),
            [{"row": 1, "column": "note"}, {"row": 3, "column": "note"}, {"row": 4, "column": "note"}],
        )

    def test_fill_strategy(self):
        out = handle_nulls(ROWS, "fill", fill_value="n/a")
        self.assertEqual([r["note"] for r in out], ["n/a", "hi", "n/a", "n/a"])
        self.assertEqual(ROWS[0]["note"], "")  # input untouched

    def test_fill_by_column_overrides(self):
        out = handle_nulls(ROWS, "fill", fill_value="?", fill_by_column={"note": "none"})
        self.assertEqual(out[0]["note"], "none")

    def test_drop_strategy(self):
        out = handle_nulls(ROWS, "drop")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["name"], "Grace")

    def test_drop_scoped_to_columns(self):
        out = handle_nulls(ROWS, "drop", columns=["name"])
        self.assertEqual(len(out), 4)

    def test_error_strategy(self):
        with self.assertRaises(NullValueError) as ctx:
            handle_nulls(ROWS, "error")
        self.assertEqual(ctx.exception.locations[0], {"row": 1, "column": "note"})

    def test_error_strategy_passes_when_clean(self):
        rows = [{"a": 1}]
        self.assertEqual(handle_nulls(rows, "error"), rows)

    def test_bad_strategy(self):
        with self.assertRaises(ValueError):
            handle_nulls(ROWS, "ignore")


if __name__ == "__main__":
    unittest.main()
