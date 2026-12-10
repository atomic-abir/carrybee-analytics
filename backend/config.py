"""Runtime configuration. No secrets are required: the app is a public, read-only dashboard."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "sql"
PUBLIC_DIR = ROOT / "public"

# The sanitized DB is the only database used at runtime (locally and on Vercel).
DB_PATH = Path(os.environ.get("CARRYBEE_DB_PATH", ROOT / "data" / "carrybee_public.db"))

SAME_CITY_SLA_HOURS = 24
OUTSIDE_CITY_SLA_HOURS = 48

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 200
EXPORT_MAX_ROWS = 5000

CACHE_SECONDS = int(os.environ.get("CARRYBEE_CACHE_SECONDS", "300"))
