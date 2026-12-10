"""Phase 5: build the relational SQLite databases from the cleaned CSVs.

Outputs
  data/carrybee.db         full analytical DB (local only, git-ignored)
  data/carrybee_public.db  sanitized DB bundled with the Vercel deployment:
                           - customers.name    -> 'Customer <id>'
                           - customers.address -> 'REDACTED, REDACTED, <city>'
                             (keeps the "area, zone, city" shape so the exact same SQL runs on both DBs)
                           - delivery man names are kept: they are required output columns of Q4/Q5
                             and are synthetic codes in the source data; no phone/contact data exists.
"""
from __future__ import annotations

import json
import os
import sqlite3

import pandas as pd

from common import FULL_DB, PROCESSED_DIR, PUBLIC_DB, SQL_DIR

TABLE_ORDER = ["customers", "delivery_men", "orders", "order_logs"]


def load_clean() -> dict[str, pd.DataFrame]:
    return {t: pd.read_csv(PROCESSED_DIR / f"{t}.csv") for t in TABLE_ORDER}


def sanitize(frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    out = {k: v.copy() for k, v in frames.items()}
    c = out["customers"]
    city = c["address"].str.split(",").str[-1].str.strip()
    c["name"] = "Customer " + c["id"].astype(str)
    c["address"] = "REDACTED, REDACTED, " + city
    return out


def scrub(obj, sensitive: set[str]):
    """Recursively redact any JSON string that contains a private value (customer name or address part)."""
    if isinstance(obj, dict):
        return {k: scrub(v, sensitive) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(v, sensitive) for v in obj]
    if isinstance(obj, str):
        tokens = {t.strip() for t in obj.replace(",", " ").split()} | {t.strip() for t in obj.split(",")}
        if obj.strip() in sensitive or tokens & sensitive:
            return "REDACTED"
    return obj


def build(final_path, frames, sensitive: set[str] | None = None) -> None:
    # Build into a temp file, then swap atomically so a half-built DB is never served.
    path = final_path.with_suffix(".db.tmp")
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    con.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
    for t in TABLE_ORDER:
        df = frames[t]
        cols = ",".join(df.columns)
        ph = ",".join("?" * len(df.columns))
        con.executemany(f"INSERT INTO {t} ({cols}) VALUES ({ph})", df.astype(object).where(df.notna(), None).values.tolist())
    con.commit()
    # Pipeline documentation (profile + cleaning log) travels inside the DB so the
    # deployment needs a single bundled data file.
    con.execute("CREATE TABLE pipeline_meta (key TEXT PRIMARY KEY, json TEXT NOT NULL)")
    for key, fname in (("profile", "data_profile_raw.json"), ("cleaning_log", "cleaning_log.json")):
        text = (PROCESSED_DIR / fname).read_text(encoding="utf-8")
        if sensitive:  # public DB: profile sample values must not carry customer names/addresses
            text = json.dumps(scrub(json.loads(text), sensitive), indent=2, ensure_ascii=False)
        con.execute("INSERT INTO pipeline_meta VALUES (?, ?)", (key, text))
    con.commit()
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    assert not fk, f"Foreign key violations: {fk[:5]}"
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLE_ORDER}
    v = con.execute("SELECT COUNT(*), COUNT(DISTINCT order_id) FROM v_orders").fetchone()
    assert v[0] == v[1] == counts["orders"], "v_orders must have exactly one row per order"
    con.execute("VACUUM")
    con.close()
    os.replace(path, final_path)
    print(f"  built {final_path.name}: {counts} | v_orders rows={v[0]}")


def main():
    frames = load_clean()
    build(FULL_DB, frames)
    cu = frames["customers"]
    parts = {x.strip() for a in cu["address"] for x in str(a).split(",")[:-1]}  # all but the city
    sensitive = {x for x in set(cu["name"].astype(str)) | set(cu["address"].astype(str)) | parts if len(x) >= 3}
    build(PUBLIC_DB, sanitize(frames), sensitive)


if __name__ == "__main__":
    main()
