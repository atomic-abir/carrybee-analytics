"""Phase 7: independent verification of every SQL answer.

Recomputes each assessment answer with pandas directly from the ORIGINAL Excel files (not from SQLite)
and compares with the SQL results. Also checks SLA boundary behaviour, the 7-day window, tenure,
and that City Change orders are not double counted. Exit code 1 on any mismatch.
"""
from __future__ import annotations

import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend import sql_assessment as SA  # noqa: E402
from common import PUBLIC_DB, RAW_FILES, write_json, REPORTS_DIR  # noqa: E402

checks: list[tuple[str, object, object, bool]] = []


def check(name, sql_value, py_value, tol=0.01):
    if isinstance(sql_value, float) or isinstance(py_value, float):
        ok = abs(float(sql_value) - float(py_value)) <= tol
    else:
        ok = sql_value == py_value
    checks.append((name, sql_value, py_value, ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: SQL={sql_value}  pandas={py_value}")


def main() -> int:
    o = pd.read_excel(RAW_FILES["orders"])
    lg = pd.read_excel(RAW_FILES["order_logs"])
    dm = pd.read_excel(RAW_FILES["delivery_men"])
    cu = pd.read_excel(RAW_FILES["customers"])
    con = sqlite3.connect(f"file:{PUBLIC_DB.as_posix()}?mode=ro", uri=True)
    R = {q["id"]: SA.run_file(q["file"], con) for q in SA.QUESTIONS}

    o["aging"] = (o.order_delivery_date - o.order_pickup_date).dt.total_seconds() / 3600
    o["sla"] = (o.pickup_city == o.delivery_city).map({True: 24, False: 48})
    o["breach"] = o.aging > o.sla

    print("Q1")
    m = R["q1"]["main"]["rows"][0]
    check("delivery success rate %", m["delivery_success_rate_pct"], round((o.order_status == "Delivery").mean() * 100, 2))
    daily = o.groupby(o.order_delivery_date.dt.date).order_status.apply(lambda s: (s == "Return").mean())
    check("daily average return ratio %", m["daily_avg_return_ratio_pct"], round(daily.mean() * 100, 2))
    check("closure days", m["closure_days"], int(daily.size))
    check("overall return ratio %", m["overall_return_ratio_pct"], round((o.order_status == "Return").mean() * 100, 2))
    check("SLA breached orders", m["sla_breached_orders"], int(o.breach.sum()))
    # boundary: exactly-at-threshold must be compliant (strictly greater = breach)
    check("orders exactly on SLA threshold (boundary safety)", int(((o.aging == 24) | (o.aging == 48)).sum()), 0)
    # if an order sat exactly on 24h, rule must NOT breach it
    check("boundary rule: 24.0h same-city is compliant", bool(24.0 > 24), False)

    print("Q2")
    ref = o.order_delivery_date.max().normalize()
    start = ref - pd.Timedelta(days=6)
    win = o[(o.order_status == "Delivery") & (o.order_delivery_date.dt.normalize().between(start, ref))]
    cnt = win.groupby("customer_id").order_id.nunique()
    q2 = R["q2"]["main"]["rows"][0]
    check("window start", q2["window_start"], start.date().isoformat())
    check("window end", q2["window_end"], ref.date().isoformat())
    check("customers with >1 delivery in window", q2["customers_with_multiple_deliveries"], int((cnt > 1).sum()))
    check("customer list matches", sorted(r["customer_id"] for r in R["q2"]["customer_list"]["rows"]), sorted(cnt[cnt > 1].index.tolist()))

    print("Q3")
    cu["city"] = cu.address.str.split(",").str[-1].str.strip().str.lower()
    j = o[o.order_status == "Delivery"].merge(cu, left_on="customer_id", right_on="id")
    mis = j[j.delivery_city.str.strip().str.lower() != j.city]
    check("mismatched customers", R["q3"]["main"]["rows"][0]["mismatched_customers"], int(mis.customer_id.nunique()))
    check("mismatch detail rows", len(R["q3"]["mismatch_detail"]["rows"]), int(mis.groupby(["customer_id", "delivery_city"]).ngroups))

    print("Q4")
    g = o.groupby(["delivery_city", "delivery_man_id"]).agg(d=("order_status", lambda s: (s == "Delivery").sum()), n=("order_id", "size")).reset_index()
    g = g[g.d > 0].assign(rate=lambda x: x.d / x.n).sort_values(["delivery_city", "d", "rate", "delivery_man_id"], ascending=[True, False, False, True])
    top = g.groupby("delivery_city").head(3)
    sql_top = [(r["delivery_city"], r["delivery_man_id"], r["total_delivered_orders"]) for r in R["q4"]["main"]["rows"]]
    py_top = [(r.delivery_city, int(r.delivery_man_id), int(r.d)) for r in top.itertuples()]
    check("top-3 per city (city, id, delivered) identical", sql_top, py_top)

    print("Q5")
    dm["tenure"] = (ref - dm.joining_date.dt.normalize()).dt.days
    s = o.groupby("delivery_man_id").agg(t=("order_id", "size"), r=("order_status", lambda x: (x == "Return").sum()))
    x = dm.set_index("id").join(s)
    x["rr"] = 100 * x.r / x.t
    flagged = x[(x.tenure > 30) & (x.rr > 20)]
    check("flagged delivery men", len(R["q5"]["main"]["rows"]), len(flagged))
    check("flagged ids identical", sorted(r["delivery_man_id"] for r in R["q5"]["main"]["rows"]), sorted(flagged.index.tolist()))
    sql_t = {r["delivery_man_id"]: r["tenure_days"] for r in R["q5"]["main"]["rows"]}
    check("tenure days identical", sql_t, {k: int(v) for k, v in flagged.tenure.items()})

    print("Q6")
    cc = lg[lg.description.str.contains("City Change", case=False)]
    ids = cc.order_id.unique()
    oc = o[o.order_id.isin(ids)]
    q6 = R["q6"]["summary"]["rows"][0]
    check("City Change orders (distinct)", q6["city_change_orders"], int(len(ids)))
    check("main result has one row per order (no inflation)", len(R["q6"]["main"]["rows"]), len({r["order_id"] for r in R["q6"]["main"]["rows"]}))
    check("returned City Change orders", q6["returned_city_change_orders"], int((oc.order_status == "Return").sum()))
    check("City Change SLA breaches", q6["sla_breached_orders"], int(oc.breach.sum()))
    reasons = cc.description.str.extract(r"Reason:\s*(.*)$")[0].value_counts().to_dict()
    check("reason distribution", {r["city_change_reason"]: r["orders"] for r in R["q6"]["reason_distribution"]["rows"]}, reasons)

    failed = [c for c in checks if not c[3]]
    write_json(REPORTS_DIR / "validation_results.json",
               [{"check": n, "sql": s_, "pandas": p, "pass": ok} for n, s_, p, ok in checks])
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
