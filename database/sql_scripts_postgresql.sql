/*
E-Commerce Analytics Project
PostgreSQL schema and analytical SQL queries.

This file creates the relational database structure used by the project and
contains reusable SQL queries for KPI validation and exploratory analysis.

Tables:
- products
- customers
- orders
- order_items

Relationships:
- orders.customer_id references customers.customer_id
- order_items.order_id references orders.order_id
- order_items.product_id references products.product_id

Run order:
1. Create the PostgreSQL database manually if it does not exist.
2. Run this script to create the tables.
3. Run generate_data.py to populate the tables.
4. Run analytics_pipeline.py to create dashboard outputs.

Notes:
- Monetary columns use NUMERIC instead of REAL to avoid floating-point rounding issues.
- The project uses synthetic data generated in Python.
- Cancelled and returned orders are excluded from most revenue and customer analyses.
*/


-- ============================================================
-- OPTIONAL RESET
-- ============================================================
-- Uncomment this block if you want to rebuild the database tables from scratch.
-- WARNING: This deletes all existing project data.
--
-- DROP TABLE IF EXISTS order_items;
-- DROP TABLE IF EXISTS orders;
-- DROP TABLE IF EXISTS customers;
-- DROP TABLE IF EXISTS products;


-- ============================================================
-- TABLE DEFINITIONS
-- ============================================================

CREATE TABLE IF NOT EXISTS products (
    product_id   TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    category     TEXT NOT NULL,
    price        NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    cost         NUMERIC(10, 2) NOT NULL CHECK (cost >= 0),
    stock_qty    INTEGER NOT NULL CHECK (stock_qty >= 0)
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id        TEXT PRIMARY KEY,
    first_name         TEXT NOT NULL,
    last_name          TEXT NOT NULL,
    email              TEXT UNIQUE NOT NULL,
    city               TEXT NOT NULL,
    state              TEXT NOT NULL,
    region             TEXT NOT NULL,
    segment            TEXT NOT NULL,
    registration_date  DATE NOT NULL,

    CONSTRAINT chk_customer_segment
        CHECK (segment IN ('Consumer', 'Corporate', 'Home Office')),

    CONSTRAINT chk_customer_region
        CHECK (region IN ('Northeast', 'Midwest', 'South', 'West'))
);

CREATE TABLE IF NOT EXISTS orders (
    order_id       TEXT PRIMARY KEY,
    customer_id    TEXT NOT NULL REFERENCES customers(customer_id),
    order_date     DATE NOT NULL,
    status         TEXT NOT NULL,
    total_revenue  NUMERIC(12, 2) NOT NULL CHECK (total_revenue >= 0),
    total_cost     NUMERIC(12, 2) NOT NULL CHECK (total_cost >= 0),
    total_profit   NUMERIC(12, 2) NOT NULL,
    total_qty      INTEGER NOT NULL CHECK (total_qty > 0),
    n_items        INTEGER NOT NULL CHECK (n_items > 0),

    CONSTRAINT chk_order_status
        CHECK (status IN ('Delivered', 'Shipped', 'Processing', 'Returned', 'Cancelled'))
);

CREATE TABLE IF NOT EXISTS order_items (
    item_id       TEXT PRIMARY KEY,
    order_id      TEXT NOT NULL REFERENCES orders(order_id),
    product_id    TEXT NOT NULL REFERENCES products(product_id),
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    unit_price    NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0),
    discount      NUMERIC(5, 2) NOT NULL CHECK (discount >= 0 AND discount <= 1),
    line_revenue  NUMERIC(12, 2) NOT NULL CHECK (line_revenue >= 0),
    line_cost     NUMERIC(12, 2) NOT NULL CHECK (line_cost >= 0)
);


-- ============================================================
-- INDEXES
-- ============================================================
-- These indexes are not required for a small synthetic dataset, but they make
-- the schema more realistic and support common analytical joins and filters.

CREATE INDEX IF NOT EXISTS idx_orders_customer_id
    ON orders(customer_id);

CREATE INDEX IF NOT EXISTS idx_orders_order_date
    ON orders(order_date);

CREATE INDEX IF NOT EXISTS idx_orders_status
    ON orders(status);

CREATE INDEX IF NOT EXISTS idx_order_items_order_id
    ON order_items(order_id);

CREATE INDEX IF NOT EXISTS idx_order_items_product_id
    ON order_items(product_id);

CREATE INDEX IF NOT EXISTS idx_customers_region
    ON customers(region);

CREATE INDEX IF NOT EXISTS idx_products_category
    ON products(category);


-- ============================================================
-- Q0: Basic data quality checks
-- ============================================================

-- Row counts by table
SELECT 'products' AS table_name, COUNT(*) AS row_count FROM products
UNION ALL
SELECT 'customers', COUNT(*) FROM customers
UNION ALL
SELECT 'orders', COUNT(*) FROM orders
UNION ALL
SELECT 'order_items', COUNT(*) FROM order_items;


-- Duplicate primary key check
SELECT 'products' AS table_name, COUNT(*) - COUNT(DISTINCT product_id) AS duplicate_ids FROM products
UNION ALL
SELECT 'customers', COUNT(*) - COUNT(DISTINCT customer_id) FROM customers
UNION ALL
SELECT 'orders', COUNT(*) - COUNT(DISTINCT order_id) FROM orders
UNION ALL
SELECT 'order_items', COUNT(*) - COUNT(DISTINCT item_id) FROM order_items;


-- Orphan relationship check
SELECT
    COUNT(*) FILTER (WHERE c.customer_id IS NULL) AS orders_without_customer,
    COUNT(*) FILTER (WHERE o.order_id IS NULL) AS items_without_order,
    COUNT(*) FILTER (WHERE p.product_id IS NULL) AS items_without_product
FROM order_items oi
LEFT JOIN orders o ON oi.order_id = o.order_id
LEFT JOIN products p ON oi.product_id = p.product_id
FULL JOIN orders ord ON FALSE
LEFT JOIN customers c ON ord.customer_id = c.customer_id;


-- ============================================================
-- Q1: Monthly revenue and profit
-- ============================================================

SELECT
    TO_CHAR(order_date, 'YYYY-MM') AS month,
    COUNT(order_id) AS n_orders,
    ROUND(SUM(total_revenue), 2) AS revenue,
    ROUND(SUM(total_profit), 2) AS profit,
    ROUND(AVG(total_revenue), 2) AS avg_order_value,
    ROUND(SUM(total_profit) / NULLIF(SUM(total_revenue), 0) * 100, 1) AS margin_pct
FROM orders
WHERE status NOT IN ('Cancelled', 'Returned')
GROUP BY 1
ORDER BY 1;


-- ============================================================
-- Q2: Quarterly revenue and profit
-- ============================================================

SELECT
    EXTRACT(YEAR FROM order_date)::INT AS year,
    CONCAT('Q', EXTRACT(QUARTER FROM order_date)::INT) AS quarter,
    COUNT(order_id) AS n_orders,
    ROUND(SUM(total_revenue), 2) AS revenue,
    ROUND(SUM(total_profit), 2) AS profit,
    ROUND(AVG(total_revenue), 2) AS avg_order_value
FROM orders
WHERE status NOT IN ('Cancelled', 'Returned')
GROUP BY 1, 2
ORDER BY 1, 2;


-- ============================================================
-- Q3: Top products by revenue
-- ============================================================

SELECT
    p.product_id,
    p.name,
    p.category,
    SUM(oi.quantity) AS units_sold,
    ROUND(SUM(oi.line_revenue), 2) AS revenue,
    ROUND(SUM(oi.line_revenue - oi.line_cost), 2) AS profit,
    ROUND(
        SUM(oi.line_revenue - oi.line_cost)
        / NULLIF(SUM(oi.line_revenue), 0) * 100,
        1
    ) AS margin_pct,
    ROUND(AVG(oi.discount) * 100, 1) AS avg_discount_pct,
    DENSE_RANK() OVER (ORDER BY SUM(oi.line_revenue) DESC) AS revenue_rank
FROM order_items oi
JOIN products p ON oi.product_id = p.product_id
JOIN orders o ON oi.order_id = o.order_id
WHERE o.status NOT IN ('Cancelled', 'Returned')
GROUP BY p.product_id, p.name, p.category
ORDER BY revenue DESC
LIMIT 20;


-- ============================================================
-- Q4: Top product per category
-- ============================================================

WITH category_products AS (
    SELECT
        p.category,
        p.product_id,
        p.name,
        ROUND(SUM(oi.line_revenue), 2) AS revenue,
        ROW_NUMBER() OVER (
            PARTITION BY p.category
            ORDER BY SUM(oi.line_revenue) DESC
        ) AS rn
    FROM order_items oi
    JOIN products p ON oi.product_id = p.product_id
    JOIN orders o ON oi.order_id = o.order_id
    WHERE o.status NOT IN ('Cancelled', 'Returned')
    GROUP BY p.category, p.product_id, p.name
)
SELECT
    category,
    product_id,
    name,
    revenue
FROM category_products
WHERE rn = 1
ORDER BY revenue DESC;


-- ============================================================
-- Q5: Customer lifetime value proxy
-- CLV score = revenue * LN(1 + orders)
-- This is a simple ranking proxy, not a predictive CLV model.
-- ============================================================

SELECT
    c.customer_id,
    c.segment,
    c.region,
    COUNT(DISTINCT o.order_id) AS n_orders,
    ROUND(SUM(o.total_revenue), 2) AS total_revenue,
    ROUND(AVG(o.total_revenue), 2) AS avg_order_value,
    MIN(o.order_date) AS first_order_date,
    MAX(o.order_date) AS last_order_date,
    (MAX(o.order_date) - MIN(o.order_date))::INT AS tenure_days,
    ROUND(SUM(o.total_revenue) * LN(1 + COUNT(DISTINCT o.order_id)), 2) AS clv_score
FROM customers c
JOIN orders o ON c.customer_id = o.customer_id
WHERE o.status NOT IN ('Cancelled', 'Returned')
GROUP BY c.customer_id, c.segment, c.region
HAVING COUNT(DISTINCT o.order_id) >= 1
ORDER BY total_revenue DESC;


-- ============================================================
-- Q6: CLV by customer segment
-- ============================================================

WITH customer_revenue AS (
    SELECT
        customer_id,
        SUM(total_revenue) AS total_revenue
    FROM orders
    WHERE status NOT IN ('Cancelled', 'Returned')
    GROUP BY customer_id
)
SELECT
    c.segment,
    COUNT(DISTINCT c.customer_id) AS n_customers,
    ROUND(AVG(cr.total_revenue), 2) AS avg_clv,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY cr.total_revenue)::NUMERIC, 2) AS median_clv,
    ROUND(SUM(cr.total_revenue), 2) AS segment_revenue
FROM customers c
JOIN customer_revenue cr ON c.customer_id = cr.customer_id
GROUP BY c.segment
ORDER BY avg_clv DESC;


-- ============================================================
-- Q7: New vs repeat orders
-- ============================================================

WITH first_orders AS (
    SELECT
        customer_id,
        MIN(order_date) AS first_date
    FROM orders
    WHERE status NOT IN ('Cancelled', 'Returned')
    GROUP BY customer_id
)
SELECT
    TO_CHAR(o.order_date, 'YYYY-MM') AS month,
    SUM(CASE WHEN o.order_date = f.first_date THEN 1 ELSE 0 END) AS new_customers,
    SUM(CASE WHEN o.order_date > f.first_date THEN 1 ELSE 0 END) AS repeat_orders,
    ROUND(
        SUM(CASE WHEN o.order_date > f.first_date THEN 1 ELSE 0 END)::NUMERIC
        / NULLIF(COUNT(o.order_id), 0) * 100,
        1
    ) AS repeat_order_rate_pct
FROM orders o
JOIN first_orders f ON o.customer_id = f.customer_id
WHERE o.status NOT IN ('Cancelled', 'Returned')
GROUP BY 1
ORDER BY 1;


-- ============================================================
-- Q8: Low-performing products
-- Products under 100 sold units are candidates for review.
-- ============================================================

SELECT
    p.product_id,
    p.name,
    p.category,
    p.price,
    COALESCE(SUM(oi.quantity), 0) AS units_sold,
    COALESCE(ROUND(SUM(oi.line_revenue), 2), 0) AS revenue,
    COALESCE(
        ROUND(
            SUM(oi.line_revenue - oi.line_cost)
            / NULLIF(SUM(oi.line_revenue), 0) * 100,
            1
        ),
        0
    ) AS margin_pct,
    COALESCE(ROUND(AVG(oi.discount) * 100, 1), 0) AS avg_discount_pct
FROM products p
LEFT JOIN order_items oi ON p.product_id = oi.product_id
LEFT JOIN orders o ON oi.order_id = o.order_id
    AND o.status NOT IN ('Cancelled', 'Returned')
GROUP BY p.product_id, p.name, p.category, p.price
HAVING COALESCE(SUM(oi.quantity), 0) < 100
ORDER BY revenue ASC;


-- ============================================================
-- Q9: Category performance
-- ============================================================

SELECT
    p.category,
    COUNT(DISTINCT o.order_id) AS n_orders,
    COUNT(DISTINCT o.customer_id) AS n_customers,
    SUM(oi.quantity) AS units_sold,
    ROUND(SUM(oi.line_revenue), 2) AS revenue,
    ROUND(SUM(oi.line_revenue - oi.line_cost), 2) AS profit,
    ROUND(
        SUM(oi.line_revenue - oi.line_cost)
        / NULLIF(SUM(oi.line_revenue), 0) * 100,
        1
    ) AS margin_pct,
    ROUND(AVG(oi.discount) * 100, 1) AS avg_discount_pct,
    ROUND(SUM(oi.line_revenue) / NULLIF(COUNT(DISTINCT o.order_id), 0), 2) AS revenue_per_order
FROM order_items oi
JOIN products p ON oi.product_id = p.product_id
JOIN orders o ON oi.order_id = o.order_id
WHERE o.status NOT IN ('Cancelled', 'Returned')
GROUP BY p.category
ORDER BY revenue DESC;


-- ============================================================
-- Q10: Geographic performance
-- ============================================================

SELECT
    c.region,
    c.state,
    COUNT(DISTINCT o.order_id) AS n_orders,
    COUNT(DISTINCT c.customer_id) AS n_customers,
    ROUND(SUM(o.total_revenue), 2) AS revenue,
    ROUND(AVG(o.total_revenue), 2) AS avg_order_value,
    ROUND(
        SUM(o.total_revenue)
        / NULLIF(SUM(SUM(o.total_revenue)) OVER (), 0) * 100,
        1
    ) AS revenue_share_pct
FROM orders o
JOIN customers c ON o.customer_id = c.customer_id
WHERE o.status NOT IN ('Cancelled', 'Returned')
GROUP BY c.region, c.state
ORDER BY revenue DESC;


-- ============================================================
-- Q11: Repeat buyer and inactivity snapshot
-- Repeat Buyer Rate = percentage of customers with more than one valid order.
-- Inactive Customer Rate = percentage of customers with no valid order in the
-- last 180 days, using 2025-01-01 as the analysis reference date.
-- ============================================================

WITH customer_activity AS (
    SELECT
        customer_id,
        COUNT(DISTINCT order_id) AS n_orders,
        MAX(order_date) AS last_order_date,
        ('2025-01-01'::DATE - MAX(order_date))::INT AS days_since_last
    FROM orders
    WHERE status NOT IN ('Cancelled', 'Returned')
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS total_customers,
    SUM(CASE WHEN n_orders > 1 THEN 1 ELSE 0 END) AS repeat_customers,
    ROUND(
        SUM(CASE WHEN n_orders > 1 THEN 1 ELSE 0 END)::NUMERIC
        / NULLIF(COUNT(*), 0) * 100,
        1
    ) AS repeat_buyer_rate_pct,
    SUM(CASE WHEN days_since_last > 180 THEN 1 ELSE 0 END) AS inactive_customers_180d,
    ROUND(
        SUM(CASE WHEN days_since_last > 180 THEN 1 ELSE 0 END)::NUMERIC
        / NULLIF(COUNT(*), 0) * 100,
        1
    ) AS inactive_customer_rate_180d_pct
FROM customer_activity;


-- ============================================================
-- Q12: Cohort retention base table
-- Pivoting and formatting are done in Python for the dashboard.
-- ============================================================

WITH first_purchase AS (
    SELECT
        customer_id,
        DATE_TRUNC('month', MIN(order_date))::DATE AS cohort_month
    FROM orders
    WHERE status NOT IN ('Cancelled', 'Returned')
    GROUP BY customer_id
),
order_periods AS (
    SELECT
        o.customer_id,
        fp.cohort_month,
        DATE_TRUNC('month', o.order_date)::DATE AS order_month,
        (
            (EXTRACT(YEAR FROM AGE(DATE_TRUNC('month', o.order_date), fp.cohort_month))::INT * 12)
            + EXTRACT(MONTH FROM AGE(DATE_TRUNC('month', o.order_date), fp.cohort_month))::INT
        ) AS period_number
    FROM orders o
    JOIN first_purchase fp ON o.customer_id = fp.customer_id
    WHERE o.status NOT IN ('Cancelled', 'Returned')
)
SELECT
    TO_CHAR(cohort_month, 'YYYY-MM') AS cohort_month,
    period_number,
    COUNT(DISTINCT customer_id) AS active_customers
FROM order_periods
GROUP BY cohort_month, period_number
ORDER BY cohort_month, period_number;


-- ============================================================
-- Q13: Order status breakdown
-- ============================================================

SELECT
    status,
    COUNT(*) AS n_orders,
    ROUND(SUM(total_revenue), 2) AS revenue_impact,
    ROUND(COUNT(*)::NUMERIC / NULLIF(SUM(COUNT(*)) OVER (), 0) * 100, 1) AS pct_of_all_orders
FROM orders
GROUP BY status
ORDER BY n_orders DESC;