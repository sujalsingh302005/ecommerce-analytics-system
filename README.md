# E-Commerce Order Analytics System

**Week 8 Intern Mini Project** | Duration: 3-4 weeks | Skills: Python, SQL, Problem Solving

An end-to-end pipeline that generates messy e-commerce order data, cleans and
validates it with pandas, loads it into SQLite, and answers business
questions with SQL (joins, aggregations, window functions, CTEs, cohort
analysis) — plus a command-line reporting tool.

## Architecture

```
generate_data.py  -->  data/raw/*.csv
        |
        v
clean_data.py     -->  data/cleaned/*.csv  +  output/data_quality_report.txt
        |
        v
load_db.py        -->  data/ecommerce.db  (schema.sql)
        |
        v
sql/*.sql queries  <-->  report_cli.py  -->  output/sample_reports/*.txt
```

## Folder structure

```
ecommerce-analytics-system/
│── data/
│   ├── raw/                  # generated, messy source CSVs
│   │   ├── customers.csv
│   │   ├── products.csv
│   │   ├── orders.csv
│   │   └── order_items.csv
│   ├── cleaned/               # cleaned/validated CSVs
│   │   ├── customers_clean.csv
│   │   ├── products_clean.csv
│   │   ├── orders_clean.csv
│   │   └── order_items_clean.csv
│   └── ecommerce.db           # SQLite database (created by load_db.py)
│── scripts/
│   ├── generate_data.py       # Part 1: data generation
│   ├── clean_data.py          # Part 2: cleaning & validation functions
│   ├── load_db.py             # loads cleaned CSVs into SQLite via schema.sql
│   ├── report_cli.py          # Part 4: CLI reporting tool
│   └── test_edge_cases.py     # Part 5: edge case tests
│── sql/
│   ├── schema.sql              # tables, constraints, indexes
│   ├── aggregations.sql        # Queries 1-6 (basic + intermediate)
│   ├── window_functions.sql    # Queries 7-9, 16 (RANK, LAG, self-join)
│   └── cohort_analysis.sql     # Queries 10-15 (CTEs, NTILE, YoY, cohorts)
│── output/
│   ├── data_quality_report.txt
│   └── sample_reports/
│       ├── summary_2024_06.txt
│       ├── top_customers.txt
│       └── retention.txt
│── README.md
```

## How to run

```bash
cd ecommerce-analytics-system

# 1. Generate raw (intentionally messy) data -> data/raw/*.csv
python scripts/generate_data.py

# 2. Clean & validate with pandas -> data/cleaned/*.csv + quality report
python scripts/clean_data.py

# 3. Load cleaned data into SQLite -> data/ecommerce.db
python scripts/load_db.py

# 4. Run the SQL analysis queries directly, e.g.:
sqlite3 data/ecommerce.db < sql/aggregations.sql
sqlite3 data/ecommerce.db < sql/window_functions.sql
sqlite3 data/ecommerce.db < sql/cohort_analysis.sql

# 5. Generate reports with the CLI tool
python scripts/report_cli.py --report summary --type monthly --start 2024-06-01 --end 2024-06-30
python scripts/report_cli.py --report top_customers
python scripts/report_cli.py --report retention

# 6. Run edge case tests
python scripts/test_edge_cases.py
```

## Data (raw)

| File | Columns |
|---|---|
| `orders.csv` | order_id, customer_id, order_date, status, region_code |
| `order_items.csv` | item_id, order_id, product_id, quantity, unit_price, discount_percent |
| `products.csv` | product_id, product_name, category, subcategory, cost_price |
| `customers.csv` | customer_id, customer_name, email, registration_date, customer_type |

**Intentional data-quality issues injected** (so the cleaning step has real
work to do):
- 5% of orders have a NULL/empty `customer_id`
- 3% of `order_items` rows have negative `quantity` (returns)
- ~8% of orders have `order_date` in the wrong format (`DD-MM-YYYY` instead of `YYYY-MM-DD HH:MM:SS`)
- Some product names have extra whitespace / inconsistent casing
- 2% of customer emails are invalid (missing `@` or missing a domain)
- 25 `order_items` rows reference an `order_id` that does not exist in `orders.csv` (orphan rows, for referential-integrity testing)

## Data cleaning (`scripts/clean_data.py`)

| Function | What it does |
|---|---|
| `clean_orders(df)` | Parses both valid and malformed date formats into real datetimes; flags rows with missing `customer_id` |
| `clean_products(df)` | Trims whitespace and title-cases `product_name` |
| `validate_emails(df)` | Returns the list of `customer_id`s with an invalid email |
| `check_referential_integrity(order_items, orders)` | Returns `order_items` rows whose `order_id` doesn't exist in `orders` |
| `clean_order_items(df, valid_order_ids)` | Flags negative-quantity returns, clamps out-of-range discounts to 0-100, and removes orphan rows |
| `clean_customers(df)` | Drops exact duplicate rows, normalizes `customer_type` |

Running `python scripts/clean_data.py` prints (and saves to
`output/data_quality_report.txt`) a full summary of every issue found and
fixed.

## SQL analysis

- **`sql/aggregations.sql`** — total revenue per category, top 10 customers,
  month-wise order counts, customers never delivered to, products with more
  returns than purchases, return rate per category.
- **`sql/window_functions.sql`** — running revenue totals per region,
  `DENSE_RANK()` of products within category, `LAG()`-based days-between-orders
  with an "At Risk" flag (avg gap > 30 days), and a self-join "frequently
  bought together" query.
- **`sql/cohort_analysis.sql`** — multi-level CTE revenue categorization,
  `NTILE(4)` customer quartiles (Platinum/Gold/Silver/Bronze), year-over-year
  revenue comparison, first-vs-last purchased category shift, cumulative
  revenue distribution, and full registration-month cohort retention
  (month 0-3).

## CLI reporting tool (`scripts/report_cli.py`)

Built with only the standard library (`argparse`, `sqlite3`); `tabulate` is
used for prettier output when available but is not required.

```bash
python scripts/report_cli.py --report summary --type monthly --start 2024-01-01 --end 2024-01-31
python scripts/report_cli.py --report top_customers
python scripts/report_cli.py --report retention
```

The `summary` report shows total orders, revenue, and unique customers for
the given date range, the top 3 products by revenue, and a % change vs. the
immediately preceding period of the same length. Sample output is saved in
`output/sample_reports/`.

## Edge case handling (`scripts/test_edge_cases.py`)

| Edge case | Behaviour verified |
|---|---|
| `order_items.order_id` not in `orders` | Detected by `check_referential_integrity()`; removed by `clean_order_items()` |
| `discount_percent > 100` | Flagged in the stats report; clamped to 100 so revenue math never goes negative |
| `quantity == 0` | Contributes $0 revenue; not counted as a return |
| `order_date` in the future | Still parses correctly (not dropped); left for the reporting layer to warn on |

Run with:

```bash
python scripts/test_edge_cases.py
```

All 4 tests pass.

## Requirements

- Python 3.10+
- `pandas` (cleaning)
- `sqlite3` (standard library — database)
- `tabulate` (optional, for prettier CLI tables)
