"""
test_edge_cases.py
-------------------
Test cases (plain Python functions, run with `python scripts/test_edge_cases.py`)
that verify how the pipeline behaves for the edge cases called out in the
assignment (Part 5):

    1. order_items has an order_id not in orders
    2. discount_percent > 100
    3. quantity is 0
    4. order_date is in the future

Each test is self-contained: it builds a tiny in-memory pandas DataFrame
representing the edge case, runs it through the relevant cleaning /
validation function from clean_data.py, and asserts the expected behaviour.
"""

import sys
from datetime import datetime, timedelta

import pandas as pd

sys.path.insert(0, "scripts")
from clean_data import (
    check_referential_integrity,
    clean_order_items,
    clean_orders,
)


def test_order_items_with_nonexistent_order_id():
    """1. What happens when order_items has an order_id not in orders?
    Expectation: the row is detected as an orphan by
    check_referential_integrity() and removed by clean_order_items()."""
    orders = pd.DataFrame({"order_id": [1, 2, 3]})
    order_items = pd.DataFrame({
        "item_id": [1, 2],
        "order_id": [1, 999],       # 999 does not exist in orders
        "product_id": [10, 20],
        "quantity": [2, 1],
        "unit_price": [50.0, 30.0],
        "discount_percent": [10.0, 5.0],
    })

    orphans = check_referential_integrity(order_items, orders)
    assert len(orphans) == 1 and orphans.iloc[0]["order_id"] == 999, \
        "Expected exactly one orphan row referencing order_id=999"

    cleaned, stats = clean_order_items(order_items, set(orders["order_id"]))
    assert stats["orphan_order_items_removed"] == 1
    assert 999 not in cleaned["order_id"].values
    print("PASS: order_items with nonexistent order_id -> flagged & removed")


def test_discount_percent_over_100():
    """2. What happens when discount_percent > 100?
    Expectation: the row is flagged in the stats report and the value is
    clamped to 100 so downstream revenue math never goes negative."""
    orders = pd.DataFrame({"order_id": [1]})
    order_items = pd.DataFrame({
        "item_id": [1],
        "order_id": [1],
        "product_id": [10],
        "quantity": [2],
        "unit_price": [50.0],
        "discount_percent": [150.0],   # invalid: > 100
    })

    cleaned, stats = clean_order_items(order_items, set(orders["order_id"]))
    assert stats["out_of_range_discount_rows"] == 1
    assert cleaned.iloc[0]["discount_percent"] == 100.0, \
        "discount_percent should be clamped to 100"
    print("PASS: discount_percent > 100 -> flagged & clamped to 100")


def test_quantity_is_zero():
    """3. What happens when quantity is 0?
    Expectation: it's neither a purchase nor a return; revenue contribution
    is $0 and it is not flagged as a return by is_return."""
    orders = pd.DataFrame({"order_id": [1]})
    order_items = pd.DataFrame({
        "item_id": [1],
        "order_id": [1],
        "product_id": [10],
        "quantity": [0],
        "unit_price": [50.0],
        "discount_percent": [10.0],
    })

    cleaned, stats = clean_order_items(order_items, set(orders["order_id"]))
    row = cleaned.iloc[0]
    revenue = row["quantity"] * row["unit_price"] * (1 - row["discount_percent"] / 100)
    assert revenue == 0, "Revenue for a 0-quantity row should be exactly 0"
    assert row["is_return"] == False, "quantity=0 should NOT be flagged as a return"
    print("PASS: quantity=0 -> $0 revenue, not treated as a return")


def test_order_date_in_future():
    """4. What happens when order_date is in the future?
    Expectation: clean_orders() still parses the date successfully (it does
    not silently drop or reject future dates) so the row can be reviewed
    downstream; it is the CLI/report layer's job to warn on future ranges."""
    future_date = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    orders = pd.DataFrame({
        "order_id": [1],
        "customer_id": [100],
        "order_date": [future_date],
        "status": ["PLACED"],
        "region_code": ["NORTH"],
    })

    cleaned, stats = clean_orders(orders)
    assert stats["unparseable_dates"] == 0, "Future date should still parse correctly"
    assert cleaned.iloc[0]["order_date"] > pd.Timestamp.now(), \
        "Parsed date should indeed be in the future"
    print("PASS: order_date in the future -> parses correctly, flagged for review by CLI")


def run_all():
    tests = [
        test_order_items_with_nonexistent_order_id,
        test_discount_percent_over_100,
        test_quantity_is_zero,
        test_order_date_in_future,
    ]
    failures = 0
    for t in tests:
        try:
            t()
        except AssertionError as e:
            failures += 1
            print(f"FAIL: {t.__name__} -> {e}")
    print(f"\n{len(tests) - failures}/{len(tests)} edge case tests passed.")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    run_all()
