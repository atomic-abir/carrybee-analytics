# CarryBee Express Ltd. — Data Analyst Technical Assessment

Task 1 — SQL Assessment · Task 2 — Operations Dashboard

| Item | Detail |
|---|---|
| Deliverable | Operations Intelligence dashboard + SQL assessment |
| Data | 700 closed orders · 4,052 order log events · 48 delivery men · 180 customers |
| Closure date range | 2026-03-02 → 2026-04-21 |
| SQL engine | SQLite 3 (all queries executed and verified) |
| Web dashboard | Deployment pending — see Section 9 (URL not yet available) |
| Looker Studio report | Pending publication — see Section 9 (URL not yet available) |
| Report date | 2026-12-10 |

## 1. Executive summary

CarryBee closed 700 consignments between 2026-03-02 and 2026-04-21. 473 were delivered (67.57%), the rest were returned or lost, and 282 orders (40.29%) exceeded their delivery SLA. Every figure in this report is computed from the four provided files; SQL results were re-derived independently in pandas (22/22 checks passed).

| # | Question | Metric | Answer |
|---|---|---|---|
| Q1 | Delivery Success Rate and SLA Breach | Overall delivery success rate | 67.57% |
| Q1 | Delivery Success Rate and SLA Breach | Daily average return ratio | 28.55% |
| Q1 | Delivery Success Rate and SLA Breach | Orders that breached SLA | 282 |
| Q2 | Multiple Deliveries to the Same Customer | Customers with > 1 delivered order in last 7 days | 22 |
| Q2 | Multiple Deliveries to the Same Customer | Window (inclusive) | 2026-04-15 → 2026-04-21 |
| Q3 | Registered City vs. Delivery City Mismatch | Distinct customers with a delivery-city mismatch | 66 |
| Q4 | Top 3 Delivery Men per Delivery City | Cities ranked | 12 |
| Q4 | Top 3 Delivery Men per Delivery City | Highest city-level delivered count | lybd (#529) — 41 in Sylhet |
| Q5 | Delivery Men with Tenure > 30 Days and Return Ratio > 20% | Delivery men flagged (tenure > 30 days and return ratio > 20%) | 32 of 48 |
| Q6 | City Change Cases from Order Logs | Distinct City Change orders | 111 |
| Q6 | City Change Cases from Order Logs | City Change orders ultimately returned | 26 |
| Q6 | City Change Cases from Order Logs | City Change return rate | 23.42% |
| Q6 | City Change Cases from Order Logs | City Change orders breaching SLA | 67 |

### Headline findings

- Cumilla is the strongest delivery city (76.47% success on 51 orders); Chattogram is the weakest (56.67%, with the highest lost rate of 11.67%).
- SLA performance is the main gap: 40.29% of orders breach, and the breach rate peaks at 45.9% in the week of 2026-04-13, when volume reached 207 orders — more than double a typical week.
- Orders that went on hold because the customer was unreachable were returned 40.0% of the time versus 22.8% for all other orders.
- City Change orders breach SLA at 60.4% vs 36.5% for other orders, but are returned slightly less often (23.4% vs 27.5%).
- 32 of 48 delivery men exceed 30 days of tenure with a return ratio above 20% — return risk is spread across the fleet, not concentrated in new hires.

## 2. Project objective

The assessment asks for (1) six SQL analyses of delivery success, returns, SLA, customers, delivery personnel and City Change events, and (2) an operations dashboard that helps the operations team monitor city-level performance and operational excellence.

This submission delivers both: executable SQLite queries with verified results, a multi-page web dashboard (HTML/CSS/JavaScript front end, Python/Flask read-only API over SQLite), and Looker Studio-ready datasets with a build guide for the official BI deliverable.

## 3. Dataset overview

| Table | Rows | Cols | Nulls | Dup rows | Columns |
|---|---|---|---|---|---|
| orders | 700 | 8 | 0 | 0 | order_id, order_status, customer_id, delivery_man_id, pickup_city, delivery_city, order_pickup_date, order_delivery_date |
| order_logs | 4052 | 7 | 0 | 0 | id, order_id, current_status, description, city, log_creation_time, log_update_time |
| delivery_men | 48 | 4 | 0 | 0 | id, name, working_area, joining_date |
| customers | 180 | 3 | 0 | 0 | id, name, address |

### Observed values

- order_status: Delivery (473), Return (188), Lost (39) — three outcomes, so 'Lost' is handled explicitly.
- order_logs.current_status: On the way to delivery (865), In Transit (811), Created (700), Picked (700), Delivery (473), Hold (276), Return (188), Lost (39).
- 12 cities appear in pickup_city, delivery_city, order_logs.city, working_area and customer addresses with one consistent spelling.
- Pickups 2026-03-01 → 2026-04-17; closures 2026-03-02 → 2026-04-21; joining dates 2025-12-05 → 2026-04-03.
- City Change: 111 'Hold' log events on 111 distinct orders (one event per order); reasons Customer Provided wrong address (48), Customer Requested Address Change (36), border area (17), unknown (10).

## 4. Data preprocessing methodology

A reproducible Python pipeline (scripts/inspect_data.py → clean_data.py → build_database.py) reads the original Excel files read-only and never modifies them.

- Text columns trimmed and inner whitespace collapsed; city names normalised to one canonical spelling (0 values changed — the data was already consistent).
- All timestamps parsed; invalid values would be flagged, not dropped (0 invalid).
- Only exact duplicate rows would be removed (0 found); no valid record was removed.
- Primary keys unique in all four tables; foreign keys fully matched (unmatched customer_id: 0, delivery_man_id: 0, log order_id: 0). 30 customers have no orders and are kept.
- Cross-checks: the 'Picked' log time equals order_pickup_date for 100.0% of orders; each order has exactly one terminal log (Delivery/Return/Lost) whose time equals order_delivery_date (100.0%) and whose status equals order_status (100.0%). order_delivery_date is therefore a closure timestamp for every outcome.
- Aging hours range 8.08–99.02 (mean 38.75); no negative aging; 0 orders exactly on a 24h/48h boundary.
- A sanitized copy of the database replaces customer names with 'Customer <id>' and keeps only the city of each address (format preserved), so the same SQL returns identical answers; this copy is the only one deployed.

## 5. Database relationships

| Parent | Key | Cardinality | Child |
|---|---|---|---|
| customers | id (PK) | 1 → many | orders.customer_id |
| delivery_men | id (PK) | 1 → many | orders.delivery_man_id |
| orders | order_id (PK) | 1 → many | order_logs.order_id (4–8 events per order) |

Analytical views: v_orders (one row per order with aging_hours, route_type, sla_hours, sla_status, registered city and City Change flag), v_city_changes (one row per City Change order) and v_delivery_man_performance. Log events are aggregated to one row per order before any join, which prevents one-to-many double counting.

- All 700 orders are closed historical consignments; order_status is the final outcome. Observed values are 'Delivery', 'Return' and 'Lost' — 'Lost' is a third outcome and is kept in every denominator.
- order_delivery_date is the closure timestamp for every outcome: it equals the timestamp of the terminal log event (Delivery, Return or Lost) for 100% of orders. Aging hours = order_delivery_date − order_pickup_date.
- SLA is evaluated for all closed orders (time to closure). Breach = aging strictly greater than 24h (same city) or 48h (outside city). No order lies exactly on a boundary and no timestamp is missing, so there are no 'Unknown' SLA records.
- Same city vs outside city compares pickup_city with the final delivery_city. For City Change orders, delivery_city already holds the changed city (verified: the 'to' city of every City Change event equals orders.delivery_city).
- The daily return ratio buckets orders by closure day DATE(order_delivery_date); its average weights each day equally and is therefore different from the overall return rate.
- The dataset is historical. The as-of reference date is the maximum order_delivery_date (2026-04-21 05:16:38). It anchors Q2's 7-day window (2026-04-15 to 2026-04-21, inclusive) and Q5's tenure.
- A customer 'received' an order only when its final status is 'Delivery' (Q2, Q3).
- The registered city is the third comma-separated token of the address ('area, zone, city'); all 180 addresses are well-formed.
- City Change events are identified from order_logs.description (no dedicated event or reason column exists) and aggregated to one row per order.
- Dashboard date filters and daily trends use the closure day. Official SQL assessment answers always use their full documented scope and ignore dashboard filters.

## 6. Task 1 — SQL assessment

All queries run on SQLite 3 against the database built from the provided files. Each is reproduced in full below as editable text (also supplied as .sql files). Results shown are the actual output of these queries.

### Q1. Delivery Success Rate and SLA Breach

**Question.** Find the overall delivery success rate. Find the daily average return ratio. Calculate how many orders breached SLA using the following rules: Same-city delivery SLA = 24 hours; Outside-city delivery SLA = 48 hours.

**Business objective.** Establish the headline reliability metrics of the network: how often parcels reach customers, how much volume comes back, and how often the delivery promise is broken.

**Answer:** Overall delivery success rate: **67.57%**; Daily average return ratio: **28.55%**; Orders that breached SLA: **282**

- Delivery success rate = orders with final status 'Delivery' ÷ all closed orders × 100.
- Daily return ratio = returns closed that day ÷ all orders closed that day; the daily average is the simple mean across closure days (each day weighted equally).
- Overall return ratio (all returns ÷ all orders) is reported separately to show the difference.
- Aging hours = order_delivery_date − order_pickup_date. Breach when aging > 24h (same city) or > 48h (outside city).

```sql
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
```

*Result set `main` — 1 row(s)*

| total_orders | delivered_orders | delivery_success_rate_pct | closure_days | daily_avg_return_ratio_pct | overall_return_ratio_pct | sla_breached_orders | sla_breach_rate_pct |
|---|---|---|---|---|---|---|---|
| 700 | 473 | 67.57 | 51 | 28.55 | 26.86 | 282 | 40.29 |

*Result set `sla_breach_by_outcome_and_route` — 6 row(s)*

| order_status | route_type | orders | sla_breached |
|---|---|---|---|
| Delivery | Outside City (48h) | 264 | 91 |
| Delivery | Same City (24h) | 209 | 77 |
| Lost | Outside City (48h) | 27 | 14 |
| Lost | Same City (24h) | 12 | 4 |
| Return | Outside City (48h) | 104 | 57 |
| Return | Same City (24h) | 84 | 39 |

*Result set `daily_return_ratio` — 51 row(s)*

| closure_day | closed_orders | returned_orders | return_ratio_pct |
|---|---|---|---|
| 2026-03-02 | 3 | 0 | 0.0 |
| 2026-03-03 | 9 | 2 | 22.22 |
| 2026-03-04 | 16 | 7 | 43.75 |
| 2026-03-05 | 9 | 3 | 33.33 |
| 2026-03-06 | 9 | 4 | 44.44 |
| 2026-03-07 | 11 | 2 | 18.18 |
| 2026-03-08 | 13 | 4 | 30.77 |
| 2026-03-09 | 9 | 3 | 33.33 |
| 2026-03-10 | 16 | 6 | 37.5 |
| 2026-03-11 | 12 | 3 | 25.0 |
| 2026-03-12 | 6 | 2 | 33.33 |
| 2026-03-13 | 9 | 1 | 11.11 |
| 2026-03-14 | 11 | 6 | 54.55 |
| 2026-03-15 | 15 | 4 | 26.67 |
| 2026-03-16 | 16 | 5 | 31.25 |

*Showing 15 of 51 rows; full result in the CSV download.*

- order_status values in the data are 'Delivery', 'Return' and 'Lost'; Lost orders remain in every denominator because they are closed but not delivered.
- Daily bucketing uses the closure day DATE(order_delivery_date). order_delivery_date equals the timestamp of the terminal log event (Delivery/Return/Lost) for 100% of orders, so it is a closure timestamp for every outcome, not only for delivered parcels.
- SLA is evaluated for all 700 closed orders (time-to-closure). Returned and lost orders are included because the SLA promise applies to the consignment, and Q6 explicitly asks for sla_breached on returned orders. A delivered-only view is shown in the supporting breakdown.
- Route type uses the final delivery_city (after any City Change) versus pickup_city.
- No order has an aging exactly equal to 24h or 48h, so the boundary rule (strictly greater) does not change the count. No timestamps are missing, so no order is non-evaluable.

- 473 of 700 closed orders were delivered (67.57%).
- The daily average return ratio across 51 closure days is 28.55%, slightly above the overall return ratio of 26.86%: low-volume days with high return shares pull the equal-weighted daily mean upward.
- 282 orders (40.29%) exceeded their SLA; 168 of them were delivered orders, so breaches are not only a returns problem.
- Same-city orders breach the 24h SLA at 39.3% versus 41.0% for outside-city orders against 48h.

### Q2. Multiple Deliveries to the Same Customer

**Question.** Find the number of customers who received more than one order in the last 7 days. Return the customer count. You may also include the customer list as a supporting table.

**Business objective.** Identify high-frequency recipients in the most recent week — candidates for consolidated delivery runs and loyalty programmes.

**Answer:** Customers with > 1 delivered order in last 7 days: **22**; Window (inclusive): **2026-04-15 → 2026-04-21**

- Reference date = DATE(MAX(order_delivery_date)) across all orders — the dataset's as-of date.
- Window = the 7 calendar days ending on the reference date, both ends inclusive.
- Count customers with more than one distinct delivered order closed inside the window.

```sql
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
```

*Result set `main` — 1 row(s)*

| window_start | window_end | customers_with_multiple_deliveries |
|---|---|---|
| 2026-04-15 | 2026-04-21 | 22 |

*Result set `customer_list` — 22 row(s)*

| customer_id | delivered_orders | first_delivery_in_window | last_delivery_in_window |
|---|---|---|---|
| 1030 | 17 | 2026-04-15 | 2026-04-20 |
| 1039 | 4 | 2026-04-15 | 2026-04-20 |
| 1150 | 4 | 2026-04-15 | 2026-04-19 |
| 1178 | 4 | 2026-04-16 | 2026-04-19 |
| 1010 | 3 | 2026-04-15 | 2026-04-18 |
| 1089 | 3 | 2026-04-15 | 2026-04-19 |
| 1095 | 3 | 2026-04-16 | 2026-04-19 |
| 1144 | 3 | 2026-04-15 | 2026-04-18 |
| 1166 | 3 | 2026-04-16 | 2026-04-18 |
| 1002 | 2 | 2026-04-16 | 2026-04-19 |
| 1011 | 2 | 2026-04-15 | 2026-04-17 |
| 1027 | 2 | 2026-04-18 | 2026-04-18 |
| 1044 | 2 | 2026-04-15 | 2026-04-17 |
| 1056 | 2 | 2026-04-16 | 2026-04-16 |
| 1060 | 2 | 2026-04-15 | 2026-04-16 |

*Showing 15 of 22 rows; full result in the CSV download.*

- 'Received' means final status 'Delivery'; returned and lost parcels were not received.
- The data is historical, so 'last 7 days' is anchored to the dataset's latest closure date rather than today's calendar date. The same reference date is used for tenure in Q5.
- COUNT(DISTINCT order_id) prevents any double counting.

- 22 customers received two or more parcels between 2026-04-15 and 2026-04-21; the most active received 17 deliveries.
- These recipients are natural candidates for consolidated drops and proactive delivery-slot communication.

### Q3. Registered City vs. Delivery City Mismatch

**Question.** How many distinct customers have received at least one order in a delivery city that differs from the city in their registered address? The customer address format is: area, zone, city.

**Business objective.** Measure how often parcels are delivered away from the customer's registered city — a signal of stale address data, gifting, or address-change behaviour that affects routing.

**Answer:** Distinct customers with a delivery-city mismatch: **66**

- Registered city = text after the second comma of the address, trimmed.
- Compare LOWER(TRIM(delivery_city)) with LOWER(registered_city) for delivered orders.
- Count distinct customers with at least one mismatching delivered order.

```sql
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
```

*Result set `main` — 1 row(s)*

| mismatched_customers |
|---|
| 66 |

*Result set `mismatch_detail` — 112 row(s)*

| customer_id | registered_city | actual_delivery_city | mismatched_deliveries |
|---|---|---|---|
| 1001 | Sylhet | Dhaka | 1 |
| 1002 | Gazipur | Dhaka | 2 |
| 1002 | Gazipur | Barishal | 1 |
| 1002 | Gazipur | Bogura | 1 |
| 1004 | Barishal | Mymensingh | 1 |
| 1005 | Sylhet | Mymensingh | 1 |
| 1007 | Gazipur | Dhaka | 1 |
| 1010 | Chattogram | Bogura | 1 |
| 1010 | Chattogram | Dhaka | 1 |
| 1011 | Bogura | Feni | 1 |
| 1011 | Bogura | Khulna | 1 |
| 1011 | Bogura | Mymensingh | 1 |
| 1012 | Bogura | Chattogram | 1 |
| 1015 | Dhaka | Barishal | 1 |
| 1015 | Dhaka | Mymensingh | 1 |

*Showing 15 of 112 rows; full result in the CSV download.*

*Result set `malformed_addresses` — 0 row(s)*

- 'Received' means final status 'Delivery'.
- All 180 addresses follow 'area, zone, city' (exactly two commas); malformed addresses would be excluded and listed by the data-quality statement (0 rows).
- delivery_city is the final delivery city after any City Change.

- 66 customers received at least one delivered order outside their registered city, across 112 customer–city combinations and 121 delivered orders.
- Mismatches indicate registered addresses that no longer reflect where customers receive parcels; refreshing address data at booking would improve routing accuracy.

### Q4. Top 3 Delivery Men per Delivery City

**Question.** Find the top 3 performing delivery man in each delivery_city, along with their total delivered order count.

**Business objective.** Recognise the strongest last-mile performers in every city and provide a benchmark for coaching the rest of the fleet.

**Answer:** Cities ranked: **12**; Highest city-level delivered count: **lybd (#529) — 41 in Sylhet**

- Aggregate delivered orders per (delivery_city, delivery_man).
- ROW_NUMBER() OVER (PARTITION BY delivery_city ORDER BY delivered DESC, success rate DESC, id ASC).
- Keep ranks 1–3. DENSE_RANK on delivered count is shown so genuine ties remain visible.

```sql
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
```

*Result set `main` — 36 row(s)*

| delivery_city | city_rank | delivery_man_id | delivery_man_name | total_delivered_orders | assigned_orders | success_rate_pct | dense_rank_by_count |
|---|---|---|---|---|---|---|---|
| Barishal | 1 | 541 | lybp | 8 | 10 | 80.0 | 1 |
| Barishal | 2 | 542 | lybq | 7 | 11 | 63.64 | 2 |
| Barishal | 3 | 543 | lybr | 5 | 8 | 62.5 | 3 |
| Bogura | 1 | 545 | lybt | 12 | 15 | 80.0 | 1 |
| Bogura | 2 | 547 | lybv | 5 | 8 | 62.5 | 2 |
| Bogura | 3 | 546 | lybu | 4 | 5 | 80.0 | 3 |
| Chattogram | 1 | 514 | lyao | 16 | 23 | 69.57 | 1 |
| Chattogram | 2 | 513 | lyan | 10 | 17 | 58.82 | 2 |
| Chattogram | 3 | 515 | lyap | 5 | 10 | 50.0 | 3 |
| Cumilla | 1 | 518 | lyas | 14 | 15 | 93.33 | 1 |
| Cumilla | 2 | 517 | lyar | 12 | 15 | 80.0 | 2 |
| Cumilla | 3 | 520 | lyau | 8 | 14 | 57.14 | 3 |
| Dhaka | 1 | 502 | lyac | 27 | 34 | 79.41 | 1 |
| Dhaka | 2 | 501 | lyab | 22 | 29 | 75.86 | 2 |
| Dhaka | 3 | 504 | lyae | 17 | 29 | 58.62 | 3 |

*Showing 15 of 36 rows; full result in the CSV download.*

- Performance = count of successfully delivered orders, as stated in the question.
- Ties on delivered count are broken by success rate in that city, then by the lower delivery_man_id, so the output is deterministic with exactly three rows per city.

- The top city-level performer is lybd with 41 delivered orders in Sylhet.
- 2 leaderboard positions involve a tie on delivered count that was resolved by success rate and then delivery_man_id.

### Q5. Delivery Men with Tenure > 30 Days and Return Ratio > 20%

**Question.** Find the delivery men whose joining tenure is more than 30 days and whose return ratio is above 20%. Tenure should be calculated relative to the maximum order_delivery_date in the dataset.

**Business objective.** Flag experienced riders whose return rates remain high — the population where coaching or route review has the largest expected impact.

**Answer:** Delivery men flagged (tenure > 30 days and return ratio > 20%): **32 of 48**

- Reference date = DATE(MAX(order_delivery_date)).
- tenure_days = whole days between DATE(joining_date) and the reference date.
- return_ratio = returned orders ÷ all assigned orders × 100.
- Filter tenure_days > 30 AND return_ratio > 20 (both strict).

```sql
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
```

*Result set `main` — 32 row(s)*

| delivery_man_id | delivery_man_name | working_area | tenure_days | total_orders | returned_orders | return_ratio |
|---|---|---|---|---|---|---|
| 512 | lyam | Narayanganj | 95 | 5 | 4 | 80.0 |
| 524 | lyay | Feni | 98 | 7 | 5 | 71.43 |
| 516 | lyaq | Chattogram | 93 | 10 | 6 | 60.0 |
| 507 | lyah | Gazipur | 49 | 7 | 4 | 57.14 |
| 508 | lyai | Gazipur | 84 | 7 | 4 | 57.14 |
| 531 | lybf | Sylhet | 57 | 25 | 11 | 44.0 |
| 515 | lyap | Chattogram | 76 | 10 | 4 | 40.0 |
| 527 | lybb | Mymensingh | 58 | 10 | 4 | 40.0 |
| 540 | lybo | Khulna | 96 | 16 | 6 | 37.5 |
| 528 | lybc | Mymensingh | 97 | 8 | 3 | 37.5 |
| 543 | lybr | Barishal | 52 | 8 | 3 | 37.5 |
| 547 | lybv | Bogura | 62 | 8 | 3 | 37.5 |
| 548 | lybw | Bogura | 67 | 8 | 3 | 37.5 |
| 504 | lyae | Dhaka | 72 | 29 | 10 | 34.48 |
| 537 | lybl | Khulna | 129 | 12 | 4 | 33.33 |

*Showing 15 of 32 rows; full result in the CSV download.*

*Result set `summary` — 1 row(s)*

| total_delivery_men | flagged_delivery_men |
|---|---|
| 48 | 32 |

- The return-ratio denominator is every order assigned to the delivery man (Delivery + Return + Lost).
- Zero-order delivery men would have an undefined ratio and be excluded (none exist).
- Missing joining dates would produce NULL tenure and be excluded (none exist).

- 32 of 48 delivery men meet both conditions — the issue is fleet-wide rather than isolated.
- The highest ratio is lyam (#512, Narayanganj) at 80.00% on 5 orders; small denominators make some ratios volatile, so the returned-order count should be read alongside the ratio.

### Q6. City Change Cases from Order Logs

**Question.** Identify all order IDs where City Change occurred in the order_logs table and return order_id, city_change_reason, final_status, aging_hours, sla_breached. Also report how many of these City Change orders were ultimately returned.

**Business objective.** Quantify the operational cost of mid-route delivery-city changes on returns and SLA.

**Answer:** Distinct City Change orders: **111**; City Change orders ultimately returned: **26**; City Change return rate: **23.42%**; City Change orders breaching SLA: **67**

- City Change = order_logs row whose description contains 'City Change' (logged as status 'Hold').
- Reason = text after 'Reason:' in the description.
- Aggregate by order_id (one row per order); join orders for final status, aging and SLA.

```sql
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
```

*Result set `main` — 111 row(s)*

| order_id | city_change_reason | final_status | aging_hours | sla_breached |
|---|---|---|---|---|
| 4000004 | Customer Requested Address Change | Return | 87.65 | Yes |
| 4000009 | Customer Provided wrong address | Delivery | 34.22 | No |
| 4000017 | Customer Provided wrong address | Delivery | 75.28 | Yes |
| 4000021 | Customer Requested Address Change | Delivery | 73.2 | Yes |
| 4000023 | Customer Provided wrong address | Delivery | 29.78 | Yes |
| 4000034 | border area | Delivery | 30.0 | No |
| 4000039 | Customer Provided wrong address | Lost | 64.61 | Yes |
| 4000045 | Customer Provided wrong address | Delivery | 41.99 | No |
| 4000050 | Customer Provided wrong address | Delivery | 43.2 | No |
| 4000057 | unknown | Delivery | 49.39 | Yes |
| 4000059 | Customer Requested Address Change | Delivery | 75.42 | Yes |
| 4000071 | Customer Requested Address Change | Return | 83.46 | Yes |
| 4000083 | Customer Requested Address Change | Delivery | 45.56 | No |
| 4000086 | Customer Provided wrong address | Delivery | 74.92 | Yes |
| 4000092 | Customer Requested Address Change | Delivery | 26.8 | Yes |

*Showing 15 of 111 rows; full result in the CSV download.*

*Result set `summary` — 1 row(s)*

| city_change_orders | returned_city_change_orders | delivered_city_change_orders | lost_city_change_orders | city_change_return_rate_pct | sla_breached_orders | avg_aging_hours |
|---|---|---|---|---|---|---|
| 111 | 26 | 76 | 9 | 23.42 | 67 | 46.15 |

*Result set `reason_distribution` — 4 row(s)*

| city_change_reason | orders | returned | return_rate_pct |
|---|---|---|---|
| Customer Provided wrong address | 48 | 7 | 14.58 |
| Customer Requested Address Change | 36 | 13 | 36.11 |
| border area | 17 | 3 | 17.65 |
| unknown | 10 | 3 | 30.0 |

- There is no dedicated event or reason column; the event and reason are parsed from the description text.
- Each order has exactly one City Change event in this data; if several existed, reasons would be concatenated chronologically with ' | ' and the order counted once.
- Reasons are kept verbatim, including the source value 'unknown'.
- aging_hours and sla_breached follow the Q1 rules using the final (changed) delivery_city.

- 111 orders had a City Change; 26 were returned (23.42%) and 67 breached SLA.
- The most frequent reason is 'Customer Provided wrong address' (48 orders); 'Customer Requested Address Change' has the highest return rate at 36.11%.

## 7. Independent verification

scripts/validate_results.py recomputes every answer with pandas directly from the original Excel files (not from SQLite) and compares it with the SQL output. An automated pytest suite also covers the API, filters, security and SQL edge cases (exact 24h/48h boundaries, the 7-day window edges, tenure of exactly 30 days, and an order with two City Change events).

| Check | SQL | pandas | Result |
|---|---|---|---|
| delivery success rate % | 67.57 | 67.57 | PASS |
| daily average return ratio % | 28.55 | 28.55 | PASS |
| closure days | 51 | 51 | PASS |
| overall return ratio % | 26.86 | 26.86 | PASS |
| SLA breached orders | 282 | 282 | PASS |
| orders exactly on SLA threshold (boundary safety) | 0 | 0 | PASS |
| boundary rule: 24.0h same-city is compliant | False | False | PASS |
| window start | 2026-04-15 | 2026-04-15 | PASS |
| window end | 2026-04-21 | 2026-04-21 | PASS |
| customers with >1 delivery in window | 22 | 22 | PASS |
| customer list matches | [1002, 1010, 1011, 1027, 1030, 1039, 1044, 1056, 1060, 1066, | [1002, 1010, 1011, 1027, 1030, 1039, 1044, 1056, 1060, 1066, | PASS |
| mismatched customers | 66 | 66 | PASS |
| mismatch detail rows | 112 | 112 | PASS |
| top-3 per city (city, id, delivered) identical | [['Barishal', 541, 8], ['Barishal', 542, 7], ['Barishal', 54 | [['Barishal', 541, 8], ['Barishal', 542, 7], ['Barishal', 54 | PASS |
| flagged delivery men | 32 | 32 | PASS |
| flagged ids identical | [501, 504, 506, 507, 508, 509, 510, 511, 512, 513, 514, 515, | [501, 504, 506, 507, 508, 509, 510, 511, 512, 513, 514, 515, | PASS |
| tenure days identical | {'512': 95, '524': 98, '516': 93, '507': 49, '508': 84, '531 | {'501': 107, '504': 72, '506': 77, '507': 49, '508': 84, '50 | PASS |
| City Change orders (distinct) | 111 | 111 | PASS |
| main result has one row per order (no inflation) | 111 | 111 | PASS |
| returned City Change orders | 26 | 26 | PASS |
| City Change SLA breaches | 67 | 67 | PASS |
| reason distribution | {'Customer Provided wrong address': 48, 'Customer Requested  | {'Customer Provided wrong address': 48, 'Customer Requested  | PASS |

## 8. Task 2 — Dashboard and visualization

The Operations Intelligence dashboard has eleven pages: Executive Overview, City Performance, SLA Analytics, Delivery Man Performance, Customer Analytics, City Change Analysis, Order Explorer, SQL Assessment, Data Quality, Reports & Downloads and About. It covers every minimum requirement: total orders, delivery success rate, SLA breach count and rate, status mix, performance by delivery_city and delivery man performance.

- Global filters (closure date range, pickup city, delivery city, status, delivery man, same/outside city, SLA status) update every KPI, chart and table; official SQL answers stay at their documented full scope.
- Interactive Chart.js charts with tooltips, legend toggles and drill-down (city bars open the city detail; the status donut applies a status filter).
- Searchable, sortable, paginated tables; server-side pagination for the order explorer; CSV exports; an order detail modal with the full log timeline.
- Light and dark themes (persisted, system-aware, no flash on load); responsive layouts tested at 1920, 1440, 1024, 768 and 390 px.
- Privacy: customers appear only as internal IDs and registered city; no names, phone numbers or full addresses are published.

## 9. Public links

| Link | URL / status |
|---|---|
| Web dashboard (Vercel) | Not yet deployed. Deploy with the steps in README.md, then regenerate this PDF with DASHBOARD_URL set. |
| Looker Studio report (official BI deliverable) | Not yet published. Build and share it with looker_studio/LOOKER_STUDIO_GUIDE.md, then regenerate this PDF with LOOKER_STUDIO_URL set. |

Links are never fabricated: they appear here only after the dashboard and report are actually published.

### Dashboard screenshots

Screenshots: see `reports/screenshots/`.

## 10. Business insights

Observed facts are stated with their evidence. Possible explanations are labelled as hypotheses; the data contains no return or loss reason codes, so causes cannot be proven.

### City performance

| Delivery city | Orders | Success | Return | Lost | SLA breach | Avg aging (h) |
|---|---|---|---|---|---|---|
| Cumilla | 51 | 76.47% | 15.69% | 7.84% | 35.29% | 35.1 |
| Dhaka | 114 | 71.05% | 24.56% | 4.39% | 40.35% | 39.6 |
| Rajshahi | 57 | 70.18% | 22.81% | 7.02% | 36.84% | 35.0 |
| Feni | 23 | 69.57% | 30.43% | 0.0% | 47.83% | 38.5 |
| Bogura | 36 | 69.44% | 27.78% | 2.78% | 27.78% | 34.0 |
| Sylhet | 134 | 68.66% | 27.61% | 3.73% | 37.31% | 37.3 |
| Barishal | 33 | 66.67% | 24.24% | 9.09% | 60.61% | 43.1 |
| Mymensingh | 60 | 66.67% | 28.33% | 5.0% | 40.0% | 37.9 |
| Khulna | 50 | 66.0% | 30.0% | 4.0% | 46.0% | 41.3 |
| Narayanganj | 38 | 63.16% | 31.58% | 5.26% | 34.21% | 41.5 |
| Gazipur | 44 | 61.36% | 31.82% | 6.82% | 38.64% | 41.2 |
| Chattogram | 60 | 56.67% | 31.67% | 11.67% | 48.33% | 42.7 |

### Findings

- Fact: Cumilla (76.47%) and Dhaka (71.05%) lead on delivery success; Chattogram (56.67%) trails, with the highest lost rate (11.67%) and a 48.33% SLA breach rate.
- Fact: Sylhet and Dhaka handle 248 of 700 orders, so their breach rates drive most absolute SLA breaches.
- Fact: same-city orders succeed 68.52% of the time and breach the 24h SLA 39.34%; outside-city orders succeed 66.84% and breach the 48h SLA 41.01%. A 24h same-city promise is missed almost as often as a 48h inter-city one.
- Fact: volume in the week of 2026-04-13 was 207 orders versus 70–98 in earlier weeks, and that week's SLA breach rate was 45.9%. Hypothesis: capacity did not scale with demand.
- Fact: orders with a 'Customer Unreachable' hold were returned 40.0% of the time (165 orders) vs 22.8% for the other 535. Failed contact is the clearest return signal in the logs.
- Fact: City Change orders average 46.2h aging vs 37.4h and breach SLA at 60.4% vs 36.5%. Re-routing adds transit time; it is not associated with more returns (23.4% vs 27.5%).
- Fact: returned and lost orders take longer to close (avg 44.2h and 46.0h) than delivered ones (36.0h), so returns also consume SLA capacity.
- Fact: top performers by volume are lybd (#529, Sylhet: 41 delivered, 83.67% success), lyac (#502, Dhaka: 27 delivered, 79.41% success), lybe (#530, Sylhet: 24 delivered, 64.86% success). Among riders with ≥15 orders, the lowest success rates are lybf (#531, 44.0%), lybo (#540, 56.25%), lyae (#504, 58.62%).
- Fact: customer 1030 accounts for 71 orders (51 delivered) across 9 delivery cities — about 10% of all volume. Hypothesis: a business or reseller account; it inflates repeat-delivery (Q2) and city-mismatch (Q3) counts.

## 11. Operational recommendations

- Prioritise SLA recovery in Barishal, Chattogram, Feni, the cities with the highest breach rates; set daily breach-rate targets per city using the SLA Analytics page.
- Plan surge capacity: the mid-April volume spike coincided with the highest breach rate. Use the daily trend to trigger extra riders or shifts when daily volume exceeds roughly 1.5× its trailing average.
- Reduce failed contacts: confirm availability (SMS/call) before the final delivery attempt and offer reschedule slots — 'Customer Unreachable' orders return at almost twice the baseline rate.
- Validate addresses at booking: 'Customer Provided wrong address' is the top City Change reason, and City Change orders breach SLA far more often. Address verification and capturing a reason instead of 'unknown' would cut re-routing.
- Coach the 32 riders flagged in Q5, starting with those who combine high return ratios with meaningful volume, and pair them with each city's top-3 performers from Q4.
- Treat same-city delivery as a separate product: its 24h promise is breached nearly as often as the 48h promise, suggesting first-mile-to-last-mile handoffs inside a city need their own monitoring.
- Set up a dedicated account view for high-volume customers such as 1030 so that consolidated deliveries can be planned.

## 12. Limitations

- The data covers about seven weeks (pickups 2026-03-01 to 2026-04-17); there is no prior period, so period-over-period changes are not shown.
- Several delivery men have small order counts (5–10), so their return ratios are volatile; counts are always shown with ratios.
- The data contains no reason codes for returns or lost parcels, so explanations for returns are hypotheses, not findings.
- Customer 1030 accounts for an unusually large share of deliveries in the final week (17 orders); repeat-customer metrics are sensitive to it.
- Correlation between City Change and SLA breach does not prove causation: re-routing adds transit distance, but other factors were not controlled.
- Customer names and address details are removed from the public database; analyses needing them must be re-run locally against the private database.
- The dataset covers roughly seven weeks with no earlier comparison period, so no period-over-period change figures are claimed.

## 13. Conclusion

CarryBee delivers 67.57% of consignments successfully, but 40.29% miss their SLA and returns average 28.55% of daily volume. The evidence points to three levers — capacity during demand peaks, customer contact before the final attempt, and address quality at booking — together with targeted coaching of the 32 high-return riders. The dashboard and SQL assets in this submission make each of these measurable on an ongoing basis.

