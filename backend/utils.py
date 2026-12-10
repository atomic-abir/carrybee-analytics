"""Response helpers, validation and the global-filter SQL builder."""
from __future__ import annotations

import csv
import io
import re
import time
from datetime import date
from functools import wraps

from flask import Response, jsonify, request

from .config import CACHE_SECONDS


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def ok(data, meta: dict | None = None, cache: bool = True):
    body = {"status": "success", "data": data}
    if meta:
        body["meta"] = meta
    resp = jsonify(body)
    if cache:
        resp.headers["Cache-Control"] = f"public, max-age=60, s-maxage={CACHE_SECONDS}"
    return resp


def error(message: str, status: int):
    resp = jsonify({"status": "error", "error": {"code": status, "message": message}})
    resp.status_code = status
    return resp


def csv_response(rows: list[dict], filename: str, columns: list[str] | None = None) -> Response:
    buf = io.StringIO()
    cols = columns or (list(rows[0].keys()) if rows else [])
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow(r)
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", filename)
    return Response(
        "﻿" + buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe}"', "Cache-Control": "no-store"},
    )


# ---------------------------------------------------------------- memo cache
_cache: dict = {}


def memoize(seconds: int = CACHE_SECONDS):
    """Process-level cache keyed by function args. Data is immutable, so this is safe."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            key = (fn.__name__, args, tuple(sorted(kwargs.items())))
            hit = _cache.get(key)
            now = time.time()
            if hit and now - hit[0] < seconds:
                return hit[1]
            val = fn(*args, **kwargs)
            _cache[key] = (now, val)
            if len(_cache) > 512:
                _cache.pop(next(iter(_cache)))
            return val
        return wrapper
    return deco


# ---------------------------------------------------------------- validation
def parse_int(name: str, default: int, lo: int, hi: int) -> int:
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        v = int(raw)
    except ValueError:
        raise ApiError(f"Parameter '{name}' must be an integer.")
    if not lo <= v <= hi:
        raise ApiError(f"Parameter '{name}' must be between {lo} and {hi}.")
    return v


def parse_date(name: str) -> str | None:
    raw = request.args.get(name)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        raise ApiError(f"Parameter '{name}' must be a date in YYYY-MM-DD format.")


def parse_choice(name: str, allowed: set[str]) -> str | None:
    raw = request.args.get(name)
    if not raw:
        return None
    if raw not in allowed:
        raise ApiError(f"Invalid value for '{name}'.")
    return raw


# ---------------------------------------------------------------- filters
class Filters:
    """Global dashboard filters, validated against the actual data domain and
    translated into a parameterized WHERE clause over the v_orders view."""

    def __init__(self, domain: dict):
        self.date_from = parse_date("date_from")
        self.date_to = parse_date("date_to")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ApiError("'date_from' must be on or before 'date_to'.")
        self.pickup_city = parse_choice("pickup_city", set(domain["cities"]))
        self.delivery_city = parse_choice("delivery_city", set(domain["cities"]))
        self.status = parse_choice("status", set(domain["statuses"]))
        dm = request.args.get("delivery_man")
        if dm:
            try:
                dm_i = int(dm)
            except ValueError:
                raise ApiError("Parameter 'delivery_man' must be a delivery man id.")
            if dm_i not in domain["delivery_man_ids"]:
                raise ApiError("Unknown delivery man id.")
            self.delivery_man = dm_i
        else:
            self.delivery_man = None
        self.route = parse_choice("route", {"Same City", "Outside City"})
        self.sla = parse_choice("sla", {"Breached", "Compliant", "Unknown"})

    def where(self, alias: str = "") -> tuple[str, list]:
        p = f"{alias}." if alias else ""
        clauses, params = [], []
        if self.date_from:
            clauses.append(f"{p}closure_day >= ?"); params.append(self.date_from)
        if self.date_to:
            clauses.append(f"{p}closure_day <= ?"); params.append(self.date_to)
        if self.pickup_city:
            clauses.append(f"{p}pickup_city = ?"); params.append(self.pickup_city)
        if self.delivery_city:
            clauses.append(f"{p}delivery_city = ?"); params.append(self.delivery_city)
        if self.status:
            clauses.append(f"{p}order_status = ?"); params.append(self.status)
        if self.delivery_man is not None:
            clauses.append(f"{p}delivery_man_id = ?"); params.append(self.delivery_man)
        if self.route:
            clauses.append(f"{p}route_type = ?"); params.append(self.route)
        if self.sla:
            clauses.append(f"{p}sla_status = ?"); params.append(self.sla)
        return ("WHERE " + " AND ".join(clauses)) if clauses else "", params

    def active(self) -> dict:
        return {k: v for k, v in vars(self).items() if v not in (None, "")}

    def key(self) -> tuple:
        return tuple(sorted(self.active().items()))
