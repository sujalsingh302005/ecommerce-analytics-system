-- ============================================================
-- window_functions.sql
-- Advanced queries using Window Functions
-- ============================================================

-- ------------------------------------------------------------
-- Q7. Running total of revenue per region, ordered by date
-- Show: region_code, order_date, daily_revenue, running_total
-- ------------------------------------------------------------
WITH daily_region_revenue AS (
    SELECT
        o.region_code,
        DATE(o.order_date) AS order_day,
        ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)), 2) AS daily_revenue
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    GROUP BY o.region_code, DATE(o.order_date)
)
SELECT
    region_code,
    order_day AS order_date,
    daily_revenue,
    ROUND(SUM(daily_revenue) OVER (
        PARTITION BY region_code
        ORDER BY order_day
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ), 2) AS running_total
FROM daily_region_revenue
ORDER BY region_code, order_day;


-- ------------------------------------------------------------
-- Q8. For each category, rank products by total revenue (DENSE_RANK)
-- Products with the same revenue get the same rank.
-- Show: category, product_name, total_revenue, rank_in_category
-- ------------------------------------------------------------
WITH product_revenue AS (
    SELECT
        p.category,
        p.product_name,
        ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)), 2) AS total_revenue
    FROM order_items oi
    JOIN products p ON p.product_id = oi.product_id
    GROUP BY p.category, p.product_id, p.product_name
)
SELECT
    category,
    product_name,
    total_revenue,
    DENSE_RANK() OVER (PARTITION BY category ORDER BY total_revenue DESC) AS rank_in_category
FROM product_revenue
ORDER BY category, rank_in_category;


-- ------------------------------------------------------------
-- Q9. For each customer, days between consecutive orders (LAG)
-- Show: customer_id, order_date, previous_order_date, days_gap
-- Flag customers with average gap > 30 days as "At Risk"
-- ------------------------------------------------------------
WITH customer_orders AS (
    SELECT
        customer_id,
        order_date,
        LAG(order_date) OVER (PARTITION BY customer_id ORDER BY order_date) AS previous_order_date
    FROM orders
    WHERE customer_id IS NOT NULL
),
gaps AS (
    SELECT
        customer_id,
        order_date,
        previous_order_date,
        CASE
            WHEN previous_order_date IS NOT NULL
            THEN CAST(julianday(order_date) - julianday(previous_order_date) AS INTEGER)
        END AS days_gap
    FROM customer_orders
),
avg_gaps AS (
    SELECT customer_id, AVG(days_gap) AS avg_gap
    FROM gaps
    WHERE days_gap IS NOT NULL
    GROUP BY customer_id
)
SELECT
    g.customer_id,
    g.order_date,
    g.previous_order_date,
    g.days_gap,
    CASE WHEN a.avg_gap > 30 THEN 'At Risk' ELSE 'Active' END AS risk_flag
FROM gaps g
LEFT JOIN avg_gaps a ON a.customer_id = g.customer_id
ORDER BY g.customer_id, g.order_date;


-- ------------------------------------------------------------
-- Q16. Self-Join with Window Function: products frequently bought together
-- Show: product_a, product_b, times_bought_together
-- Exclude same product pairs and duplicate pairs (A-B / B-A shown once)
-- ------------------------------------------------------------
SELECT
    pa.product_name AS product_a,
    pb.product_name AS product_b,
    COUNT(*) AS times_bought_together
FROM order_items oi1
JOIN order_items oi2
    ON oi1.order_id = oi2.order_id
    AND oi1.product_id < oi2.product_id      -- avoids self-pairs & duplicate A-B/B-A
JOIN products pa ON pa.product_id = oi1.product_id
JOIN products pb ON pb.product_id = oi2.product_id
GROUP BY oi1.product_id, oi2.product_id
ORDER BY times_bought_together DESC
LIMIT 20;
