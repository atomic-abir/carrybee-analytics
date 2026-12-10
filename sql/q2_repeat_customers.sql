-- =====================================================================
-- Q2. Multiple Deliveries to the Same Customer (last 7 days)
-- Engine: SQLite 3
--
-- Assumptions (documented):
--  * "Received" = order_status = 'Delivery' (returned/lost parcels were not received).
--  * The data is historical, so "today" is the dataset's as-of date:
--    the maximum order_delivery_date across ALL orders (2026-04-21),
--    the same reference used for tenure in Q5.
--  * "Last 7 days" = 7 calendar days ending on the reference date, inclusive:
--    DATE(order_delivery_date) BETWEEN ref_day - 6 days AND ref_day.
--  * A customer qualifies with > 1 delivered order inside the window
--    (COUNT(DISTINCT order_id) guards against any duplicate rows).
-- =====================================================================

-- @query: main
WITH ref AS (
    SELECT DATE(MAX(order_delivery_date))              AS ref_day,
           DATE(MAX(order_delivery_date), '-6 days')   AS window_start
    FROM orders
),
window_deliveries AS (
    SELECT o.customer_id, o.order_id
    FROM orders o
    CROSS JOIN ref
    WHERE o.order_status = 'Delivery'
      AND DATE(o.order_delivery_date) BETWEEN ref.window_start AND ref.ref_day
),
per_customer AS (
    SELECT customer_id, COUNT(DISTINCT order_id) AS delivered_orders
    FROM window_deliveries
    GROUP BY customer_id
    HAVING COUNT(DISTINCT order_id) > 1
)
SELECT
    (SELECT window_start FROM ref)  AS window_start,
    (SELECT ref_day FROM ref)       AS window_end,
    COUNT(*)                        AS customers_with_multiple_deliveries
FROM per_customer;

-- @query: customer_list
-- Supporting table: the qualifying customers.
WITH ref AS (
    SELECT DATE(MAX(order_delivery_date)) AS ref_day,
           DATE(MAX(order_delivery_date), '-6 days') AS window_start
    FROM orders
)
SELECT
    o.customer_id,
    COUNT(DISTINCT o.order_id)          AS delivered_orders,
    MIN(DATE(o.order_delivery_date))    AS first_delivery_in_window,
    MAX(DATE(o.order_delivery_date))    AS last_delivery_in_window
FROM orders o
CROSS JOIN ref
WHERE o.order_status = 'Delivery'
  AND DATE(o.order_delivery_date) BETWEEN ref.window_start AND ref.ref_day
GROUP BY o.customer_id
HAVING COUNT(DISTINCT o.order_id) > 1
ORDER BY delivered_orders DESC, o.customer_id;
