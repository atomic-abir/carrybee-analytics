-- =====================================================================
-- Q1. Delivery Success Rate and SLA Breach
-- Engine: SQLite 3
--
-- Assumptions (documented):
--  * Every row in `orders` is a closed consignment; order_status is the
--    final outcome. Observed values: 'Delivery', 'Return', 'Lost'.
--  * Delivery success rate = Delivery orders / ALL closed orders * 100
--    (Lost orders stay in the denominator: they are closed but not delivered).
--  * Daily return ratio: orders are bucketed by their CLOSURE day,
--    DATE(order_delivery_date). order_delivery_date is the timestamp of the
--    terminal event for every outcome (verified against order_logs: the
--    Delivery/Return/Lost log time equals order_delivery_date for 100% of
--    orders). Each day's ratio = returns closed that day / all orders closed
--    that day; the daily average is the simple mean of those daily ratios
--    (each day weighted equally), which differs from the overall ratio.
--  * Aging hours = order_delivery_date - order_pickup_date, in hours.
--  * SLA threshold: 24h if pickup_city = delivery_city, otherwise 48h.
--    delivery_city is the final city (after any City Change).
--  * SLA is evaluated for ALL closed orders (delivered, returned and lost):
--    the SLA measures time-to-closure, and Q6 explicitly requires
--    sla_breached for returned orders. Breach = aging strictly > threshold.
--  * Orders with a missing timestamp would be non-evaluable (none exist).
-- =====================================================================

-- @query: main
WITH order_sla AS (
    SELECT
        order_id,
        order_status,
        DATE(order_delivery_date) AS closure_day,
        (julianday(order_delivery_date) - julianday(order_pickup_date)) * 24 AS aging_hours,
        -- integer seconds: exact comparison at the 24h / 48h boundary (no floating-point error)
        CAST(strftime('%s', order_delivery_date) AS INTEGER)
          - CAST(strftime('%s', order_pickup_date) AS INTEGER)               AS aging_seconds,
        CASE WHEN pickup_city = delivery_city THEN 24 ELSE 48 END             AS sla_hours
    FROM orders
),
daily AS (
    -- one row per closure day with that day's return ratio
    SELECT
        closure_day,
        COUNT(*)                                        AS closed_orders,
        SUM(order_status = 'Return')                    AS returned_orders,
        1.0 * SUM(order_status = 'Return') / COUNT(*)   AS daily_return_ratio
    FROM order_sla
    GROUP BY closure_day
)
SELECT
    (SELECT COUNT(*) FROM order_sla)                                         AS total_orders,
    (SELECT SUM(order_status = 'Delivery') FROM order_sla)                   AS delivered_orders,
    ROUND(100.0 * (SELECT SUM(order_status = 'Delivery') FROM order_sla)
                / (SELECT COUNT(*) FROM order_sla), 2)                       AS delivery_success_rate_pct,
    (SELECT COUNT(*) FROM daily)                                             AS closure_days,
    ROUND(100.0 * (SELECT AVG(daily_return_ratio) FROM daily), 2)            AS daily_avg_return_ratio_pct,
    ROUND(100.0 * (SELECT SUM(order_status = 'Return') FROM order_sla)
                / (SELECT COUNT(*) FROM order_sla), 2)                       AS overall_return_ratio_pct,
    (SELECT SUM(aging_seconds > sla_hours * 3600) FROM order_sla)                     AS sla_breached_orders,
    ROUND(100.0 * (SELECT SUM(aging_seconds > sla_hours * 3600) FROM order_sla)
                / (SELECT COUNT(*) FROM order_sla), 2)                       AS sla_breach_rate_pct;

-- @query: sla_breach_by_outcome_and_route
-- Supporting breakdown: SLA breaches split by final status and route type.
SELECT
    order_status,
    CASE WHEN pickup_city = delivery_city THEN 'Same City (24h)' ELSE 'Outside City (48h)' END AS route_type,
    COUNT(*) AS orders,
    SUM((CAST(strftime('%s', order_delivery_date) AS INTEGER) - CAST(strftime('%s', order_pickup_date) AS INTEGER))
        > CASE WHEN pickup_city = delivery_city THEN 24 ELSE 48 END * 3600) AS sla_breached
FROM orders
GROUP BY order_status, route_type
ORDER BY order_status, route_type;

-- @query: daily_return_ratio
-- Supporting table: the daily ratios that are averaged above.
SELECT
    DATE(order_delivery_date)                                     AS closure_day,
    COUNT(*)                                                      AS closed_orders,
    SUM(order_status = 'Return')                                  AS returned_orders,
    ROUND(100.0 * SUM(order_status = 'Return') / COUNT(*), 2)     AS return_ratio_pct
FROM orders
GROUP BY closure_day
ORDER BY closure_day;
