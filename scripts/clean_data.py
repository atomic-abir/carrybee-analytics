"""Phase 4: reproducible cleaning and validation.

Input : data/raw/*.xlsx  (read-only, never modified)
Output: data/processed/{orders,order_logs,delivery_men,customers}.csv
        data/processed/cleaning_log.json  (before/after statistics + every decision)

Cleaning rules (applied identically to every run):
  1. Trim leading/trailing whitespace in all text columns; collapse inner runs of spaces.
  2. Normalise city names to a canonical title-case spelling (case/whitespace-insensitive match).
  3. Parse all timestamps; rows with unparseable timestamps are kept but flagged (never silently dropped).
  4. Drop exact duplicate rows only (a duplicated full row carries no extra information).
  5. Drop a duplicated primary key only if the duplicate rows are identical; otherwise keep and flag.
  6. Verify foreign keys; unmatched keys are reported, not deleted.
  No valid record is removed.
"""
from __future__ import annotations

import pandas as pd

from common import PROCESSED_DIR, write_json
from inspect_data import load_raw

TEXT_COLS = {
    "orders": ["order_status", "pickup_city", "delivery_city"],
    "order_logs": ["current_status", "description", "city"],
    "delivery_men": ["name", "working_area"],
    "customers": ["name", "address"],
}
DATE_COLS = {
    "orders": ["order_pickup_date", "order_delivery_date"],
    "order_logs": ["log_creation_time", "log_update_time"],
    "delivery_men": ["joining_date"],
    "customers": [],
}
CITY_COLS = {
    "orders": ["pickup_city", "delivery_city"],
    "order_logs": ["city"],
    "delivery_men": ["working_area"],
}
PRIMARY_KEYS = {"orders": "order_id", "order_logs": "id", "delivery_men": "id", "customers": "id"}


def norm_text(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)


def canonical_city(name):
    if name is None or pd.isna(name):
        return name
    return " ".join(w.capitalize() for w in str(name).strip().split())


def main():
    raw = load_raw()
    log = {"rules": __doc__.split("Cleaning rules")[1].strip(), "tables": {}}
    cleaned = {}

    for name, df in raw.items():
        before = {"rows": int(len(df)), "nulls": int(df.isna().sum().sum()), "duplicate_rows": int(df.duplicated().sum())}
        out = df.copy()
        changes = {}

        for col in TEXT_COLS[name]:
            new = norm_text(out[col])
            changes[f"whitespace_trimmed:{col}"] = int((new != out[col].astype("string")).fillna(False).sum())
            out[col] = new

        for col in CITY_COLS.get(name, []):
            new = out[col].map(canonical_city)
            changes[f"city_case_normalised:{col}"] = int((new != out[col]).fillna(False).sum())
            out[col] = new

        if name == "customers":
            # Address format is "area, zone, city": normalise spacing after commas and the city token.
            parts = out["address"].str.split(",")
            out["address"] = parts.map(lambda p: ", ".join(x.strip() for x in p) if isinstance(p, list) else p)
            changes["malformed_addresses(!=3 parts)"] = int((parts.str.len() != 3).sum())

        for col in DATE_COLS[name]:
            parsed = pd.to_datetime(out[col], errors="coerce")
            changes[f"invalid_timestamps:{col}"] = int(parsed.isna().sum() - out[col].isna().sum())
            out[col] = parsed

        dup_rows = int(out.duplicated().sum())
        out = out.drop_duplicates()
        changes["exact_duplicates_removed"] = dup_rows
        pk = PRIMARY_KEYS[name]
        changes["conflicting_duplicate_keys_flagged"] = int(out[pk].duplicated().sum())

        after = {"rows": int(len(out)), "nulls": int(out.isna().sum().sum()), "duplicate_rows": int(out.duplicated().sum())}
        log["tables"][name] = {"before": before, "after": after, "changes": changes}
        cleaned[name] = out

    o, c, d, l = cleaned["orders"], cleaned["customers"], cleaned["delivery_men"], cleaned["order_logs"]
    log["foreign_keys"] = {
        "orders.customer_id -> customers.id unmatched": int((~o["customer_id"].isin(c["id"])).sum()),
        "orders.delivery_man_id -> delivery_men.id unmatched": int((~o["delivery_man_id"].isin(d["id"])).sum()),
        "order_logs.order_id -> orders.order_id unmatched": int((~l["order_id"].isin(o["order_id"])).sum()),
    }
    log["invalid_business_rows"] = {
        "delivery_before_pickup": int((o["order_delivery_date"] < o["order_pickup_date"]).sum()),
        "unknown_order_status": int((~o["order_status"].isin(["Delivery", "Return", "Lost"])).sum()),
    }

    for name, df in cleaned.items():
        out = df.copy()
        for col in DATE_COLS[name]:
            out[col] = out[col].dt.strftime("%Y-%m-%d %H:%M:%S")
        out.to_csv(PROCESSED_DIR / f"{name}.csv", index=False)

    write_json(PROCESSED_DIR / "cleaning_log.json", log)
    print("Cleaned CSVs written to data/processed/")
    for n, t in log["tables"].items():
        print(f"  {n:13s} {t['before']['rows']} -> {t['after']['rows']} rows | changes: "
              + ", ".join(f"{k}={v}" for k, v in t["changes"].items() if v))
    print("  FK check:", log["foreign_keys"])
    return cleaned


if __name__ == "__main__":
    main()
