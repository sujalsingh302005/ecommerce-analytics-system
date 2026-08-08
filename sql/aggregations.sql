-- ============================================================
-- aggregations.sql
-- Basic & Intermediate queries (joins, GROUP BY, aggregations)
-- ============================================================

-- ------------------------------------------------------------
-- Q1. Total revenue per category
-- revenue = quantity * unit_price * (1 - discount_percent/100)
-- ------------------------------------------------------------
SELECT
    p.category,
    ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)), 2) AS total_revenue
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
GROUP BY p.category
ORDER BY total_revenue DESC;


-- ------------------------------------------------------------
-- Q2. Top 10 customers by total order value
-- ------------------------------------------------------------
SELECT
    c.customer_id,
    c.customer_name,
    ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_percent / 100.0)), 2) AS total_order_value
FROM customers c
JOIN orders o      ON o.customer_id = c.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
GROUP BY c.customer_id, c.customer_name
ORDER BY total_order_value DESC
LIMIT 10;


-- ------------------------------------------------------------
-- Q3. Month-wise order count for the last 12 months
-- (relative to the most recent order_date in the dataset)
-- ------------------------------------------------------------
WITH bounds AS (
    SELECT MAX(order_date) AS max_date FROM orders
)
SELECT
    strftime('%Y-%m', o.order_date) AS order_month,
    COUNT(DISTINCT o.order_id)      AS order_count
FROM orders o, bounds b
WHERE o.order_date >= datetime(b.max_date, '-12 months')
GROUP BY order_month
ORDER BY order_month;


-- ------------------------------------------------------------
-- Q4. Customers who placed orders but never had any item delivered
-- ------------------------------------------------------------
SELECT DISTINCT c.customer_id, c.customer_name
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
WHERE c.customer_id NOT IN (
    SELECT DISTINCT customer_id
    FROM orders
    WHERE status = 'DELIVERED' AND customer_id IS NOT NULL
);


-- ------------------------------------------------------------
-- Q5. Products that were ordered but had more returns than purchases
-- (return = negative quantity rows; purchase = positive quantity rows)
-- ------------------------------------------------------------
SELECT
    p.product_id,
    p.product_name,
    SUM(CASE WHEN oi.quantity > 0 THEN oi.quantity ELSE 0 END)  AS total_purchased,
    SUM(CASE WHEN oi.quantity < 0 THEN -oi.quantity ELSE 0 END) AS total_returned
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
GROUP BY p.product_id, p.product_name
HAVING total_returned > total_purchased
ORDER BY total_returned DESC;


-- ------------------------------------------------------------
-- Q6. Return rate (returned items / total items) per category
-- ------------------------------------------------------------
SELECT
    p.category,
    SUM(CASE WHEN oi.quantity < 0 THEN -oi.quantity ELSE 0 END) AS returned_items,
    SUM(ABS(oi.quantity))                                       AS total_items,
    ROUND(
        1.0 * SUM(CASE WHEN oi.quantity < 0 THEN -oi.quantity ELSE 0 END)
        / NULLIF(SUM(ABS(oi.quantity)), 0), 4
    ) AS return_rate
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
GROUP BY p.category
ORDER BY return_rate DESC;
