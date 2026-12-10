-- =====================================================================
-- CarryBee Express — Operations Intelligence
-- SQLite schema: source tables (original column names preserved),
-- indexes and reusable analytical views.
-- Timestamps are stored as ISO-8601 text 'YYYY-MM-DD HH:MM:SS' so that
-- SQLite date functions (julianday, DATE) work directly.
-- =====================================================================
PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_delivery_man_performance;
DROP VIEW IF EXISTS v_city_changes;
DROP VIEW IF EXISTS v_orders;
DROP TABLE IF EXISTS pipeline_meta;
DROP TABLE IF EXISTS order_logs;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS delivery_men;

-- Customers: address format is "area, zone, city".
CREATE TABLE customers (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    address     TEXT NOT NULL
);

-- Delivery personnel.
CREATE TABLE delivery_men (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    working_area  TEXT NOT NULL,
    joining_date  TEXT NOT NULL
);

-- One row per closed historical consignment; order_status = final outcome.
CREATE TABLE orders (
    order_id             INTEGER PRIMARY KEY,
    order_status         TEXT NOT NULL CHECK (order_status IN ('Delivery', 'Return', 'Lost')),
    customer_id          INTEGER NOT NULL REFERENCES customers(id),
    delivery_man_id      INTEGER NOT NULL REFERENCES delivery_men(id),
    pickup_city          TEXT NOT NULL,
    delivery_city        TEXT NOT NULL,
    order_pickup_date    TEXT NOT NULL,
    order_delivery_date  TEXT NOT NULL      -- timestamp of the terminal event (delivered / returned / lost)
);

-- Event trail: many log rows per order (one-to-many with orders).
CREATE TABLE order_logs (
    id                 INTEGER PRIMARY KEY,
    order_id           INTEGER NOT NULL REFERENCES orders(order_id),
    current_status     TEXT NOT NULL,
    description        TEXT NOT NULL,
    city               TEXT NOT NULL,
    log_creation_time  TEXT NOT NULL,
    log_update_time    TEXT NOT NULL
);

CREATE INDEX idx_orders_status        ON orders(order_status);
CREATE INDEX idx_orders_customer      ON orders(customer_id);
CREATE INDEX idx_orders_delivery_man  ON orders(delivery_man_id);
CREATE INDEX idx_orders_pickup_city   ON orders(pickup_city);
CREATE INDEX idx_orders_delivery_city ON orders(delivery_city);
CREATE INDEX idx_orders_delivery_date ON orders(order_delivery_date);
CREATE INDEX idx_logs_order           ON order_logs(order_id, log_creation_time);
CREATE INDEX idx_logs_status          ON order_logs(current_status);

-- ---------------------------------------------------------------------
-- v_city_changes: one row per order that had a City Change event.
-- City Change is recorded as a 'Hold' log whose description reads:
--   "On hold - City Change processed. Delivery City: A -> B. Reason: R"
-- GROUP BY order_id guarantees one row per order even if an order ever
-- had several City Change events (reasons are concatenated in time order).
-- ---------------------------------------------------------------------
CREATE VIEW v_city_changes AS
WITH events AS (
    SELECT
        order_id,
        log_creation_time,
        TRIM(SUBSTR(description, INSTR(description, 'Delivery City:') + 14,
                    INSTR(description, '->') - INSTR(description, 'Delivery City:') - 14)) AS from_city,
        TRIM(SUBSTR(description, INSTR(description, '->') + 2,
                    INSTR(description, '. Reason:') - INSTR(description, '->') - 2))       AS to_city,
        TRIM(SUBSTR(description, INSTR(description, 'Reason:') + 7))                       AS reason
    FROM order_logs
    WHERE description LIKE '%City Change%'
    ORDER BY order_id, log_creation_time
)
SELECT
    order_id,
    COUNT(*)                     AS city_change_events,
    GROUP_CONCAT(reason, ' | ')  AS city_change_reason,
    MIN(from_city)               AS original_delivery_city,   -- first event's origin (single event per order in this data)
    MAX(to_city)                 AS changed_delivery_city,
    MIN(log_creation_time)       AS first_city_change_time
FROM events
GROUP BY order_id;

-- ---------------------------------------------------------------------
-- v_orders: one row per order, enriched with SLA and dimension fields.
-- aging_hours = order_delivery_date - order_pickup_date (hours).
-- SLA threshold: 24h when pickup_city = delivery_city, otherwise 48h.
-- sla_status is 'Unknown' if either timestamp is missing (never 'Compliant').
-- ---------------------------------------------------------------------
CREATE VIEW v_orders AS
SELECT
    o.order_id,
    o.order_status,
    o.customer_id,
    o.delivery_man_id,
    dm.name                                   AS delivery_man_name,
    dm.working_area,
    o.pickup_city,
    o.delivery_city,
    o.order_pickup_date,
    o.order_delivery_date,
    DATE(o.order_pickup_date)                 AS pickup_day,
    DATE(o.order_delivery_date)               AS closure_day,
    CASE WHEN o.pickup_city = o.delivery_city THEN 'Same City' ELSE 'Outside City' END AS route_type,
    CASE WHEN o.pickup_city = o.delivery_city THEN 24 ELSE 48 END                       AS sla_hours,
    ROUND((julianday(o.order_delivery_date) - julianday(o.order_pickup_date)) * 24, 2)   AS aging_hours,
    CASE
        WHEN o.order_pickup_date IS NULL OR o.order_delivery_date IS NULL THEN NULL
        WHEN (CAST(strftime('%s', o.order_delivery_date) AS INTEGER) - CAST(strftime('%s', o.order_pickup_date) AS INTEGER))
             > CASE WHEN o.pickup_city = o.delivery_city THEN 24 ELSE 48 END * 3600 THEN 1
        ELSE 0
    END                                       AS sla_breached,
    CASE
        WHEN o.order_pickup_date IS NULL OR o.order_delivery_date IS NULL THEN 'Unknown'
        WHEN (CAST(strftime('%s', o.order_delivery_date) AS INTEGER) - CAST(strftime('%s', o.order_pickup_date) AS INTEGER))
             > CASE WHEN o.pickup_city = o.delivery_city THEN 24 ELSE 48 END * 3600 THEN 'Breached'
        ELSE 'Compliant'
    END                                       AS sla_status,
    TRIM(SUBSTR(c.address, INSTR(SUBSTR(c.address, INSTR(c.address, ',') + 1), ',') + INSTR(c.address, ',') + 1)) AS customer_registered_city,
    CASE WHEN cc.order_id IS NOT NULL THEN 1 ELSE 0 END AS has_city_change,
    cc.city_change_reason,
    cc.original_delivery_city
FROM orders o
JOIN delivery_men dm ON dm.id = o.delivery_man_id
JOIN customers   c  ON c.id  = o.customer_id
LEFT JOIN v_city_changes cc ON cc.order_id = o.order_id;

-- ---------------------------------------------------------------------
-- v_delivery_man_performance: one row per delivery man (all 48, even with 0 orders).
-- Tenure is measured against the maximum order_delivery_date in the dataset.
-- ---------------------------------------------------------------------
CREATE VIEW v_delivery_man_performance AS
WITH ref AS (SELECT MAX(order_delivery_date) AS ref_ts FROM orders),
agg AS (
    SELECT delivery_man_id,
           COUNT(*)                                             AS total_orders,
           SUM(order_status = 'Delivery')                       AS delivered_orders,
           SUM(order_status = 'Return')                         AS returned_orders,
           SUM(order_status = 'Lost')                           AS lost_orders,
           SUM(sla_breached)                                    AS sla_breached_orders,
           ROUND(AVG(aging_hours), 2)                           AS avg_aging_hours
    FROM v_orders
    GROUP BY delivery_man_id
)
SELECT
    dm.id                                                        AS delivery_man_id,
    dm.name                                                      AS delivery_man_name,
    dm.working_area,
    DATE(dm.joining_date)                                        AS joining_date,
    CAST(julianday(DATE(ref.ref_ts)) - julianday(DATE(dm.joining_date)) AS INTEGER) AS tenure_days,
    COALESCE(a.total_orders, 0)                                  AS total_orders,
    COALESCE(a.delivered_orders, 0)                              AS delivered_orders,
    COALESCE(a.returned_orders, 0)                               AS returned_orders,
    COALESCE(a.lost_orders, 0)                                   AS lost_orders,
    COALESCE(a.sla_breached_orders, 0)                           AS sla_breached_orders,
    a.avg_aging_hours,
    CASE WHEN COALESCE(a.total_orders, 0) = 0 THEN NULL
         ELSE ROUND(100.0 * a.delivered_orders / a.total_orders, 2) END AS success_rate,
    CASE WHEN COALESCE(a.total_orders, 0) = 0 THEN NULL
         ELSE ROUND(100.0 * a.returned_orders / a.total_orders, 2) END  AS return_ratio
FROM delivery_men dm
CROSS JOIN ref
LEFT JOIN agg a ON a.delivery_man_id = dm.id;
