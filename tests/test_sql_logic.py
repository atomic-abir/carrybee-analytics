"""Edge-case tests of the SQL logic on a tiny hand-built fixture database (schema.sql + synthetic rows).
These rows exist only inside the test; they never reach the dashboard."""
import sqlite3
from pathlib import Path

import pytest

from backend import sql_assessment as SA

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def con():
    c = sqlite3.connect(":memory:")
    c.executescript((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
    c.executemany("INSERT INTO customers VALUES (?,?,?)", [(1, "a", "x, y, Dhaka"), (2, "b", "x, y, Sylhet")])
    c.executemany("INSERT INTO delivery_men VALUES (?,?,?,?)", [(10, "m1", "Dhaka", "2026-01-01 09:00:00"),
                                                              (11, "m2", "Dhaka", "2026-03-25 09:00:00")])
    orders = [
        # id, status, cust, dm, pickup, delivery, pickup_ts, delivery_ts
        (1, "Delivery", 1, 10, "Dhaka", "Dhaka", "2026-04-01 00:00:00", "2026-04-02 00:00:00"),   # exactly 24h same city -> compliant
        (2, "Delivery", 1, 10, "Dhaka", "Dhaka", "2026-04-01 00:00:00", "2026-04-02 00:00:01"),   # 24h + 1s -> breach
        (3, "Return", 2, 10, "Dhaka", "Sylhet", "2026-04-01 00:00:00", "2026-04-03 00:00:00"),    # exactly 48h outside -> compliant
        (4, "Delivery", 2, 11, "Dhaka", "Sylhet", "2026-04-20 00:00:00", "2026-04-24 00:00:00"),  # 96h -> breach; ref date 04-24
        (5, "Delivery", 2, 11, "Dhaka", "Sylhet", "2026-04-17 00:00:00", "2026-04-18 00:00:00"),  # day 04-18 = ref-6 -> inside window
        (6, "Delivery", 1, 11, "Dhaka", "Dhaka", "2026-04-16 00:00:00", "2026-04-17 10:00:00"),   # 04-17 = ref-7 -> outside window
        (7, "Lost", 1, 10, "Dhaka", "Sylhet", "2026-04-05 00:00:00", "2026-04-06 00:00:00"),
    ]
    c.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)", orders)
    logs = [
        (1, 3, "Hold", "On hold - City Change processed. Delivery City: Dhaka -> Sylhet. Reason: border area", "Dhaka", "2026-04-01 10:00:00", "2026-04-01 10:05:00"),
        (2, 3, "Hold", "On hold - City Change processed. Delivery City: Feni -> Sylhet. Reason: unknown", "Feni", "2026-04-02 10:00:00", "2026-04-02 10:05:00"),
        (3, 1, "Hold", "On hold - Customer Unreachable", "Dhaka", "2026-04-01 12:00:00", "2026-04-01 12:05:00"),
    ]
    c.executemany("INSERT INTO order_logs VALUES (?,?,?,?,?,?,?)", logs)
    yield c
    c.close()


def test_sla_boundary_strictly_greater(con):
    r = SA.run_file("q1_delivery_success_sla.sql", con)["main"]["rows"][0]
    # breaches: order 2 (24h+1s), order 4 (96h outside) and order 6 (34h same city);
    # order 1 (exactly 24h same city) and order 3 (exactly 48h outside) are compliant
    assert r["sla_breached_orders"] == 3
    assert r["total_orders"] == 7
    assert r["delivery_success_rate_pct"] == round(100 * 5 / 7, 2)


def test_daily_average_differs_from_overall(con):
    r = SA.run_file("q1_delivery_success_sla.sql", con)["main"]["rows"][0]
    assert r["overall_return_ratio_pct"] == round(100 / 7, 2)
    # closure days: 04-02 (2 orders), 04-03 (1 return), 04-06, 04-17, 04-18, 04-24 -> 6 days; one day at 100%
    assert r["closure_days"] == 6
    assert r["daily_avg_return_ratio_pct"] == round(100 * (1 / 6), 2)


def test_seven_day_window_boundaries(con):
    res = SA.run_file("q2_repeat_customers.sql", con)
    m = res["main"]["rows"][0]
    assert (m["window_start"], m["window_end"]) == ("2026-04-18", "2026-04-24")
    # customer 2 has orders 4 and 5 inside the window; customer 1's order 6 is one day outside
    assert m["customers_with_multiple_deliveries"] == 1
    assert res["customer_list"]["rows"][0]["customer_id"] == 2


def test_city_mismatch_uses_delivered_only(con):
    r = SA.run_file("q3_city_mismatch.sql", con)
    # customer 1 (Dhaka) delivered only in Dhaka; lost order 7 to Sylhet ignored. customer 2 (Sylhet) all Sylhet.
    assert r["main"]["rows"][0]["mismatched_customers"] == 0


def test_tenure_and_return_ratio(con):
    r = SA.run_file("q5_tenure_return_ratio.sql", con)["main"]["rows"]
    # m1: joined 01-01, ref 04-24 -> 113 days; 4 orders, 1 return = 25% -> flagged
    # m2: joined 03-25 -> 30 days (not > 30) -> excluded even though 0 returns anyway
    assert [x["delivery_man_id"] for x in r] == [10]
    assert r[0]["tenure_days"] == 113 and r[0]["return_ratio"] == 25.0


def test_city_change_not_double_counted(con):
    res = SA.run_file("q6_city_change.sql", con)
    rows = res["main"]["rows"]
    assert len(rows) == 1  # order 3 has two City Change events -> one row
    assert rows[0]["city_change_reason"] == "border area | unknown"  # chronological concatenation
    assert rows[0]["final_status"] == "Return" and rows[0]["sla_breached"] == "No"
    s = res["summary"]["rows"][0]
    assert s["city_change_orders"] == 1 and s["returned_city_change_orders"] == 1


def test_top3_tie_breaking_is_deterministic(con):
    rows = SA.run_file("q4_top_delivery_men.sql", con)["main"]["rows"]
    sylhet = [r for r in rows if r["delivery_city"] == "Sylhet"]
    # Sylhet: m2 has 2 delivered (orders 4,5); m1 has 0 delivered there -> excluded
    assert [(r["delivery_man_id"], r["total_delivered_orders"]) for r in sylhet] == [(11, 2)]


def test_v_orders_one_row_per_order(con):
    n, d = con.execute("SELECT COUNT(*), COUNT(DISTINCT order_id) FROM v_orders").fetchone()
    assert n == d == 7


def test_exact_boundary_at_irregular_timestamps(con):
    """julianday() is floating point; the breach rule uses integer seconds so exactly 24h/48h never breaches."""
    con.execute("DELETE FROM order_logs"); con.execute("DELETE FROM orders")
    rows = [(100 + i, "Delivery", 1, 10, "Dhaka", "Dhaka", f"2026-03-{d:02d} {h:02d}:{m:02d}:{s:02d}", f"2026-03-{d+1:02d} {h:02d}:{m:02d}:{s:02d}")
            for i, (d, h, m, s) in enumerate([(3, 8, 43, 2), (14, 23, 59, 59), (7, 13, 37, 17), (21, 1, 2, 3), (9, 17, 51, 9)])]
    con.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)", rows)
    assert SA.run_file("q1_delivery_success_sla.sql", con)["main"]["rows"][0]["sla_breached_orders"] == 0
    assert con.execute("SELECT SUM(sla_status = 'Breached') FROM v_orders").fetchone()[0] == 0
