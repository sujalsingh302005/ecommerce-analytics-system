-- ============================================================
-- cohort_analysis.sql
-- Multi-level CTEs, NTILE segmentation, YoY comparison,
-- first/last value analysis, cumulative distribution, cohorts
-- ============================================================

-- ------------------------------------------------------------
-- Q10. CTE with Multiple Levels
-- 1) monthly revenue per customer
-- 2) categorize: 'High' (>10000), 'Medium' (5000-10000), 'Low' (<5000)
-- 3) count of customers in each category per month
-- ------------------------------------------------------------
WITH monthly_customer_revenue AS (
    SELECT
        o.customer_id,
        strftime('%Y-%m', o.order_date) AS order_month,
        SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)) AS revenue
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    WHERE o.customer_id IS NOT NULL
    GROUP BY o.customer_id, order_month
),
categorized AS (
    SELECT
        customer_id,
        order_month,
        revenue,
        CASE
            WHEN revenue > 10000 THEN 'High'
            WHEN revenue >= 5000 THEN 'Medium'
            ELSE 'Low'
        END AS revenue_category
    FROM monthly_customer_revenue
)
SELECT
    order_month,
    revenue_category,
    COUNT(DISTINCT customer_id) AS customer_count
FROM categorized
GROUP BY order_month, revenue_category
ORDER BY order_month, revenue_category;


-- ------------------------------------------------------------
-- Q11. NTILE for Segmentation
-- Divide customers into 4 quartiles based on total lifetime value
-- Show: customer_id, total_value, quartile, quartile_label
-- ------------------------------------------------------------
WITH customer_ltv AS (
    SELECT
        o.customer_id,
        ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)), 2) AS total_value
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    WHERE o.customer_id IS NOT NULL
    GROUP BY o.customer_id
),
ranked AS (
    SELECT
        customer_id,
        total_value,
        NTILE(4) OVER (ORDER BY total_value DESC) AS quartile
    FROM customer_ltv
)
SELECT
    customer_id,
    total_value,
    quartile,
    CASE quartile
        WHEN 1 THEN 'Platinum'
        WHEN 2 THEN 'Gold'
        WHEN 3 THEN 'Silver'
        WHEN 4 THEN 'Bronze'
    END AS quartile_label
FROM ranked
ORDER BY quartile, total_value DESC;


-- ------------------------------------------------------------
-- Q12. Year-over-Year Comparison
-- Compare each month's revenue with the same month in the previous year
-- Show: year, month, revenue, prev_year_revenue, yoy_growth_percent
-- ------------------------------------------------------------
WITH monthly_revenue AS (
    SELECT
        CAST(strftime('%Y', o.order_date) AS INTEGER) AS year,
        CAST(strftime('%m', o.order_date) AS INTEGER) AS month,
        SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)) AS revenue
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    GROUP BY year, month
)
SELECT
    curr.year,
    curr.month,
    ROUND(curr.revenue, 2)      AS revenue,
    ROUND(prev.revenue, 2)      AS prev_year_revenue,
    CASE
        WHEN prev.revenue IS NULL OR prev.revenue = 0 THEN NULL
        ELSE ROUND(100.0 * (curr.revenue - prev.revenue) / prev.revenue, 2)
    END AS yoy_growth_percent
FROM monthly_revenue curr
LEFT JOIN monthly_revenue prev
    ON prev.year = curr.year - 1 AND prev.month = curr.month
ORDER BY curr.year, curr.month;


-- ------------------------------------------------------------
-- Q13. First/Last Value Analysis
-- For each customer: first purchased category vs most recent purchased category
-- Flag if different (category_shift = 'Yes'/'No')
-- ------------------------------------------------------------
WITH customer_purchases AS (
    SELECT
        o.customer_id,
        o.order_date,
        p.category,
        ROW_NUMBER() OVER (PARTITION BY o.customer_id ORDER BY o.order_date ASC)  AS rn_first,
        ROW_NUMBER() OVER (PARTITION BY o.customer_id ORDER BY o.order_date DESC) AS rn_last
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    JOIN products p     ON p.product_id = oi.product_id
    WHERE o.customer_id IS NOT NULL
),
first_cat AS (
    SELECT customer_id, category AS first_category FROM customer_purchases WHERE rn_first = 1
),
last_cat AS (
    SELECT customer_id, category AS last_category FROM customer_purchases WHERE rn_last = 1
)
SELECT
    f.customer_id,
    f.first_category,
    l.last_category,
    CASE WHEN f.first_category != l.last_category THEN 'Yes' ELSE 'No' END AS category_shift
FROM first_cat f
JOIN last_cat l ON l.customer_id = f.customer_id
ORDER BY f.customer_id;


-- ------------------------------------------------------------
-- Q14. Cumulative Distribution
-- % of total revenue coming from top N% of customers
-- Show: customer_id, revenue, cumulative_revenue, cumulative_percent
-- ------------------------------------------------------------
WITH customer_revenue AS (
    SELECT
        o.customer_id,
        SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)) AS revenue
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    WHERE o.customer_id IS NOT NULL
    GROUP BY o.customer_id
),
totals AS (
    SELECT SUM(revenue) AS grand_total FROM customer_revenue
)
SELECT
    cr.customer_id,
    ROUND(cr.revenue, 2) AS revenue,
    ROUND(SUM(cr.revenue) OVER (ORDER BY cr.revenue DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2) AS cumulative_revenue,
    ROUND(100.0 * SUM(cr.revenue) OVER (ORDER BY cr.revenue DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) / t.grand_total, 2) AS cumulative_percent
FROM customer_revenue cr, totals t
ORDER BY cr.revenue DESC;


-- ------------------------------------------------------------
-- Q15. Complex CTE: Cohort Analysis
-- Group customers by registration month (cohort). For each cohort:
--   - how many ordered in month 0 (registration month)
--   - how many ordered in month 1, 2, 3
--   - retention rate for each month
-- ------------------------------------------------------------
WITH cohorts AS (
    SELECT
        customer_id,
        strftime('%Y-%m', registration_date) AS cohort_month
    FROM customers
),
customer_order_months AS (
    SELECT DISTINCT
        o.customer_id,
        strftime('%Y-%m', o.order_date) AS order_month
    FROM orders o
    WHERE o.customer_id IS NOT NULL
),
cohort_activity AS (
    SELECT
        c.customer_id,
        c.cohort_month,
        CAST(
            (strftime('%Y', com.order_month || '-01') - strftime('%Y', c.cohort_month || '-01')) * 12
            + (strftime('%m', com.order_month || '-01') - strftime('%m', c.cohort_month || '-01'))
        AS INTEGER) AS month_offset
    FROM cohorts c
    JOIN customer_order_months com ON com.customer_id = c.customer_id
    WHERE month_offset BETWEEN 0 AND 3
),
cohort_size AS (
    SELECT cohort_month, COUNT(DISTINCT customer_id) AS cohort_customers
    FROM cohorts
    GROUP BY cohort_month
)
SELECT
    ca.cohort_month,
    cs.cohort_customers,
    COUNT(DISTINCT CASE WHEN ca.month_offset = 0 THEN ca.customer_id END) AS month_0_orders,
    COUNT(DISTINCT CASE WHEN ca.month_offset = 1 THEN ca.customer_id END) AS month_1_orders,
    COUNT(DISTINCT CASE WHEN ca.month_offset = 2 THEN ca.customer_id END) AS month_2_orders,
    COUNT(DISTINCT CASE WHEN ca.month_offset = 3 THEN ca.customer_id END) AS month_3_orders,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN ca.month_offset = 1 THEN ca.customer_id END) / cs.cohort_customers, 2) AS retention_month_1_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN ca.month_offset = 2 THEN ca.customer_id END) / cs.cohort_customers, 2) AS retention_month_2_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN ca.month_offset = 3 THEN ca.customer_id END) / cs.cohort_customers, 2) AS retention_month_3_pct
FROM cohort_activity ca
JOIN cohort_size cs ON cs.cohort_month = ca.cohort_month
GROUP BY ca.cohort_month, cs.cohort_customers
ORDER BY ca.cohort_month;
