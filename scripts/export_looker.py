"""Phase 17: Looker Studio-ready analytical CSVs (from the sanitized DB).

Output: looker_studio/data/*.csv. Upload them to Google Sheets (or directly as file sources) and
follow looker_studio/LOOKER_STUDIO_GUIDE.md.
"""
from __future__ import annotations

import csv
import sqlite3

from common import LOOKER_DIR, PUBLIC_DB

QUERIES = {
    "orders_enriched": """
        SELECT order_id, order_status,
               CASE order_status WHEN 'Delivery' THEN 'Delivered' WHEN 'Return' THEN 'Returned' ELSE 'Lost' END AS outcome,
               customer_id, customer_registered_city, delivery_man_id, delivery_man_name, working_area,
               pickup_city, delivery_city, route_type, order_pickup_date, order_delivery_date,
               pickup_day, closure_day, aging_hours, sla_hours, sla_status,
               CASE WHEN sla_status = 'Breached' THEN 1 ELSE 0 END AS is_breached,
               CASE WHEN order_status = 'Delivery' THEN 1 ELSE 0 END AS is_delivered,
               CASE WHEN order_status = 'Return' THEN 1 ELSE 0 END AS is_returned,
               CASE WHEN order_status = 'Lost' THEN 1 ELSE 0 END AS is_lost,
               has_city_change, COALESCE(city_change_reason, '') AS city_change_reason,
               COALESCE(original_delivery_city, '') AS original_delivery_city
        FROM v_orders ORDER BY order_id""",
    "delivery_men": "SELECT * FROM v_delivery_man_performance ORDER BY delivery_man_id",
    "daily_summary": """
        SELECT closure_day, COUNT(*) AS orders, SUM(order_status='Delivery') AS delivered,
               SUM(order_status='Return') AS returned, SUM(order_status='Lost') AS lost,
               SUM(sla_status='Breached') AS breached,
               ROUND(1.0 * SUM(order_status='Return') / COUNT(*), 4) AS daily_return_ratio
        FROM v_orders GROUP BY closure_day ORDER BY closure_day""",
    "city_summary": """
        SELECT delivery_city, COUNT(*) AS orders, SUM(order_status='Delivery') AS delivered,
               SUM(order_status='Return') AS returned, SUM(order_status='Lost') AS lost,
               SUM(sla_status='Breached') AS breached, ROUND(AVG(aging_hours), 2) AS avg_aging_hours
        FROM v_orders GROUP BY delivery_city ORDER BY orders DESC""",
    "city_changes": """
        SELECT order_id, city_change_reason, order_status AS final_status, aging_hours,
               CASE WHEN sla_status='Breached' THEN 'Yes' ELSE 'No' END AS sla_breached,
               pickup_city, original_delivery_city, delivery_city AS changed_delivery_city
        FROM v_orders WHERE has_city_change = 1 ORDER BY order_id""",
}


def main():
    out = LOOKER_DIR / "data"
    out.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(f"file:{PUBLIC_DB.as_posix()}?mode=ro", uri=True)
    for name, sql in QUERIES.items():
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        with (out / f"{name}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            w.writerows(rows)
        print(f"  looker_studio/data/{name}.csv  ({len(rows)} rows)")
    con.close()


if __name__ == "__main__":
    main()
