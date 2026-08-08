"""
report_cli.py
-------------
Command-line reporting tool for the E-Commerce Order Analytics System.

Usage examples
--------------
    python scripts/report_cli.py --report summary --type monthly --start 2024-01-01 --end 2024-01-31
    python scripts/report_cli.py --report summary --type weekly  --start 2024-03-01 --end 2024-03-07
    python scripts/report_cli.py --report top_customers
    python scripts/report_cli.py --report retention

Report types:
    summary        - total orders, revenue, unique customers, top 3 products,
                      and % change vs the immediately preceding period of the
                      same length
    top_customers  - top 10 customers by lifetime order value
    retention      - cohort retention rates (month 0-3) using sql/cohort_analysis.sql

Notes:
    * No external libraries beyond the standard library's `sqlite3` and
      `argparse` are required for the core reporting logic (per spec).
      `tabulate` is used only for prettier console output when available,
      and the tool degrades gracefully to plain text if it's missing.
"""

import argparse
import sqlite3
import sys
from datetime import datetime, timedelta

DB_PATH = "data/ecommerce.db"

try:
    from tabulate import tabulate
    HAS_TABULATE = True
except ImportError:
    HAS_TABULATE = False


def print_table(rows, headers):
    if not rows:
        print("  (no data for this period)")
        return
    if HAS_TABULATE:
        print(tabulate(rows, headers=headers, tablefmt="github"))
    else:
        print(" | ".join(headers))
        print("-" * 60)
        for r in rows:
            print(" | ".join(str(x) for x in r))


def get_connection():
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("SELECT 1 FROM orders LIMIT 1")
        return conn
    except sqlite3.OperationalError as e:
        print(f"ERROR: could not connect to database at '{DB_PATH}'.")
        print(f"       Run scripts/load_db.py first. Details: {e}")
        sys.exit(1)


def validate_dates(start_str, end_str):
    try:
        start = datetime.strptime(start_str, "%Y-%m-%d")
        end = datetime.strptime(end_str, "%Y-%m-%d")
    except ValueError:
        print("ERROR: --start and --end must be in YYYY-MM-DD format.")
        sys.exit(1)
    if end < start:
        print("ERROR: --end date must not be before --start date.")
        sys.exit(1)
    if start > datetime.now():
        print("WARNING: --start date is in the future; results will likely be empty.")
    return start, end


def period_metrics(conn, start, end):
    """Return (total_orders, total_revenue, unique_customers, top3_products)
    for the given [start, end] date range (inclusive)."""
    start_s = start.strftime("%Y-%m-%d 00:00:00")
    end_s = end.strftime("%Y-%m-%d 23:59:59")

    cur = conn.cursor()

    cur.execute("""
        SELECT COUNT(DISTINCT o.order_id), COUNT(DISTINCT o.customer_id)
        FROM orders o
        WHERE o.order_date BETWEEN ? AND ?
    """, (start_s, end_s))
    total_orders, unique_customers = cur.fetchone()
    total_orders = total_orders or 0
    unique_customers = unique_customers or 0

    cur.execute("""
        SELECT ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)), 2)
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.order_id
        WHERE o.order_date BETWEEN ? AND ?
    """, (start_s, end_s))
    total_revenue = cur.fetchone()[0] or 0.0

    cur.execute("""
        SELECT p.product_name,
               SUM(oi.quantity) AS units_sold,
               ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)), 2) AS revenue
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.order_id
        JOIN products p ON p.product_id = oi.product_id
        WHERE o.order_date BETWEEN ? AND ?
        GROUP BY p.product_id, p.product_name
        ORDER BY revenue DESC
        LIMIT 3
    """, (start_s, end_s))
    top3 = cur.fetchall()

    return total_orders, total_revenue, unique_customers, top3


def pct_change(current, previous):
    if previous in (None, 0):
        return None
    return round(100.0 * (current - previous) / previous, 2)


def report_summary(conn, report_type, start, end):
    print(f"\n=== {report_type.upper()} SUMMARY REPORT: {start.date()} to {end.date()} ===\n")

    orders, revenue, customers, top3 = period_metrics(conn, start, end)

    # previous period of the same length, immediately before `start`
    period_len = (end - start) + timedelta(days=1)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - period_len + timedelta(days=1)
    p_orders, p_revenue, p_customers, _ = period_metrics(conn, prev_start, prev_end)

    print(f"Total Orders:      {orders}   ({fmt_change(pct_change(orders, p_orders))})")
    print(f"Total Revenue:     ${revenue:,.2f}   ({fmt_change(pct_change(revenue, p_revenue))})")
    print(f"Unique Customers:  {customers}   ({fmt_change(pct_change(customers, p_customers))})")

    print(f"\nTop 3 Products ({start.date()} to {end.date()}):")
    print_table(top3, headers=["Product", "Units Sold", "Revenue"])

    print(f"\n(Compared with previous period: {prev_start.date()} to {prev_end.date()})")


def fmt_change(pct):
    if pct is None:
        return "n/a (no data in previous period)"
    sign = "+" if pct >= 0 else ""
    return f"{sign}{pct}% vs previous period"


def report_top_customers(conn):
    print("\n=== TOP 10 CUSTOMERS BY LIFETIME ORDER VALUE ===\n")
    cur = conn.cursor()
    cur.execute("""
        SELECT c.customer_id, c.customer_name,
               ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)), 2) AS lifetime_value
        FROM customers c
        JOIN orders o ON o.customer_id = c.customer_id
        JOIN order_items oi ON oi.order_id = o.order_id
        GROUP BY c.customer_id, c.customer_name
        ORDER BY lifetime_value DESC
        LIMIT 10
    """)
    rows = cur.fetchall()
    print_table(rows, headers=["Customer ID", "Name", "Lifetime Value"])


def report_retention(conn):
    print("\n=== COHORT RETENTION (Month 0-3) ===\n")
    with open("sql/cohort_analysis.sql") as f:
        content = f.read()
    # extract the Q15 cohort query (last query block in the file)
    lines = [l for l in content.split("\n") if not l.strip().startswith("--")]
    cleaned = "\n".join(lines)
    statements = [s.strip() for s in cleaned.split(";") if s.strip()]
    cohort_query = statements[-1]  # Q15 is the last statement in the file

    cur = conn.cursor()
    cur.execute(cohort_query)
    rows = cur.fetchall()
    headers = ["Cohort Month", "Cohort Size", "Month 0", "Month 1", "Month 2",
               "Month 3", "Ret M1 %", "Ret M2 %", "Ret M3 %"]
    print_table(rows, headers=headers)


def main():
    parser = argparse.ArgumentParser(description="E-Commerce Order Analytics CLI Reporting Tool")
    parser.add_argument("--report", required=True,
                         choices=["summary", "top_customers", "retention"],
                         help="Which report to generate")
    parser.add_argument("--type", choices=["daily", "weekly", "monthly"],
                         default="monthly", help="Report period type (used for labeling, 'summary' report)")
    parser.add_argument("--start", help="Start date YYYY-MM-DD (required for 'summary')")
    parser.add_argument("--end", help="End date YYYY-MM-DD (required for 'summary')")

    args = parser.parse_args()
    conn = get_connection()

    if args.report == "summary":
        if not args.start or not args.end:
            print("ERROR: --start and --end are required for the 'summary' report.")
            sys.exit(1)
        start, end = validate_dates(args.start, args.end)
        report_summary(conn, args.type, start, end)

    elif args.report == "top_customers":
        report_top_customers(conn)

    elif args.report == "retention":
        report_retention(conn)

    conn.close()


if __name__ == "__main__":
    main()
