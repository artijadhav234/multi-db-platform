"""Run with:  python -m unittest discover -s tests -v   (from the project root)"""
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import logic  # noqa: E402

PRODUCTS = {
    "A": {"sku": "A", "price": 100, "stock": 5, "category": "Books"},
    "B": {"sku": "B", "price": 49.5, "stock": 1, "category": "Home"},
}


class OrderLineTests(unittest.TestCase):
    def test_merges_duplicate_skus(self):
        lines = logic.build_order_lines([{"sku": "A", "quantity": 1}, {"sku": "A", "quantity": 2}], PRODUCTS)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["quantity"], 3)

    def test_price_comes_from_catalog(self):
        lines = logic.build_order_lines([{"sku": "B", "quantity": 1}], PRODUCTS)
        self.assertEqual(lines[0]["unit_price"], Decimal("49.50"))

    def test_unknown_product(self):
        with self.assertRaises(logic.UnknownProduct):
            logic.build_order_lines([{"sku": "Z", "quantity": 1}], PRODUCTS)

    def test_out_of_stock(self):
        with self.assertRaises(logic.OutOfStock):
            logic.build_order_lines([{"sku": "B", "quantity": 2}], PRODUCTS)

    def test_out_of_stock_after_merging(self):
        with self.assertRaises(logic.OutOfStock):
            logic.build_order_lines([{"sku": "B", "quantity": 1}, {"sku": "B", "quantity": 1}], PRODUCTS)


class TransformTests(unittest.TestCase):
    ROWS = [
        {"order_id": 1, "user_id": 1, "order_date": date(2026, 1, 5), "sku": "A", "quantity": 2, "unit_price": Decimal("100.00")},
        {"order_id": 1, "user_id": 1, "order_date": date(2026, 1, 5), "sku": "B", "quantity": 1, "unit_price": Decimal("49.50")},
        {"order_id": 2, "user_id": 1, "order_date": date(2026, 2, 1), "sku": "A", "quantity": 1, "unit_price": Decimal("100.00")},
        {"order_id": 3, "user_id": 2, "order_date": date(2026, 1, 5), "sku": "A", "quantity": 1, "unit_price": Decimal("100.00")},
        {"order_id": 4, "user_id": 2, "order_date": date(2026, 1, 6), "sku": "X", "quantity": 1, "unit_price": Decimal("10.00")},
    ]
    USERS = [{"id": 1, "name": "Asha", "country": "India"}, {"id": 2, "name": "Ben", "country": "UK"}]
    CATS = {"A": "Books", "B": "Home"}

    def setUp(self):
        self.daily, self.customers = logic.transform_sales(self.ROWS, self.USERS, self.CATS)

    def test_daily_grouping_and_totals(self):
        books_jan5 = next(d for d in self.daily if d["sale_date"] == date(2026, 1, 5) and d["category"] == "Books")
        self.assertEqual(books_jan5["revenue"], Decimal("300.00"))   # 2x100 (order 1) + 1x100 (order 3)
        self.assertEqual(books_jan5["units"], 3)
        self.assertEqual(books_jan5["orders_count"], 2)

    def test_unknown_category_is_kept(self):
        self.assertTrue(any(d["category"] == "Unknown" for d in self.daily))

    def test_total_revenue_is_preserved(self):
        self.assertEqual(sum(d["revenue"] for d in self.daily), Decimal("459.50"))
        self.assertEqual(sum(c["total_spent"] for c in self.customers), Decimal("459.50"))

    def test_customer_summary(self):
        asha = next(c for c in self.customers if c["user_id"] == 1)
        self.assertEqual(asha["orders_count"], 2)
        self.assertEqual(asha["total_spent"], Decimal("349.50"))
        self.assertEqual(asha["last_order_date"], date(2026, 2, 1))
        self.assertEqual(asha["name"], "Asha")

    def test_rounding(self):
        self.assertEqual(logic.money("10.005"), Decimal("10.01"))


if __name__ == "__main__":
    unittest.main()
