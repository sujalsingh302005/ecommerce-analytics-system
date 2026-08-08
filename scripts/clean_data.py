"""
clean_data.py
-------------
Loads the raw CSV files from data/raw/, cleans and validates them with
pandas, writes the cleaned CSVs to data/cleaned/, and produces a plain
text data-quality report (output/data_quality_report.txt).

Functions implemented (per assignment spec):
    clean_orders()               - fix date formats, handle NULL customer_ids
    clean_products()             - normalize product names (trim, title case)
    validate_emails()            - return list of customer_ids with invalid emails
    check_referential_integrity()- find order_items referencing non-existent orders
"""

import re
import pandas as pd

RAW_DIR = "data/raw"
CLEAN_DIR = "data/cleaned"

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------------------
def clean_orders(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """
    Fix date formats (accepts 'YYYY-MM-DD HH:MM:SS' or 'DD-MM-YYYY') and
    handle NULL customer_ids (mark as missing, keep row, add flag column).
    Returns (cleaned_df, stats_dict).
    """
    df = df.copy()
    stats = {}

    # --- normalize order_date -------------------------------------------------
    def parse_date(value):
        if pd.isna(value) or str(value).strip() == "":
            return pd.NaT
        value = str(value).strip()
        # Try the correct format first
        for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y"):
            try:
                return pd.to_datetime(value, format=fmt)
            except ValueError:
                continue
        # Fall back to pandas' flexible parser
        return pd.to_datetime(value, errors="coerce")

    original_dates = df["order_date"]
    df["order_date"] = original_dates.apply(parse_date)
    stats["unparseable_dates"] = int(df["order_date"].isna().sum())
    stats["wrong_format_dates_fixed"] = int(
        original_dates.apply(
            lambda v: bool(re.match(r"^\d{2}-\d{2}-\d{4}$", str(v).strip()))
        ).sum()
    )

    # --- handle NULL / missing customer_id -------------------------------------
    df["customer_id"] = df["customer_id"].replace("", pd.NA)
    stats["missing_customer_id"] = int(df["customer_id"].isna().sum())
    df["has_missing_customer"] = df["customer_id"].isna()
    # keep customer_id as nullable integer where possible
    df["customer_id"] = pd.array(df["customer_id"], dtype="Int64")

    # --- basic status validation -------------------------------------------------
    valid_statuses = {"PLACED", "SHIPPED", "DELIVERED", "CANCELLED", "RETURNED"}
    invalid_status_mask = ~df["status"].isin(valid_statuses)
    stats["invalid_status_rows"] = int(invalid_status_mask.sum())

    return df, stats


# ---------------------------------------------------------------------------
def clean_products(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Normalize product names: trim whitespace + title case. Also strips
    category/subcategory whitespace."""
    df = df.copy()
    stats = {}

    before = df["product_name"].copy()
    df["product_name"] = df["product_name"].astype(str).str.strip().str.title()
    stats["product_names_normalized"] = int((before != df["product_name"]).sum())

    df["category"] = df["category"].astype(str).str.strip()
    df["subcategory"] = df["subcategory"].astype(str).str.strip()

    # cost_price sanity check
    negative_cost_mask = df["cost_price"] < 0
    stats["negative_cost_price_rows"] = int(negative_cost_mask.sum())

    return df, stats


# ---------------------------------------------------------------------------
def validate_emails(df: pd.DataFrame) -> list:
    """Return a list of customer_ids whose email is invalid
    (missing '@' or missing a proper domain)."""
    invalid_ids = []
    for _, row in df.iterrows():
        email = str(row["email"]) if not pd.isna(row["email"]) else ""
        if not EMAIL_REGEX.match(email):
            invalid_ids.append(row["customer_id"])
    return invalid_ids


# ---------------------------------------------------------------------------
def check_referential_integrity(order_items_df: pd.DataFrame,
                                 orders_df: pd.DataFrame) -> pd.DataFrame:
    """Return the subset of order_items rows whose order_id does NOT exist
    in the orders table (orphan rows)."""
    valid_order_ids = set(orders_df["order_id"])
    orphan_mask = ~order_items_df["order_id"].isin(valid_order_ids)
    return order_items_df[orphan_mask]


# ---------------------------------------------------------------------------
def clean_customers(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Trim whitespace on customer_name, drop exact duplicate rows,
    normalize customer_type casing."""
    df = df.copy()
    stats = {}

    before_rows = len(df)
    df = df.drop_duplicates()
    stats["duplicate_rows_removed"] = before_rows - len(df)

    df["customer_name"] = df["customer_name"].astype(str).str.strip()
    df["customer_type"] = df["customer_type"].astype(str).str.strip().str.upper()

    return df, stats


# ---------------------------------------------------------------------------
def clean_order_items(df: pd.DataFrame, valid_order_ids: set) -> tuple[pd.DataFrame, dict]:
    """Flag negative quantities (returns) and clamp/report out-of-range
    discount_percent values. Drops rows that are orphaned (order_id not
    found in orders) into a separate report, but keeps everything else."""
    df = df.copy()
    stats = {}

    stats["negative_quantity_rows"] = int((df["quantity"] < 0).sum())
    df["is_return"] = df["quantity"] < 0

    out_of_range_mask = (df["discount_percent"] < 0) | (df["discount_percent"] > 100)
    stats["out_of_range_discount_rows"] = int(out_of_range_mask.sum())
    # clip to valid 0-100 range rather than dropping
    df["discount_percent"] = df["discount_percent"].clip(lower=0, upper=100)

    orphan_mask = ~df["order_id"].isin(valid_order_ids)
    stats["orphan_order_items_removed"] = int(orphan_mask.sum())
    df_clean = df[~orphan_mask].copy()

    return df_clean, stats


# ---------------------------------------------------------------------------
def main():
    report_lines = []
    report_lines.append("DATA QUALITY REPORT")
    report_lines.append("=" * 60)

    # Load raw data
    customers_raw = pd.read_csv(f"{RAW_DIR}/customers.csv", dtype=str)
    products_raw = pd.read_csv(f"{RAW_DIR}/products.csv")
    orders_raw = pd.read_csv(f"{RAW_DIR}/orders.csv", dtype=str)
    order_items_raw = pd.read_csv(f"{RAW_DIR}/order_items.csv")

    # --- customers ---------------------------------------------------------
    customers_clean, cust_stats = clean_customers(customers_raw)
    invalid_email_ids = validate_emails(customers_clean)
    report_lines.append("\n[customers.csv]")
    report_lines.append(f"  Total rows loaded:            {len(customers_raw)}")
    report_lines.append(f"  Duplicate rows removed:       {cust_stats['duplicate_rows_removed']}")
    report_lines.append(f"  Invalid emails found:         {len(invalid_email_ids)}")
    report_lines.append(f"  Invalid email customer_ids:   {invalid_email_ids[:15]}"
                         f"{' ...' if len(invalid_email_ids) > 15 else ''}")

    # --- products ------------------------------------------------------------
    products_clean, prod_stats = clean_products(products_raw)
    report_lines.append("\n[products.csv]")
    report_lines.append(f"  Total rows loaded:            {len(products_raw)}")
    report_lines.append(f"  Product names normalized:     {prod_stats['product_names_normalized']}")
    report_lines.append(f"  Negative cost_price rows:     {prod_stats['negative_cost_price_rows']}")

    # --- orders --------------------------------------------------------------
    orders_clean, order_stats = clean_orders(orders_raw)
    report_lines.append("\n[orders.csv]")
    report_lines.append(f"  Total rows loaded:            {len(orders_raw)}")
    report_lines.append(f"  Wrong-format dates fixed:     {order_stats['wrong_format_dates_fixed']}")
    report_lines.append(f"  Unparseable dates (NaT):      {order_stats['unparseable_dates']}")
    report_lines.append(f"  Missing customer_id (NULL):   {order_stats['missing_customer_id']}")
    report_lines.append(f"  Invalid status rows:          {order_stats['invalid_status_rows']}")

    # --- order_items -----------------------------------------------------------
    valid_order_ids = set(orders_clean["order_id"].astype(int))
    orphans = check_referential_integrity(order_items_raw, orders_clean.rename(
        columns={"order_id": "order_id"}).assign(order_id=orders_clean["order_id"].astype(int)))
    order_items_clean, item_stats = clean_order_items(order_items_raw, valid_order_ids)
    report_lines.append("\n[order_items.csv]")
    report_lines.append(f"  Total rows loaded:            {len(order_items_raw)}")
    report_lines.append(f"  Negative quantity (returns):  {item_stats['negative_quantity_rows']}")
    report_lines.append(f"  Out-of-range discount_percent:{item_stats['out_of_range_discount_rows']}")
    report_lines.append(f"  Orphan rows (bad order_id):   {item_stats['orphan_order_items_removed']}")
    report_lines.append(f"  Sample orphan order_ids:      "
                         f"{sorted(orphans['order_id'].unique().tolist())[:10]}")

    # --- write cleaned CSVs -----------------------------------------------------
    customers_clean.to_csv(f"{CLEAN_DIR}/customers_clean.csv", index=False)
    products_clean.to_csv(f"{CLEAN_DIR}/products_clean.csv", index=False)
    orders_clean.to_csv(f"{CLEAN_DIR}/orders_clean.csv", index=False)
    order_items_clean.to_csv(f"{CLEAN_DIR}/order_items_clean.csv", index=False)

    report_lines.append("\n" + "=" * 60)
    report_lines.append("Cleaned files written to data/cleaned/")

    report_text = "\n".join(report_lines)
    print(report_text)

    with open("output/data_quality_report.txt", "w") as f:
        f.write(report_text + "\n")


if __name__ == "__main__":
    main()
