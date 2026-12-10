-- =====================================================================
-- Q6. City Change Cases from Order Logs
-- Engine: SQLite 3
--
-- Assumptions (documented):
--  * order_logs has no dedicated event/reason column. A City Change is a
--    log row whose description contains 'City Change'; it is logged with
--    current_status = 'Hold' and reads:
--      "On hold - City Change processed. Delivery City: A -> B. Reason: R"
--  * city_change_reason = the text after 'Reason:' (kept verbatim,
--    including the source value 'unknown'; nothing is invented).
--  * One row per order: events are aggregated by order_id, so an order with
--    several City Change events would not be double counted; its reasons are
--    concatenated in chronological order with ' | '. (Each order has exactly
--    one City Change event in this dataset.)
--  * final_status = orders.order_status. aging_hours and sla_breached use the
--    same rules as Q1 (final delivery_city vs pickup_city; 24h / 48h).
-- =====================================================================

-- @query: main
WITH cc_events AS (
    SELECT
        order_id,
        log_creation_time,
        TRIM(SUBSTR(description, INSTR(description, 'Reason:') + 7)) AS reason
    FROM order_logs
    WHERE description LIKE '%City Change%'
    ORDER BY order_id, log_creation_time
),
cc_orders AS (
    SELECT order_id, GROUP_CONCAT(reason, ' | ') AS city_change_reason, COUNT(*) AS city_change_events
    FROM cc_events
    GROUP BY order_id
)
SELECT
    c.order_id,
    c.city_change_reason,
    o.order_status                                                                    AS final_status,
    ROUND((julianday(o.order_delivery_date) - julianday(o.order_pickup_date)) * 24, 2) AS aging_hours,
    CASE WHEN (CAST(strftime('%s', o.order_delivery_date) AS INTEGER) - CAST(strftime('%s', o.order_pickup_date) AS INTEGER))
              > CASE WHEN o.pickup_city = o.delivery_city THEN 24 ELSE 48 END * 3600
         THEN 'Yes' ELSE 'No' END                                                     AS sla_breached
FROM cc_orders c
JOIN orders o ON o.order_id = c.order_id
ORDER BY c.order_id;

-- @query: summary
WITH cc_orders AS (
    SELECT DISTINCT order_id FROM order_logs WHERE description LIKE '%City Change%'
)
SELECT
    COUNT(*)                                                          AS city_change_orders,
    SUM(o.order_status = 'Return')                                    AS returned_city_change_orders,
    SUM(o.order_status = 'Delivery')                                  AS delivered_city_change_orders,
    SUM(o.order_status = 'Lost')                                      AS lost_city_change_orders,
    ROUND(100.0 * SUM(o.order_status = 'Return') / COUNT(*), 2)       AS city_change_return_rate_pct,
    SUM((CAST(strftime('%s', o.order_delivery_date) AS INTEGER) - CAST(strftime('%s', o.order_pickup_date) AS INTEGER))
        > CASE WHEN o.pickup_city = o.delivery_city THEN 24 ELSE 48 END * 3600) AS sla_breached_orders,
    ROUND(AVG((julianday(o.order_delivery_date) - julianday(o.order_pickup_date)) * 24), 2) AS avg_aging_hours
FROM cc_orders c
JOIN orders o ON o.order_id = c.order_id;

-- @query: reason_distribution
SELECT
    TRIM(SUBSTR(l.description, INSTR(l.description, 'Reason:') + 7)) AS city_change_reason,
    COUNT(DISTINCT l.order_id)                                        AS orders,
    SUM(o.order_status = 'Return')                                    AS returned,
    ROUND(100.0 * SUM(o.order_status = 'Return') / COUNT(DISTINCT l.order_id), 2) AS return_rate_pct
FROM order_logs l
JOIN orders o ON o.order_id = l.order_id
WHERE l.description LIKE '%City Change%'
GROUP BY city_change_reason
ORDER BY orders DESC;
