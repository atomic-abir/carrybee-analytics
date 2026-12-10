"""Read-only SQLite access.

The database is opened with mode=ro&immutable=1 so no request can write to it,
which is also required on Vercel's read-only filesystem. One connection per
process is reused (serverless instances are single-threaded per request).
"""
from __future__ import annotations

import sqlite3
import threading

from .config import DB_PATH

_local = threading.local()


def get_connection() -> sqlite3.Connection:
    con = getattr(_local, "con", None)
    if con is None:
        if not DB_PATH.exists():
            raise FileNotFoundError(f"Database not found at {DB_PATH}. Run scripts/build_database.py first.")
        uri = f"file:{DB_PATH.as_posix()}?mode=ro&immutable=1"
        con = sqlite3.connect(uri, uri=True, check_same_thread=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only = ON")
        _local.con = con
    return con


def query(sql: str, params: list | tuple = ()) -> list[dict]:
    cur = get_connection().execute(sql, params)
    return [dict(r) for r in cur.fetchall()]


def query_one(sql: str, params: list | tuple = ()) -> dict | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def scalar(sql: str, params: list | tuple = ()):
    row = get_connection().execute(sql, params).fetchone()
    return row[0] if row else None
