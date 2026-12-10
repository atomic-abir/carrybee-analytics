"""Dashboard analytics. Every number is computed by parameterized SQL over the
v_orders view (one row per order, so no join fan-out) using the active filters."""
from __future__ import annotations

import json

from .database import query, query_one, scalar
from .utils import Filters, memoize

AGG = """
    COUNT(*)                                   AS orders,
    COALESCE(SUM(order_status = 'Delivery'),0) AS delivered,
    COALESCE(SUM(order_status = 'Return'),0)   AS returned,
    COALESCE(SUM(order_status = 'Lost'),0)     AS lost,
    COALESCE(SUM(sla_status = 'Breached'),0)   AS breached,
    COALESCE(SUM(sla_status = 'Compliant'),0)  AS compliant,
    COALESCE(SUM(sla_status = 'Unknown'),0)    AS sla_unknown,
    ROUND(AVG(aging_hours), 2)                 AS avg_aging
"""


def _rate(n, d):
    return round(100.0 * n / d, 2) if d else None


def with_rates(r: dict) -> dict:
    r = dict(r)
    n = r.get("orders") or 0
    evaluable = (r.get("breached") or 0) + (r.get("compliant") or 0)
    r["success_rate"] = _rate(r.get("delivered", 0), n)
    r["return_rate"] = _rate(r.get("returned", 0), n)
    r["lost_rate"] = _rate(r.get("lost", 0), n)
    r["breach_rate"] = _rate(r.get("breached", 0), evaluable)
    r["compliance_rate"] = _rate(r.get("compliant", 0), evaluable)
    return r


def _q(sql: str, f: Filters, extra: str = "", params: list | None = None) -> list[dict]:
    where, p = f.where()
    if extra:
        where = (where + " AND " + extra) if where else "WHERE " + extra
    return query(sql.replace("{where}", where), p + (params or []))


# ---------------------------------------------------------------- domain / metadata
@memoize()
def domain() -> dict:
    cities = sorted({r["c"] for r in query("SELECT pickup_city AS c FROM orders UNION SELECT delivery_city FROM orders")})
    statuses = [r["order_status"] for r in query("SELECT order_status FROM orders GROUP BY 1 ORDER BY COUNT(*) DESC")]
    dms = query("SELECT id, name, working_area FROM delivery_men ORDER BY id")
    rng = query_one("SELECT MIN(DATE(order_delivery_date)) AS min_day, MAX(DATE(order_delivery_date)) AS max_day, "
                    "MIN(order_pickup_date) AS min_pickup, MAX(order_pickup_date) AS max_pickup, "
                    "MAX(order_delivery_date) AS as_of FROM orders")
    return {
        "cities": cities,
        "statuses": statuses,
        "delivery_men": dms,
        "delivery_man_ids": {d["id"] for d in dms},
        "working_areas": sorted({d["working_area"] for d in dms}),
        "date_range": rng,
    }


def filters_payload() -> dict:
    d = domain()
    return {
        "cities": d["cities"],
        "statuses": d["statuses"],
        "delivery_men": d["delivery_men"],
        "working_areas": d["working_areas"],
        "routes": ["Same City", "Outside City"],
        "sla_statuses": ["Compliant", "Breached", "Unknown"],
        "date_range": {"min": d["date_range"]["min_day"], "max": d["date_range"]["max_day"]},
        "date_basis": "Closure date (order_delivery_date)",
    }


@memoize()
def metadata() -> dict:
    d = domain()
    counts = {t: scalar(f"SELECT COUNT(*) FROM {t}") for t in ("orders", "order_logs", "delivery_men", "customers")}
    return {
        "project": "CarryBee Express — Operations Intelligence",
        "data_nature": "Historical closed consignments (not live operational data)",
        "as_of": d["date_range"]["as_of"],
        "closure_date_range": [d["date_range"]["min_day"], d["date_range"]["max_day"]],
        "pickup_date_range": [d["date_range"]["min_pickup"], d["date_range"]["max_pickup"]],
        "table_counts": counts,
        "sla_rules": {"same_city_hours": 24, "outside_city_hours": 48},
        "cities": d["cities"],
    }


# ---------------------------------------------------------------- overview
def _daily(f: Filters) -> list[dict]:
    return _q(f"SELECT closure_day AS day, {AGG} FROM v_orders {{where}} GROUP BY closure_day ORDER BY closure_day", f)


def _daily_avg_return_ratio(f: Filters):
    rows = _q("SELECT 100.0 * SUM(order_status = 'Return') / COUNT(*) AS r FROM v_orders {where} GROUP BY closure_day", f)
    return round(sum(r["r"] for r in rows) / len(rows), 2) if rows else None


def kpis(f: Filters) -> dict:
    base = with_rates(_q(f"SELECT {AGG}, COUNT(DISTINCT customer_id) AS customers, "
                         "COUNT(DISTINCT delivery_man_id) AS delivery_men, SUM(has_city_change) AS city_change_orders, "
                         "COUNT(DISTINCT closure_day) AS days FROM v_orders {where}", f)[0])
    base["daily_avg_return_ratio"] = _daily_avg_return_ratio(f)
    base["registered_customers"] = scalar("SELECT COUNT(*) FROM customers")
    base["registered_delivery_men"] = scalar("SELECT COUNT(*) FROM delivery_men")
    return base


def group_by(f: Filters, dim: str, extra: str = "", params: list | None = None) -> list[dict]:
    allowed = {"delivery_city", "pickup_city", "route_type", "order_status", "sla_status", "delivery_man_id",
               "city_change_reason", "closure_day", "working_area"}
    if dim not in allowed:
        raise ValueError("invalid dimension")
    rows = _q(f"SELECT {dim} AS key, {AGG} FROM v_orders {{where}} GROUP BY {dim} ORDER BY orders DESC", f, extra, params)
    return [with_rates(r) for r in rows]


def top_delivery_men(f: Filters, limit: int = 10) -> list[dict]:
    rows = _q(f"SELECT delivery_man_id, delivery_man_name, working_area, {AGG} FROM v_orders {{where}} "
              "GROUP BY delivery_man_id ORDER BY delivered DESC, delivery_man_id LIMIT ?", f, params=[limit])
    return [with_rates(r) for r in rows]


def overview(f: Filters) -> dict:
    k = kpis(f)
    by_city = group_by(f, "delivery_city")
    by_pickup = group_by(f, "pickup_city")
    routes = group_by(f, "route_type")
    return {
        "kpis": k,
        "daily": [with_rates(r) for r in _daily(f)],
        "status_mix": group_by(f, "order_status"),
        "sla_mix": group_by(f, "sla_status"),
        "by_delivery_city": by_city,
        "by_pickup_city": by_pickup,
        "routes": routes,
        "top_delivery_men": top_delivery_men(f, 10),
        "insights": build_insights(f, k, by_city, routes),
    }


def build_insights(f: Filters, k: dict, by_city: list[dict], routes: list[dict]) -> list[dict]:
    """Evidence-backed observations. Cities with fewer than 20 orders in scope are excluded from
    best/worst comparisons to avoid small-sample artefacts."""
    out = []
    if not k["orders"]:
        return out
    big = [c for c in by_city if c["orders"] >= 20]
    out.append({"type": "info", "title": "Delivery outcome",
                "text": f"{k['delivered']:,} of {k['orders']:,} orders were delivered ({k['success_rate']}%); "
                        f"{k['returned']:,} returned ({k['return_rate']}%) and {k['lost']:,} lost ({k['lost_rate']}%)."})
    if big:
        best = max(big, key=lambda c: c["success_rate"])
        worst = min(big, key=lambda c: c["success_rate"])
        out.append({"type": "success", "title": "Strongest delivery city",
                    "text": f"{best['key']} has the highest success rate at {best['success_rate']}% on {best['orders']} orders."})
        if worst["key"] != best["key"]:
            out.append({"type": "danger", "title": "Weakest delivery city",
                        "text": f"{worst['key']} has the lowest success rate at {worst['success_rate']}% "
                                f"({worst['returned']} returns, {worst['lost']} lost of {worst['orders']} orders)."})
        hb = max(big, key=lambda c: c["breach_rate"] or 0)
        out.append({"type": "warning", "title": "SLA pressure point",
                    "text": f"{hb['key']} breaches SLA on {hb['breach_rate']}% of orders "
                            f"({hb['breached']} of {hb['orders']}), versus {k['breach_rate']}% network-wide."})
    if len(routes) == 2:
        s = next(r for r in routes if r["key"] == "Same City")
        o = next(r for r in routes if r["key"] == "Outside City")
        out.append({"type": "info", "title": "Route type",
                    "text": f"Same-city orders: {s['success_rate']}% success, {s['breach_rate']}% SLA breach (24h). "
                            f"Outside-city: {o['success_rate']}% success, {o['breach_rate']}% breach (48h)."})
    cc = with_rates(_q(f"SELECT {AGG} FROM v_orders {{where}}", f, "has_city_change = 1")[0])
    nc = with_rates(_q(f"SELECT {AGG} FROM v_orders {{where}}", f, "has_city_change = 0")[0])
    if cc["orders"] and nc["orders"]:
        out.append({"type": "warning", "title": "City Change impact",
                    "text": f"Orders with a City Change breach SLA at {cc['breach_rate']}% versus {nc['breach_rate']}% "
                            f"without one, and average {cc['avg_aging']}h aging vs {nc['avg_aging']}h "
                            f"(association, not proven causation)."})
    return out


# ---------------------------------------------------------------- cities
def od_matrix(f: Filters) -> dict:
    rows = _q("SELECT pickup_city, delivery_city, COUNT(*) AS orders, "
              "ROUND(100.0 * SUM(order_status='Delivery') / COUNT(*), 2) AS success_rate, "
              "SUM(sla_status='Breached') AS breached FROM v_orders {where} GROUP BY 1, 2", f)
    return {"cities": domain()["cities"], "cells": rows}


def cities(f: Filters) -> dict:
    by_city = group_by(f, "delivery_city")
    big = [c for c in by_city if c["orders"] >= 20] or by_city
    ranked = sorted(big, key=lambda c: (c["success_rate"] or 0), reverse=True)
    return {
        "by_delivery_city": by_city,
        "by_pickup_city": group_by(f, "pickup_city"),
        "routes": group_by(f, "route_type"),
        "matrix": od_matrix(f),
        "top": ranked[:3],
        "bottom": ranked[-3:][::-1],
        "min_orders_for_ranking": 20 if any(c["orders"] >= 20 for c in by_city) else 0,
    }


def city_detail(f: Filters, city: str) -> dict:
    if city not in domain()["cities"]:
        return None
    extra, p = "delivery_city = ?", [city]
    summary = with_rates(_q(f"SELECT {AGG} FROM v_orders {{where}}", f, extra, p)[0])
    daily = _q(f"SELECT closure_day AS day, {AGG} FROM v_orders {{where}} GROUP BY closure_day ORDER BY closure_day", f, extra, p)
    return {
        "city": city,
        "summary": summary,
        "as_pickup": with_rates(_q(f"SELECT {AGG} FROM v_orders {{where}}", f, "pickup_city = ?", p)[0]),
        "status_mix": group_by(f, "order_status", extra, p),
        "sources": group_by(f, "pickup_city", extra, p),
        "routes": group_by(f, "route_type", extra, p),
        "daily": [with_rates(r) for r in daily],
        "delivery_men": [with_rates(r) for r in _q(
            f"SELECT delivery_man_id, delivery_man_name, {AGG} FROM v_orders {{where}} GROUP BY delivery_man_id "
            "ORDER BY delivered DESC, delivery_man_id", f, extra, p)],
    }


# ---------------------------------------------------------------- SLA
def sla(f: Filters) -> dict:
    k = kpis(f)
    hist = _q("SELECT CAST(aging_hours / 6 AS INTEGER) * 6 AS bin, "
              "SUM(sla_status='Compliant') AS compliant, SUM(sla_status='Breached') AS breached "
              "FROM v_orders {where} GROUP BY bin ORDER BY bin", f, "aging_hours IS NOT NULL")
    breached = _q("SELECT order_id, order_status, pickup_city, delivery_city, route_type, sla_hours, aging_hours, "
                  "ROUND(aging_hours - sla_hours, 2) AS hours_over, delivery_man_id, closure_day, has_city_change "
                  "FROM v_orders {where} ORDER BY hours_over DESC", f, "sla_status = 'Breached'")
    return {
        "kpis": k,
        "routes": group_by(f, "route_type"),
        "by_delivery_city": sorted(group_by(f, "delivery_city"), key=lambda r: r["breached"], reverse=True),
        "by_status": group_by(f, "order_status"),
        "daily": [with_rates(r) for r in _daily(f)],
        "aging_histogram": hist,
        "breached_orders": breached,
        "thresholds": {"Same City": 24, "Outside City": 48},
    }


# ---------------------------------------------------------------- delivery men
def delivery_men(f: Filters) -> dict:
    where, p = f.where("v")
    rows = query(f"""
        WITH ref AS (SELECT DATE(MAX(order_delivery_date)) AS ref_day FROM orders)
        SELECT dm.id AS delivery_man_id, dm.name AS delivery_man_name, dm.working_area,
               DATE(dm.joining_date) AS joining_date,
               CAST(julianday(ref.ref_day) - julianday(DATE(dm.joining_date)) AS INTEGER) AS tenure_days,
               COUNT(v.order_id) AS orders,
               COALESCE(SUM(v.order_status='Delivery'),0) AS delivered,
               COALESCE(SUM(v.order_status='Return'),0) AS returned,
               COALESCE(SUM(v.order_status='Lost'),0) AS lost,
               COALESCE(SUM(v.sla_status='Breached'),0) AS breached,
               COALESCE(SUM(v.sla_status='Compliant'),0) AS compliant,
               0 AS sla_unknown,
               ROUND(AVG(v.aging_hours),2) AS avg_aging,
               COUNT(DISTINCT v.delivery_city) AS cities_served
        FROM delivery_men dm
        CROSS JOIN ref
        LEFT JOIN (SELECT * FROM v_orders v {where}) v ON v.delivery_man_id = dm.id
        GROUP BY dm.id ORDER BY delivered DESC, dm.id""", p)
    rows = [with_rates(r) for r in rows]
    for r in rows:
        rr = r["return_rate"]
        if r["orders"] == 0:
            r["risk"] = "No orders"
        elif r["tenure_days"] > 30 and rr is not None and rr > 20:
            r["risk"] = "High" if rr > 30 else "Elevated"
        else:
            r["risk"] = "Normal"
    active = [r for r in rows if r["orders"]]
    top3 = _q("""
        SELECT * FROM (
            SELECT delivery_city, delivery_man_id, delivery_man_name,
                   SUM(order_status='Delivery') AS delivered, COUNT(*) AS orders,
                   ROW_NUMBER() OVER (PARTITION BY delivery_city ORDER BY SUM(order_status='Delivery') DESC,
                        1.0*SUM(order_status='Delivery')/COUNT(*) DESC, delivery_man_id) AS rnk
            FROM v_orders {where} GROUP BY delivery_city, delivery_man_id
        ) WHERE rnk <= 3 AND delivered > 0 ORDER BY delivery_city, rnk""", f)
    return {
        "summary": {
            "delivery_men": len(active),
            "registered": len(rows),
            "orders": sum(r["orders"] for r in rows),
            "delivered": sum(r["delivered"] for r in rows),
            "returned": sum(r["returned"] for r in rows),
            "success_rate": _rate(sum(r["delivered"] for r in rows), sum(r["orders"] for r in rows)),
            "return_rate": _rate(sum(r["returned"] for r in rows), sum(r["orders"] for r in rows)),
            "breach_rate": _rate(sum(r["breached"] for r in rows), sum(r["breached"] + r["compliant"] for r in rows)),
            "avg_tenure": round(sum(r["tenure_days"] for r in rows) / len(rows), 1) if rows else None,
            "high_risk": sum(r["risk"] in ("High", "Elevated") for r in rows),
        },
        "rows": rows,
        "top3_by_city": top3,
        "risk_rules": {"Elevated": "tenure > 30 days and return ratio > 20% (Q5 rule)",
                       "High": "tenure > 30 days and return ratio > 30%",
                       "Normal": "does not meet the Q5 rule"},
    }


# ---------------------------------------------------------------- customers
def customers(f: Filters) -> dict:
    where, p = f.where()
    per_cust = query(f"SELECT customer_id, customer_registered_city AS registered_city, COUNT(*) AS orders, "
                     f"SUM(order_status='Delivery') AS delivered, "
                     f"SUM(order_status='Delivery' AND delivery_city <> customer_registered_city) AS mismatched "
                     f"FROM v_orders {where} GROUP BY customer_id", p)
    reg = query("SELECT TRIM(SUBSTR(SUBSTR(address, INSTR(address, ',') + 1), "
                "INSTR(SUBSTR(address, INSTR(address, ',') + 1), ',') + 1)) AS city, COUNT(*) AS customers "
                "FROM customers GROUP BY city ORDER BY customers DESC")
    active_by_city = {}
    for c in per_cust:
        a = active_by_city.setdefault(c["registered_city"], {"active": 0, "delivered_customers": 0, "mismatched": 0})
        a["active"] += 1
        a["delivered_customers"] += 1 if c["delivered"] else 0
        a["mismatched"] += 1 if c["mismatched"] else 0
    for r in reg:
        r.update(active_by_city.get(r["city"], {"active": 0, "delivered_customers": 0, "mismatched": 0}))
    freq: dict = {}
    for c in per_cust:
        b = c["delivered"]
        label = "0" if b == 0 else "1" if b == 1 else "2" if b == 2 else "3–5" if b <= 5 else "6–10" if b <= 10 else "11+"
        freq[label] = freq.get(label, 0) + 1
    order = ["0", "1", "2", "3–5", "6–10", "11+"]
    top = sorted(per_cust, key=lambda c: (-c["delivered"], c["customer_id"]))[:15]
    return {
        "summary": {
            "registered": scalar("SELECT COUNT(*) FROM customers"),
            "with_orders": len(per_cust),
            "with_deliveries": sum(1 for c in per_cust if c["delivered"]),
            "repeat_customers": sum(1 for c in per_cust if c["orders"] > 1),
            "repeat_delivered": sum(1 for c in per_cust if c["delivered"] > 1),
            "mismatched": sum(1 for c in per_cust if c["mismatched"]),
            "avg_orders_per_customer": round(sum(c["orders"] for c in per_cust) / len(per_cust), 2) if per_cust else None,
        },
        "by_registered_city": reg,
        "frequency": [{"bucket": b, "customers": freq.get(b, 0)} for b in order],
        "top_customers": top,
    }


# ---------------------------------------------------------------- city change
def city_changes(f: Filters) -> dict:
    cc = with_rates(_q(f"SELECT {AGG} FROM v_orders {{where}}", f, "has_city_change = 1")[0])
    nc = with_rates(_q(f"SELECT {AGG} FROM v_orders {{where}}", f, "has_city_change = 0")[0])
    reasons = group_by(f, "city_change_reason", "has_city_change = 1")
    table = _q("SELECT order_id, city_change_reason, order_status AS final_status, aging_hours, "
               "CASE sla_status WHEN 'Breached' THEN 'Yes' WHEN 'Compliant' THEN 'No' ELSE 'Unknown' END AS sla_breached, "
               "pickup_city, original_delivery_city, delivery_city AS changed_delivery_city, route_type, sla_hours, "
               "closure_day FROM v_orders {where} ORDER BY order_id", f, "has_city_change = 1")
    flows = _q("SELECT original_delivery_city AS from_city, delivery_city AS to_city, COUNT(*) AS orders "
               "FROM v_orders {where} GROUP BY 1, 2 ORDER BY orders DESC LIMIT 15", f, "has_city_change = 1")
    return {
        "summary": cc,
        "comparison": nc,
        "reasons": reasons,
        "status_mix": group_by(f, "order_status", "has_city_change = 1"),
        "by_delivery_city": group_by(f, "delivery_city", "has_city_change = 1"),
        "flows": flows,
        "rows": table,
    }


# ---------------------------------------------------------------- orders explorer
SORTABLE = {"order_id", "order_status", "pickup_city", "delivery_city", "order_pickup_date", "order_delivery_date",
            "delivery_man_id", "aging_hours", "sla_hours", "sla_status", "route_type"}
ORDER_COLS = ("order_id, order_status, pickup_city, delivery_city, route_type, order_pickup_date, order_delivery_date, "
              "closure_day, delivery_man_id, delivery_man_name, aging_hours, sla_hours, sla_status, has_city_change")


def _search_clause(search: str | None) -> tuple[str, list]:
    if not search:
        return "", []
    s = search.strip()[:60]
    like = f"%{s}%"
    return ("(CAST(order_id AS TEXT) LIKE ? OR pickup_city LIKE ? OR delivery_city LIKE ? OR order_status LIKE ? "
            "OR CAST(delivery_man_id AS TEXT) LIKE ? OR delivery_man_name LIKE ?)", [like] * 6)


def orders(f: Filters, page: int, size: int, sort: str, direction: str, search: str | None) -> dict:
    if sort not in SORTABLE:
        sort = "order_id"
    direction = "DESC" if direction == "desc" else "ASC"
    extra, sp = _search_clause(search)
    total = _q("SELECT COUNT(*) AS n FROM v_orders {where}", f, extra, sp)[0]["n"]
    rows = _q(f"SELECT {ORDER_COLS} FROM v_orders {{where}} ORDER BY {sort} {direction}, order_id LIMIT ? OFFSET ?",
              f, extra, sp + [size, (page - 1) * size])
    return {"rows": rows, "total": total, "page": page, "page_size": size, "pages": max(1, -(-total // size))}


def orders_export(f: Filters, search: str | None, limit: int) -> list[dict]:
    extra, sp = _search_clause(search)
    return _q(f"SELECT {ORDER_COLS} FROM v_orders {{where}} ORDER BY order_id LIMIT ?", f, extra, sp + [limit])


def order_detail(order_id: int) -> dict | None:
    o = query_one("SELECT order_id, order_status, pickup_city, delivery_city, route_type, order_pickup_date, "
                  "order_delivery_date, delivery_man_id, delivery_man_name, working_area, aging_hours, sla_hours, "
                  "sla_status, has_city_change, city_change_reason, original_delivery_city "
                  "FROM v_orders WHERE order_id = ?", [order_id])
    if not o:
        return None
    o["timeline"] = query("SELECT current_status, description, city, log_creation_time FROM order_logs "
                          "WHERE order_id = ? ORDER BY log_creation_time, id", [order_id])
    return o


# ---------------------------------------------------------------- data quality
@memoize()
def data_quality() -> dict:
    from .metadata import ASSUMPTIONS, DATA_DICTIONARY, LIMITATIONS, METRIC_DEFINITIONS
    meta = {r["key"]: json.loads(r["json"]) for r in query("SELECT key, json FROM pipeline_meta")}
    return {
        "profile": meta.get("profile"),
        "cleaning_log": meta.get("cleaning_log"),
        "dictionary": [dict(zip(("table", "column", "type", "key", "description"), r)) for r in DATA_DICTIONARY],
        "metrics": [dict(zip(("metric", "definition", "formula"), r)) for r in METRIC_DEFINITIONS],
        "assumptions": ASSUMPTIONS,
        "limitations": LIMITATIONS,
    }
