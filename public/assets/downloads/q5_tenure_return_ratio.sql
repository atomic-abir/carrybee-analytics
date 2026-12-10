-- =====================================================================
-- Q5. Delivery Men with Tenure > 30 Days and Return Ratio > 20%
-- Engine: SQLite 3
--
-- Assumptions (documented):
--  * Reference date = MAX(order_delivery_date) in the orders table
--    (as required by the assessment) = 2026-04-21.
--  * tenure_days = whole calendar days between DATE(joining_date) and the
--    reference DATE. Condition: tenure_days > 30 (strictly).
--  * return_ratio = returned orders / ALL orders assigned to the delivery man
--    (Delivery + Return + Lost) * 100. Condition: > 20 (strictly).
--  * Delivery men with zero orders have an undefined ratio and are excluded
--    (LEFT JOIN + NULL ratio; none exist in this dataset).
--  * Missing joining dates would yield NULL tenure and be excluded (none exist).
-- =====================================================================

-- @query: main
WITH ref AS (
    SELECT DATE(MAX(order_delivery_date)) AS ref_day FROM orders
),
dm_orders AS (
    SELECT
        delivery_man_id,
        COUNT(*)                       AS total_orders,
        SUM(order_status = 'Return')   AS returned_orders
    FROM orders
    GROUP BY delivery_man_id
),
dm_metrics AS (
    SELECT
        dm.id                                                               AS delivery_man_id,
        dm.name                                                             AS delivery_man_name,
        dm.working_area,
        CAST(julianday(ref.ref_day) - julianday(DATE(dm.joining_date)) AS INTEGER) AS tenure_days,
        COALESCE(o.total_orders, 0)                                         AS total_orders,
        COALESCE(o.returned_orders, 0)                                      AS returned_orders,
        CASE WHEN COALESCE(o.total_orders, 0) = 0 THEN NULL
             ELSE 100.0 * o.returned_orders / o.total_orders END            AS return_ratio
    FROM delivery_men dm
    CROSS JOIN ref
    LEFT JOIN dm_orders o ON o.delivery_man_id = dm.id
)
SELECT
    delivery_man_id,
    delivery_man_name,
    working_area,
    tenure_days,
    total_orders,
    returned_orders,
    ROUND(return_ratio, 2) AS return_ratio
FROM dm_metrics
WHERE tenure_days > 30
  AND return_ratio > 20
ORDER BY return_ratio DESC, returned_orders DESC, delivery_man_id;

-- @query: summary
SELECT
    (SELECT COUNT(*) FROM delivery_men) AS total_delivery_men,
    COUNT(*)                            AS flagged_delivery_men
FROM (
    SELECT dm.id
    FROM delivery_men dm
    JOIN orders o ON o.delivery_man_id = dm.id
    GROUP BY dm.id
    HAVING CAST(julianday((SELECT DATE(MAX(order_delivery_date)) FROM orders))
                - julianday(DATE(dm.joining_date)) AS INTEGER) > 30
       AND 100.0 * SUM(o.order_status = 'Return') / COUNT(*) > 20
);
