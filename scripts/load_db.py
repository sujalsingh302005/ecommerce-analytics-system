"""
load_db.py
----------
Creates (or recreates) the SQLite database at data/ecommerce.db using
sql/schema.sql, then loads the cleaned CSVs from data/cleaned/ into it.
Run this after clean_data.py and before running any SQL analysis or the
report_cli.py tool.
"""

import sqlite3
import pandas as pd

DB_PATH = "data/ecommerce.db"
SCHEMA_PATH = "sql/schema.sql"


def main():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    with open(SCHEMA_PATH) as f:
        cur.executescript(f.read())
    conn.commit()

    # --- customers -----------------------------------------------------------
    customers = pd.read_csv("data/cleaned/customers_clean.csv")
    customers.to_sql("customers", conn, if_exists="append", index=False)

    # --- products --------------------------------------------------------------
    products = pd.read_csv("data/cleaned/products_clean.csv")
    products.to_sql("products", conn, if_exists="append", index=False)

    # --- orders ------------------------------------------------------------------
    orders = pd.read_csv("data/cleaned/orders_clean.csv")
    # keep only the columns that exist in the schema
    orders_for_db = orders[["order_id", "customer_id", "order_date", "status", "region_code"]]
    orders_for_db.to_sql("orders", conn, if_exists="append", index=False)

    # --- order_items -------------------------------------------------------------
    order_items = pd.read_csv("data/cleaned/order_items_clean.csv")
    items_for_db = order_items[["item_id", "order_id", "product_id",
                                 "quantity", "unit_price", "discount_percent"]]
    items_for_db.to_sql("order_items", conn, if_exists="append", index=False)

    conn.commit()

    # --- validation: row counts --------------------------------------------------
    print("Row counts after load:")
    for table in ["customers", "products", "orders", "order_items"]:
        count = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table:15s}: {count}")

    conn.close()
    print(f"\nDatabase ready at {DB_PATH}")


if __name__ == "__main__":
    main()
