"""Shared paths and helpers for the CarryBee offline data pipeline.

The pipeline is run locally (never on Vercel):
    inspect_data.py -> clean_data.py -> build_database.py -> run_analysis.py -> validate_results.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"
REPORTS_DIR = ROOT / "reports"
QUERY_RESULTS_DIR = REPORTS_DIR / "query_results"
DOWNLOADS_DIR = ROOT / "public" / "assets" / "downloads"
LOOKER_DIR = ROOT / "looker_studio"

FULL_DB = ROOT / "data" / "carrybee.db"            # full private analytical DB (git-ignored)
PUBLIC_DB = ROOT / "data" / "carrybee_public.db"   # sanitized DB bundled with the deployment

RAW_FILES = {
    "orders": RAW_DIR / "orders.xlsx",
    "order_logs": RAW_DIR / "order_logs.xlsx",
    "delivery_men": RAW_DIR / "delivery_men.xlsx",
    "customers": RAW_DIR / "customers.xlsx",
}

SAME_CITY_SLA_HOURS = 24
OUTSIDE_CITY_SLA_HOURS = 48

for _d in (PROCESSED_DIR, QUERY_RESULTS_DIR, DOWNLOADS_DIR, LOOKER_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))
