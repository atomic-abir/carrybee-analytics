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
