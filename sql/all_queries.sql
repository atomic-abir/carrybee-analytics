-- =====================================================================
-- CarryBee Express Ltd. — Data Analyst Technical Assessment
-- Task 1: all six SQL queries (SQLite 3). Each file is also provided separately.
-- Run against data/carrybee.db (or the sanitized data/carrybee_public.db: identical results).
-- =====================================================================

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

-- =====================================================================
-- Q3. Registered City vs. Delivery City Mismatch
-- Engine: SQLite 3
--
-- Assumptions (documented):
--  * Registered address format is "area, zone, city"; the city is the text
--    after the SECOND comma, trimmed. All 180 addresses have exactly 2 commas;
--    addresses that do not would be excluded and reported separately.
--  * City names are compared case- and whitespace-insensitively
--    (LOWER(TRIM(...))).
--  * "Received an order" = order_status = 'Delivery'. Returned or lost
--    parcels were never received by the customer.
--  * delivery_city is the final delivery city (after any City Change).
-- =====================================================================

-- @query: main
WITH customer_city AS (
    SELECT
        id AS customer_id,
        -- text after the 2nd comma = city
        TRIM(SUBSTR(SUBSTR(address, INSTR(address, ',') + 1),
                    INSTR(SUBSTR(address, INSTR(address, ',') + 1), ',') + 1)) AS registered_city,
        (LENGTH(address) - LENGTH(REPLACE(address, ',', ''))) AS comma_count
    FROM customers
)
SELECT COUNT(DISTINCT o.customer_id) AS mismatched_customers
FROM orders o
JOIN customer_city cc ON cc.customer_id = o.customer_id
WHERE o.order_status = 'Delivery'
  AND cc.comma_count = 2                                         -- well-formed addresses only
  AND LOWER(TRIM(o.delivery_city)) <> LOWER(cc.registered_city);

-- @query: mismatch_detail
-- Supporting table: one row per customer x actual delivery city that differs.
WITH customer_city AS (
    SELECT id AS customer_id,
           TRIM(SUBSTR(SUBSTR(address, INSTR(address, ',') + 1),
                       INSTR(SUBSTR(address, INSTR(address, ',') + 1), ',') + 1)) AS registered_city,
           (LENGTH(address) - LENGTH(REPLACE(address, ',', ''))) AS comma_count
    FROM customers
)
SELECT
    o.customer_id,
    cc.registered_city,
    o.delivery_city              AS actual_delivery_city,
    COUNT(DISTINCT o.order_id)   AS mismatched_deliveries
FROM orders o
JOIN customer_city cc ON cc.customer_id = o.customer_id
WHERE o.order_status = 'Delivery'
  AND cc.comma_count = 2
  AND LOWER(TRIM(o.delivery_city)) <> LOWER(cc.registered_city)
GROUP BY o.customer_id, cc.registered_city, o.delivery_city
ORDER BY o.customer_id, mismatched_deliveries DESC;

-- @query: malformed_addresses
-- Data-quality check: addresses not in "area, zone, city" form (expected: 0 rows).
SELECT id AS customer_id, (LENGTH(address) - LENGTH(REPLACE(address, ',', ''))) AS comma_count
FROM customers
WHERE (LENGTH(address) - LENGTH(REPLACE(address, ',', ''))) <> 2;

-- =====================================================================
-- Q4. Top 3 Delivery Men per Delivery City
-- Engine: SQLite 3 (window functions require SQLite >= 3.25)
--
-- Assumptions (documented):
--  * "Performing" = number of successfully delivered orders
--    (order_status = 'Delivery') within that delivery_city.
--  * A delivery man can appear in several cities if he delivered there.
--  * Tie-breaking is deterministic: delivered count DESC, then delivery
--    success rate in that city DESC, then delivery_man_id ASC. ROW_NUMBER()
--    therefore returns exactly 3 rows per city. DENSE_RANK on the delivered
--    count alone is also returned so genuine ties stay visible.
-- =====================================================================

-- @query: main
WITH city_dm AS (
    SELECT
        o.delivery_city,
        o.delivery_man_id,
        dm.name                          AS delivery_man_name,
        SUM(o.order_status = 'Delivery') AS delivered_orders,
        COUNT(*)                         AS assigned_orders
    FROM orders o
    JOIN delivery_men dm ON dm.id = o.delivery_man_id
    GROUP BY o.delivery_city, o.delivery_man_id, dm.name
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY delivery_city
                           ORDER BY delivered_orders DESC,
                                    1.0 * delivered_orders / assigned_orders DESC,
                                    delivery_man_id ASC)            AS city_rank,
        DENSE_RANK() OVER (PARTITION BY delivery_city
                           ORDER BY delivered_orders DESC)          AS dense_rank_by_count
    FROM city_dm
    WHERE delivered_orders > 0
)
SELECT
    delivery_city,
    city_rank,
    delivery_man_id,
    delivery_man_name,
    delivered_orders                                               AS total_delivered_orders,
    assigned_orders,
    ROUND(100.0 * delivered_orders / assigned_orders, 2)           AS success_rate_pct,
    dense_rank_by_count
FROM ranked
WHERE city_rank <= 3
ORDER BY delivery_city, city_rank;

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
