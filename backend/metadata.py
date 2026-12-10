"""Static documentation content shared by the API, the downloads generator and the PDF report:
data dictionary, metric definitions, assumptions and limitations."""

DATA_DICTIONARY = [
    # table, column, type, key, description
    ("orders", "order_id", "INTEGER", "PK", "Unique consignment identifier (700 distinct values, 4000001–4000700)."),
    ("orders", "order_status", "TEXT", "", "Final outcome of the closed consignment: 'Delivery' (delivered), 'Return' (returned to merchant) or 'Lost'."),
    ("orders", "customer_id", "INTEGER", "FK → customers.id", "Recipient customer."),
    ("orders", "delivery_man_id", "INTEGER", "FK → delivery_men.id", "Delivery man assigned to the consignment."),
    ("orders", "pickup_city", "TEXT", "", "City where the parcel was picked up (12 cities). City-level analysis dimension."),
    ("orders", "delivery_city", "TEXT", "", "Final delivery city (after any City Change). City-level analysis dimension."),
    ("orders", "order_pickup_date", "DATETIME", "", "Pickup timestamp; equals the 'Picked' log event time for every order."),
    ("orders", "order_delivery_date", "DATETIME", "", "Closure timestamp; equals the terminal log event (Delivery/Return/Lost) time for every order."),
    ("order_logs", "id", "INTEGER", "PK", "Log event identifier (ascending in event order)."),
    ("order_logs", "order_id", "INTEGER", "FK → orders.order_id", "Order the event belongs to (one order → many logs; 4–8 events per order)."),
    ("order_logs", "current_status", "TEXT", "", "Event status: Created, Picked, In Transit, On the way to delivery, Hold, Delivery, Return, Lost."),
    ("order_logs", "description", "TEXT", "", "Free-text event detail. City Change events read 'On hold - City Change processed. Delivery City: A -> B. Reason: R'."),
    ("order_logs", "city", "TEXT", "", "City where the event was recorded."),
    ("order_logs", "log_creation_time", "DATETIME", "", "Event timestamp."),
    ("order_logs", "log_update_time", "DATETIME", "", "Last update time of the log row (always ≥ creation time)."),
    ("delivery_men", "id", "INTEGER", "PK", "Delivery man identifier (501–548)."),
    ("delivery_men", "name", "TEXT", "", "Delivery man name (synthetic code in the source data)."),
    ("delivery_men", "working_area", "TEXT", "", "Home working city (4 delivery men per city)."),
    ("delivery_men", "joining_date", "DATETIME", "", "Joining date; used for tenure in Q5."),
    ("customers", "id", "INTEGER", "PK", "Customer identifier (1001–1180)."),
    ("customers", "name", "TEXT", "", "Customer name — redacted in the public database."),
    ("customers", "address", "TEXT", "", "Registered address 'area, zone, city'. Only the city is retained in the public database."),
    ("v_orders", "aging_hours", "REAL", "derived", "(order_delivery_date − order_pickup_date) in hours."),
    ("v_orders", "route_type", "TEXT", "derived", "'Same City' if pickup_city = delivery_city, else 'Outside City'."),
    ("v_orders", "sla_hours", "INTEGER", "derived", "24 for Same City, 48 for Outside City."),
    ("v_orders", "sla_status", "TEXT", "derived", "'Breached' if aging_hours > sla_hours, 'Compliant' otherwise, 'Unknown' if a timestamp is missing."),
    ("v_orders", "closure_day", "DATE", "derived", "DATE(order_delivery_date) — date dimension for trends and filters."),
    ("v_orders", "customer_registered_city", "TEXT", "derived", "City token of the customer's registered address."),
    ("v_orders", "has_city_change", "INTEGER", "derived", "1 if the order has a City Change log event."),
    ("v_orders", "city_change_reason", "TEXT", "derived", "Reason parsed from the City Change log description."),
]

METRIC_DEFINITIONS = [
    ("Total Orders", "Count of closed consignments in scope.", "COUNT(order_id)"),
    ("Delivered Orders", "Orders whose final status is 'Delivery'.", "SUM(order_status = 'Delivery')"),
    ("Returned Orders", "Orders whose final status is 'Return'.", "SUM(order_status = 'Return')"),
    ("Lost Orders", "Orders whose final status is 'Lost'.", "SUM(order_status = 'Lost')"),
    ("Delivery Success Rate", "Delivered ÷ all closed orders × 100.", "100 × delivered / total"),
    ("Overall Return Rate", "Returned ÷ all closed orders × 100.", "100 × returned / total"),
    ("Daily Average Return Ratio", "Mean of each closure day's (returns ÷ orders closed that day); each day weighted equally.", "AVG(daily returned / daily total) × 100"),
    ("Aging Hours", "Hours from pickup to closure.", "(order_delivery_date − order_pickup_date) × 24"),
    ("SLA Threshold", "24h same city, 48h outside city.", "CASE pickup_city = delivery_city"),
    ("SLA Breached Orders", "Orders with aging hours strictly above their threshold.", "SUM(aging_hours > sla_hours)"),
    ("SLA Compliance Rate", "Compliant ÷ SLA-evaluable orders × 100.", "100 × compliant / evaluable"),
    ("Return Ratio (delivery man)", "Returned ÷ all orders assigned to the delivery man × 100.", "100 × returned / assigned"),
    ("Tenure Days", "Whole days from joining date to the max order_delivery_date (2026-04-21).", "julianday(ref) − julianday(joining)"),
    ("City Change Order", "Order with at least one 'City Change' log event; counted once.", "DISTINCT order_id"),
]

ASSUMPTIONS = [
    "All 700 orders are closed historical consignments; order_status is the final outcome. Observed values are 'Delivery', 'Return' and 'Lost' — 'Lost' is a third outcome and is kept in every denominator.",
    "order_delivery_date is the closure timestamp for every outcome: it equals the timestamp of the terminal log event (Delivery, Return or Lost) for 100% of orders. Aging hours = order_delivery_date − order_pickup_date.",
    "SLA is evaluated for all closed orders (time to closure). Breach = aging strictly greater than 24h (same city) or 48h (outside city). No order lies exactly on a boundary and no timestamp is missing, so there are no 'Unknown' SLA records.",
    "Same city vs outside city compares pickup_city with the final delivery_city. For City Change orders, delivery_city already holds the changed city (verified: the 'to' city of every City Change event equals orders.delivery_city).",
    "The daily return ratio buckets orders by closure day DATE(order_delivery_date); its average weights each day equally and is therefore different from the overall return rate.",
    "The dataset is historical. The as-of reference date is the maximum order_delivery_date (2026-04-21 05:16:38). It anchors Q2's 7-day window (2026-04-15 to 2026-04-21, inclusive) and Q5's tenure.",
    "A customer 'received' an order only when its final status is 'Delivery' (Q2, Q3).",
    "The registered city is the third comma-separated token of the address ('area, zone, city'); all 180 addresses are well-formed.",
    "City Change events are identified from order_logs.description (no dedicated event or reason column exists) and aggregated to one row per order.",
    "Dashboard date filters and daily trends use the closure day. Official SQL assessment answers always use their full documented scope and ignore dashboard filters.",
]

LIMITATIONS = [
    "The data covers about seven weeks (pickups 2026-03-01 to 2026-04-17); there is no prior period, so period-over-period changes are not shown.",
    "Several delivery men have small order counts (5–10), so their return ratios are volatile; counts are always shown with ratios.",
    "The data contains no reason codes for returns or lost parcels, so explanations for returns are hypotheses, not findings.",
    "Customer 1030 accounts for an unusually large share of deliveries in the final week (17 orders); repeat-customer metrics are sensitive to it.",
    "Correlation between City Change and SLA breach does not prove causation: re-routing adds transit distance, but other factors were not controlled.",
    "Customer names and address details are removed from the public database; analyses needing them must be re-run locally against the private database.",
]
