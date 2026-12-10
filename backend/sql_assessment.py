"""Task 1 — SQL assessment.

Each sql/qN_*.sql file holds one or more named statements separated by
`-- @query: <name>` markers. Only these predefined, read-only files are ever
executed; there is no endpoint that accepts arbitrary SQL.
Interpretations are generated from the live results, never hard-coded numbers.
"""
from __future__ import annotations

import re

from .config import SQL_DIR
from .database import get_connection

QUESTIONS = [
    {
        "id": "q1",
        "number": 1,
        "file": "q1_delivery_success_sla.sql",
        "title": "Delivery Success Rate and SLA Breach",
        "question": "Find the overall delivery success rate. Find the daily average return ratio. Calculate how many "
                    "orders breached SLA using the following rules: Same-city delivery SLA = 24 hours; Outside-city "
                    "delivery SLA = 48 hours.",
        "objective": "Establish the headline reliability metrics of the network: how often parcels reach customers, "
                     "how much volume comes back, and how often the delivery promise is broken.",
        "methodology": [
            "Delivery success rate = orders with final status 'Delivery' ÷ all closed orders × 100.",
            "Daily return ratio = returns closed that day ÷ all orders closed that day; the daily average is the "
            "simple mean across closure days (each day weighted equally).",
            "Overall return ratio (all returns ÷ all orders) is reported separately to show the difference.",
            "Aging hours = order_delivery_date − order_pickup_date. Breach when aging > 24h (same city) or > 48h "
            "(outside city).",
        ],
        "assumptions": [
            "order_status values in the data are 'Delivery', 'Return' and 'Lost'; Lost orders remain in every "
            "denominator because they are closed but not delivered.",
            "Daily bucketing uses the closure day DATE(order_delivery_date). order_delivery_date equals the timestamp "
            "of the terminal log event (Delivery/Return/Lost) for 100% of orders, so it is a closure timestamp for "
            "every outcome, not only for delivered parcels.",
            "SLA is evaluated for all 700 closed orders (time-to-closure). Returned and lost orders are included "
            "because the SLA promise applies to the consignment, and Q6 explicitly asks for sla_breached on returned "
            "orders. A delivered-only view is shown in the supporting breakdown.",
            "Route type uses the final delivery_city (after any City Change) versus pickup_city.",
            "No order has an aging exactly equal to 24h or 48h, so the boundary rule (strictly greater) does not "
            "change the count. No timestamps are missing, so no order is non-evaluable.",
        ],
    },
    {
        "id": "q2",
        "number": 2,
        "file": "q2_repeat_customers.sql",
        "title": "Multiple Deliveries to the Same Customer",
        "question": "Find the number of customers who received more than one order in the last 7 days. Return the "
                    "customer count. You may also include the customer list as a supporting table.",
        "objective": "Identify high-frequency recipients in the most recent week — candidates for consolidated "
                     "delivery runs and loyalty programmes.",
        "methodology": [
            "Reference date = DATE(MAX(order_delivery_date)) across all orders — the dataset's as-of date.",
            "Window = the 7 calendar days ending on the reference date, both ends inclusive.",
            "Count customers with more than one distinct delivered order closed inside the window.",
        ],
        "assumptions": [
            "'Received' means final status 'Delivery'; returned and lost parcels were not received.",
            "The data is historical, so 'last 7 days' is anchored to the dataset's latest closure date rather than "
            "today's calendar date. The same reference date is used for tenure in Q5.",
            "COUNT(DISTINCT order_id) prevents any double counting.",
        ],
    },
    {
        "id": "q3",
        "number": 3,
        "file": "q3_city_mismatch.sql",
        "title": "Registered City vs. Delivery City Mismatch",
        "question": "How many distinct customers have received at least one order in a delivery city that differs "
                    "from the city in their registered address? The customer address format is: area, zone, city.",
        "objective": "Measure how often parcels are delivered away from the customer's registered city — a signal of "
                     "stale address data, gifting, or address-change behaviour that affects routing.",
        "methodology": [
            "Registered city = text after the second comma of the address, trimmed.",
            "Compare LOWER(TRIM(delivery_city)) with LOWER(registered_city) for delivered orders.",
            "Count distinct customers with at least one mismatching delivered order.",
        ],
        "assumptions": [
            "'Received' means final status 'Delivery'.",
            "All 180 addresses follow 'area, zone, city' (exactly two commas); malformed addresses would be excluded "
            "and listed by the data-quality statement (0 rows).",
            "delivery_city is the final delivery city after any City Change.",
        ],
    },
    {
        "id": "q4",
        "number": 4,
        "file": "q4_top_delivery_men.sql",
        "title": "Top 3 Delivery Men per Delivery City",
        "question": "Find the top 3 performing delivery man in each delivery_city, along with their total delivered "
                    "order count.",
        "objective": "Recognise the strongest last-mile performers in every city and provide a benchmark for "
                     "coaching the rest of the fleet.",
        "methodology": [
            "Aggregate delivered orders per (delivery_city, delivery_man).",
            "ROW_NUMBER() OVER (PARTITION BY delivery_city ORDER BY delivered DESC, success rate DESC, id ASC).",
            "Keep ranks 1–3. DENSE_RANK on delivered count is shown so genuine ties remain visible.",
        ],
        "assumptions": [
            "Performance = count of successfully delivered orders, as stated in the question.",
            "Ties on delivered count are broken by success rate in that city, then by the lower delivery_man_id, "
            "so the output is deterministic with exactly three rows per city.",
        ],
    },
    {
        "id": "q5",
        "number": 5,
        "file": "q5_tenure_return_ratio.sql",
        "title": "Delivery Men with Tenure > 30 Days and Return Ratio > 20%",
        "question": "Find the delivery men whose joining tenure is more than 30 days and whose return ratio is above "
                    "20%. Tenure should be calculated relative to the maximum order_delivery_date in the dataset.",
        "objective": "Flag experienced riders whose return rates remain high — the population where coaching or "
                     "route review has the largest expected impact.",
        "methodology": [
            "Reference date = DATE(MAX(order_delivery_date)).",
            "tenure_days = whole days between DATE(joining_date) and the reference date.",
            "return_ratio = returned orders ÷ all assigned orders × 100.",
            "Filter tenure_days > 30 AND return_ratio > 20 (both strict).",
        ],
        "assumptions": [
            "The return-ratio denominator is every order assigned to the delivery man (Delivery + Return + Lost).",
            "Zero-order delivery men would have an undefined ratio and be excluded (none exist).",
            "Missing joining dates would produce NULL tenure and be excluded (none exist).",
        ],
    },
    {
        "id": "q6",
        "number": 6,
        "file": "q6_city_change.sql",
        "title": "City Change Cases from Order Logs",
        "question": "Identify all order IDs where City Change occurred in the order_logs table and return order_id, "
                    "city_change_reason, final_status, aging_hours, sla_breached. Also report how many of these City "
                    "Change orders were ultimately returned.",
        "objective": "Quantify the operational cost of mid-route delivery-city changes on returns and SLA.",
        "methodology": [
            "City Change = order_logs row whose description contains 'City Change' (logged as status 'Hold').",
            "Reason = text after 'Reason:' in the description.",
            "Aggregate by order_id (one row per order); join orders for final status, aging and SLA.",
        ],
        "assumptions": [
            "There is no dedicated event or reason column; the event and reason are parsed from the description text.",
            "Each order has exactly one City Change event in this data; if several existed, reasons would be "
            "concatenated chronologically with ' | ' and the order counted once.",
            "Reasons are kept verbatim, including the source value 'unknown'.",
            "aging_hours and sla_breached follow the Q1 rules using the final (changed) delivery_city.",
        ],
    },
]
QUESTION_INDEX = {q["id"]: q for q in QUESTIONS}

_MARKER = re.compile(r"^--\s*@query:\s*(\w+)\s*$", re.MULTILINE)


def read_sql(file: str) -> str:
    return (SQL_DIR / file).read_text(encoding="utf-8")


def split_queries(sql_text: str) -> list[tuple[str, str]]:
    """Return [(name, statement)] in file order."""
    parts = _MARKER.split(sql_text)
    out = []
    for i in range(1, len(parts), 2):
        stmt = parts[i + 1].strip()
        out.append((parts[i], stmt.rstrip().rstrip(";")))
    return out


def run_file(file: str, con=None) -> dict:
    con = con or get_connection()
    results = {}
    for name, stmt in split_queries(read_sql(file)):
        cur = con.execute(stmt)
        cols = [d[0] for d in cur.description]
        results[name] = {"columns": cols, "rows": [dict(zip(cols, r)) for r in cur.fetchall()]}
    return results


# ---------------------------------------------------------------- interpretations
def _pct(v):
    return f"{v:.2f}%"


def interpret(qid: str, res: dict) -> dict:
    """Headline answer + business interpretation derived from the actual result set."""
    m = res["main"]["rows"]
    if qid == "q1":
        r = m[0]
        by = res["sla_breach_by_outcome_and_route"]["rows"]
        deliv_breach = sum(x["sla_breached"] for x in by if x["order_status"] == "Delivery")
        same = [x for x in by if x["route_type"].startswith("Same")]
        out = [x for x in by if x["route_type"].startswith("Outside")]
        same_rate = 100 * sum(x["sla_breached"] for x in same) / max(1, sum(x["orders"] for x in same))
        out_rate = 100 * sum(x["sla_breached"] for x in out) / max(1, sum(x["orders"] for x in out))
        return {
            "answer": [
                {"label": "Overall delivery success rate", "value": _pct(r["delivery_success_rate_pct"])},
                {"label": "Daily average return ratio", "value": _pct(r["daily_avg_return_ratio_pct"])},
                {"label": "Orders that breached SLA", "value": f"{r['sla_breached_orders']:,}"},
            ],
            "insights": [
                f"{r['delivered_orders']:,} of {r['total_orders']:,} closed orders were delivered "
                f"({_pct(r['delivery_success_rate_pct'])}).",
                f"The daily average return ratio across {r['closure_days']} closure days is "
                f"{_pct(r['daily_avg_return_ratio_pct'])}, slightly above the overall return ratio of "
                f"{_pct(r['overall_return_ratio_pct'])}: low-volume days with high return shares pull the "
                f"equal-weighted daily mean upward." if r["daily_avg_return_ratio_pct"] > r["overall_return_ratio_pct"]
                else f"The daily average return ratio is {_pct(r['daily_avg_return_ratio_pct'])} versus an overall "
                     f"ratio of {_pct(r['overall_return_ratio_pct'])}.",
                f"{r['sla_breached_orders']:,} orders ({_pct(r['sla_breach_rate_pct'])}) exceeded their SLA; "
                f"{deliv_breach:,} of them were delivered orders, so breaches are not only a returns problem.",
                f"Same-city orders breach the 24h SLA at {same_rate:.1f}% versus {out_rate:.1f}% for outside-city "
                f"orders against 48h.",
            ],
        }
    if qid == "q2":
        r = m[0]
        lst = res["customer_list"]["rows"]
        mx = max((x["delivered_orders"] for x in lst), default=0)
        return {
            "answer": [
                {"label": "Customers with > 1 delivered order in last 7 days", "value": f"{r['customers_with_multiple_deliveries']:,}"},
                {"label": "Window (inclusive)", "value": f"{r['window_start']} → {r['window_end']}"},
            ],
            "insights": [
                f"{r['customers_with_multiple_deliveries']} customers received two or more parcels between "
                f"{r['window_start']} and {r['window_end']}; the most active received {mx} deliveries.",
                "These recipients are natural candidates for consolidated drops and proactive delivery-slot "
                "communication.",
            ],
        }
    if qid == "q3":
        r = m[0]
        det = res["mismatch_detail"]["rows"]
        return {
            "answer": [{"label": "Distinct customers with a delivery-city mismatch", "value": f"{r['mismatched_customers']:,}"}],
            "insights": [
                f"{r['mismatched_customers']} customers received at least one delivered order outside their registered "
                f"city, across {len(det)} customer–city combinations and "
                f"{sum(x['mismatched_deliveries'] for x in det)} delivered orders.",
                "Mismatches indicate registered addresses that no longer reflect where customers receive parcels; "
                "refreshing address data at booking would improve routing accuracy.",
            ],
        }
    if qid == "q4":
        cities = sorted({x["delivery_city"] for x in m})
        best = max(m, key=lambda x: x["total_delivered_orders"])
        ties = [x for x in m if x["dense_rank_by_count"] != x["city_rank"]]
        return {
            "answer": [
                {"label": "Cities ranked", "value": str(len(cities))},
                {"label": "Highest city-level delivered count",
                 "value": f"{best['delivery_man_name']} (#{best['delivery_man_id']}) — {best['total_delivered_orders']} in {best['delivery_city']}"},
            ],
            "insights": [
                f"The top city-level performer is {best['delivery_man_name']} with {best['total_delivered_orders']} "
                f"delivered orders in {best['delivery_city']}.",
                f"{len(ties)} leaderboard positions involve a tie on delivered count that was resolved by success rate "
                f"and then delivery_man_id." if ties else "No ties on delivered count occurred within the top 3.",
            ],
        }
    if qid == "q5":
        s = res["summary"]["rows"][0]
        worst = m[0] if m else None
        return {
            "answer": [{"label": "Delivery men flagged (tenure > 30 days and return ratio > 20%)",
                        "value": f"{s['flagged_delivery_men']} of {s['total_delivery_men']}"}],
            "insights": [
                f"{s['flagged_delivery_men']} of {s['total_delivery_men']} delivery men meet both conditions — the issue "
                f"is fleet-wide rather than isolated.",
                (f"The highest ratio is {worst['delivery_man_name']} (#{worst['delivery_man_id']}, {worst['working_area']}) "
                 f"at {_pct(worst['return_ratio'])} on {worst['total_orders']} orders; small denominators make some "
                 f"ratios volatile, so the returned-order count should be read alongside the ratio.") if worst else "",
            ],
        }
    if qid == "q6":
        s = res["summary"]["rows"][0]
        reasons = res["reason_distribution"]["rows"]
        top = reasons[0] if reasons else None
        hi = max(reasons, key=lambda x: x["return_rate_pct"]) if reasons else None
        return {
            "answer": [
                {"label": "Distinct City Change orders", "value": f"{s['city_change_orders']:,}"},
                {"label": "City Change orders ultimately returned", "value": f"{s['returned_city_change_orders']:,}"},
                {"label": "City Change return rate", "value": _pct(s["city_change_return_rate_pct"])},
                {"label": "City Change orders breaching SLA", "value": f"{s['sla_breached_orders']:,}"},
            ],
            "insights": [
                f"{s['city_change_orders']} orders had a City Change; {s['returned_city_change_orders']} were returned "
                f"({_pct(s['city_change_return_rate_pct'])}) and {s['sla_breached_orders']} breached SLA.",
                f"The most frequent reason is '{top['city_change_reason']}' ({top['orders']} orders); "
                f"'{hi['city_change_reason']}' has the highest return rate at {_pct(hi['return_rate_pct'])}." if top else "",
            ],
        }
    return {"answer": [], "insights": []}


def assessment_payload(qid: str, include_results: bool = True) -> dict:
    q = QUESTION_INDEX[qid]
    sql = read_sql(q["file"])
    payload = {**q, "sql": sql}
    if include_results:
        res = run_file(q["file"])
        payload["results"] = res
        payload.update(interpret(qid, res))
    return payload
