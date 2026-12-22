import unittest

import main
from mistralai import agents

CSV_CONTENT = """city,product,sales,units
Paris,A,10,2
Paris,B,20,1
Lyon,A,5,4
Lyon,B,7,3
Marseille,A,0,1
"""


class ToolsTest(unittest.TestCase):
    def setUp(self) -> None:
        main._DATASETS.clear()
        self.dataset_id = main.load_csv(CSV_CONTENT, name="ventes")["dataset_id"]

    def test_load_csv(self) -> None:
        result = main.load_csv(CSV_CONTENT, name="ventes")
        self.assertEqual(result["rows"], 5)
        self.assertEqual(result["columns"], ["city", "product", "sales", "units"])
        self.assertEqual(result["types"]["sales"], "integer")
        self.assertEqual(result["types"]["city"], "string")

    def test_load_csv_without_header(self) -> None:
        with self.assertRaises(agents.ToolError):
            main.load_csv("")

    def test_describe_columns(self) -> None:
        result = main.describe_columns(self.dataset_id)
        sales = next(column for column in result["columns"] if column["column"] == "sales")
        self.assertEqual(sales["type"], "integer")
        self.assertEqual(sales["non_null"], 5)
        self.assertEqual(sales["min"], 0)
        self.assertEqual(sales["max"], 20)

    def test_describe_columns_unknown_dataset(self) -> None:
        with self.assertRaises(agents.ToolError):
            main.describe_columns("inconnu")

    def test_filter_rows_eq(self) -> None:
        result = main.filter_rows(self.dataset_id, "city", "eq", "Paris")
        self.assertEqual(result["matched"], 2)
        self.assertTrue(all(row["city"] == "Paris" for row in result["rows"]))

    def test_filter_rows_numeric_comparison(self) -> None:
        result = main.filter_rows(self.dataset_id, "sales", "gt", "6")
        self.assertEqual(result["matched"], 3)

    def test_filter_rows_contains(self) -> None:
        result = main.filter_rows(self.dataset_id, "product", "contains", "A")
        self.assertEqual(result["matched"], 3)

    def test_filter_rows_unknown_column(self) -> None:
        with self.assertRaises(agents.ToolError):
            main.filter_rows(self.dataset_id, "unknown", "eq", "x")

    def test_filter_rows_unknown_operator(self) -> None:
        with self.assertRaises(agents.ToolError):
            main.filter_rows(self.dataset_id, "city", "approx", "Paris")

    def test_aggregate_sum_by_group(self) -> None:
        result = main.aggregate_by_group(self.dataset_id, "city", "sum", "sales")
        values = {entry["group"]: entry["value"] for entry in result["aggregates"]}
        self.assertEqual(values, {"Lyon": 12, "Marseille": 0, "Paris": 30})

    def test_aggregate_count_by_group(self) -> None:
        result = main.aggregate_by_group(self.dataset_id, "city", "count")
        values = {entry["group"]: entry["value"] for entry in result["aggregates"]}
        self.assertEqual(values, {"Lyon": 2, "Marseille": 1, "Paris": 2})

    def test_aggregate_avg(self) -> None:
        result = main.aggregate_by_group(self.dataset_id, "product", "avg", "units")
        values = {entry["group"]: entry["value"] for entry in result["aggregates"]}
        self.assertAlmostEqual(values["A"], 7 / 3)
        self.assertAlmostEqual(values["B"], 2)

    def test_aggregate_non_numeric_column(self) -> None:
        with self.assertRaises(agents.ToolError):
            main.aggregate_by_group(self.dataset_id, "city", "sum", "product")

    def test_aggregate_missing_agg_column(self) -> None:
        with self.assertRaises(agents.ToolError):
            main.aggregate_by_group(self.dataset_id, "city", "sum")

    def test_dataset_eviction(self) -> None:
        for _ in range(main._MAX_DATASETS):
            main.load_csv(CSV_CONTENT)
        self.assertEqual(len(main._DATASETS), main._MAX_DATASETS)
        with self.assertRaises(agents.ToolError):
            main.describe_columns(self.dataset_id)


if __name__ == "__main__":
    unittest.main()
