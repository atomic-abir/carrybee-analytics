"""Phase 2-3: exploratory profiling of the four raw Excel files.

Reads the original workbooks read-only and writes a machine-readable profile to
data/processed/data_profile_raw.json. Nothing in data/raw is modified.
"""
from __future__ import annotations

import re

import pandas as pd

from common import PROCESSED_DIR, RAW_FILES, write_json

CITY_CHANGE_RE = re.compile(r"Delivery City:\s*(.+?)\s*->\s*(.+?)\.\s*Reason:\s*(.*)$")


def load_raw() -> dict[str, pd.DataFrame]:
    return {name: pd.read_excel(path, sheet_name=0) for name, path in RAW_FILES.items()}


def profile_frame(name: str, df: pd.DataFrame) -> dict:
    cols = []
    for col in df.columns:
        s = df[col]
        info = {
            "column": col,
            "dtype": str(s.dtype),
            "non_null": int(s.notna().sum()),
            "nulls": int(s.isna().sum()),
            "unique": int(s.nunique(dropna=True)),
        }
        if pd.api.types.is_datetime64_any_dtype(s):
            info["min"] = str(s.min())
            info["max"] = str(s.max())
        elif pd.api.types.is_numeric_dtype(s):
            info["min"] = float(s.min())
            info["max"] = float(s.max())
        else:
            stripped = s.astype(str)
            info["leading_trailing_whitespace"] = int((stripped != stripped.str.strip()).sum())
            info["blank_strings"] = int((stripped.str.strip() == "").sum())
            info["sample_values"] = [str(v) for v in s.dropna().unique()[:5]]
        cols.append(info)
    return {
        "table": name,
        "rows": int(len(df)),
        "columns": int(df.shape[1]),
        "duplicate_rows": int(df.duplicated().sum()),
        "column_profile": cols,
    }


def main() -> dict:
    raw = load_raw()
    orders, logs, dmen, cust = raw["orders"], raw["order_logs"], raw["delivery_men"], raw["customers"]

    profile = {"tables": {n: profile_frame(n, df) for n, df in raw.items()}}

    # Keys and referential integrity
    profile["keys"] = {
        "orders.order_id_unique": bool(orders["order_id"].is_unique),
        "order_logs.id_unique": bool(logs["id"].is_unique),
        "delivery_men.id_unique": bool(dmen["id"].is_unique),
        "customers.id_unique": bool(cust["id"].is_unique),
        "orders.customer_id_unmatched": int((~orders["customer_id"].isin(cust["id"])).sum()),
        "orders.delivery_man_id_unmatched": int((~orders["delivery_man_id"].isin(dmen["id"])).sum()),
        "order_logs.order_id_unmatched": int((~logs["order_id"].isin(orders["order_id"])).sum()),
        "orders_without_logs": int((~orders["order_id"].isin(logs["order_id"])).sum()),
        "customers_without_orders": int((~cust["id"].isin(orders["customer_id"])).sum()),
        "delivery_men_without_orders": int((~dmen["id"].isin(orders["delivery_man_id"])).sum()),
    }

    # Categorical domains
    profile["domains"] = {
        "order_status": orders["order_status"].value_counts().to_dict(),
        "pickup_city": orders["pickup_city"].value_counts().to_dict(),
        "delivery_city": orders["delivery_city"].value_counts().to_dict(),
        "log_current_status": logs["current_status"].value_counts().to_dict(),
        "log_city": logs["city"].value_counts().to_dict(),
        "working_area": dmen["working_area"].value_counts().to_dict(),
        "customer_address_comma_count": cust["address"].str.count(",").value_counts().to_dict(),
        "customer_registered_city": cust["address"].str.split(",").str[-1].str.strip().value_counts().to_dict(),
    }

    # Timestamp checks
    aging = (orders["order_delivery_date"] - orders["order_pickup_date"]).dt.total_seconds() / 3600
    picked = logs[logs["current_status"] == "Picked"].set_index("order_id")["log_creation_time"]
    terminal = logs[logs["current_status"].isin(["Delivery", "Return", "Lost"])]
    term_idx = terminal.set_index("order_id")
    o_idx = orders.set_index("order_id")
    seq_ok = logs.sort_values("id").groupby("order_id")["log_creation_time"].apply(lambda s: s.is_monotonic_increasing)
    profile["timestamps"] = {
        "order_pickup_date_range": [str(orders["order_pickup_date"].min()), str(orders["order_pickup_date"].max())],
        "order_delivery_date_range": [str(orders["order_delivery_date"].min()), str(orders["order_delivery_date"].max())],
        "log_creation_time_range": [str(logs["log_creation_time"].min()), str(logs["log_creation_time"].max())],
        "joining_date_range": [str(dmen["joining_date"].min()), str(dmen["joining_date"].max())],
        "aging_hours_min": round(float(aging.min()), 2),
        "aging_hours_max": round(float(aging.max()), 2),
        "aging_hours_mean": round(float(aging.mean()), 2),
        "negative_aging_rows": int((aging < 0).sum()),
        "aging_exactly_on_sla_boundary": int(((aging == 24) | (aging == 48)).sum()),
        "picked_log_equals_order_pickup_date_pct": round(float((picked == o_idx["order_pickup_date"]).mean() * 100), 2),
        "terminal_events_per_order": term_idx.groupby(level=0).size().value_counts().to_dict(),
        "terminal_log_equals_order_delivery_date_pct": round(
            float((term_idx["log_creation_time"] == o_idx["order_delivery_date"]).mean() * 100), 2),
        "terminal_log_status_equals_order_status_pct": round(
            float((term_idx["current_status"] == o_idx["order_status"]).mean() * 100), 2),
        "log_update_before_creation": int((logs["log_update_time"] < logs["log_creation_time"]).sum()),
        "orders_with_chronological_logs_pct": round(float(seq_ok.mean() * 100), 2),
    }

    # City Change events
    cc = logs[logs["description"].str.contains("City Change", case=False, na=False)].copy()
    parsed = cc["description"].str.extract(CITY_CHANGE_RE)
    cc["from_city"], cc["to_city"], cc["reason"] = parsed[0], parsed[1], parsed[2]
    final_city = o_idx.loc[cc["order_id"], "delivery_city"].values
    profile["city_change"] = {
        "events": int(len(cc)),
        "distinct_orders": int(cc["order_id"].nunique()),
        "events_per_order": cc.groupby("order_id").size().value_counts().to_dict(),
        "status_of_event_rows": cc["current_status"].value_counts().to_dict(),
        "unparseable_descriptions": int(parsed[0].isna().sum()),
        "reasons": cc["reason"].value_counts().to_dict(),
        "to_city_equals_orders_delivery_city_pct": round(float((cc["to_city"].values == final_city).mean() * 100), 2),
        "hold_description_patterns": logs.loc[logs["current_status"] == "Hold", "description"]
        .str.replace(r"Delivery City: .*?\.", "Delivery City: <from> -> <to>.", regex=True)
        .value_counts().to_dict(),
    }

    write_json(PROCESSED_DIR / "data_profile_raw.json", profile)
    print(f"Profile written for {len(raw)} tables -> data/processed/data_profile_raw.json")
    for n, t in profile["tables"].items():
        print(f"  {n:13s} rows={t['rows']:5d} cols={t['columns']} dup_rows={t['duplicate_rows']}")
    print("  keys:", profile["keys"])
    return profile


if __name__ == "__main__":
    main()
