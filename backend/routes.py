"""REST API (read-only). Every endpoint returns {"status": "success"|"error", ...}."""
from __future__ import annotations

from flask import Blueprint, request

from . import analytics as A
from .config import DEFAULT_PAGE_SIZE, EXPORT_MAX_ROWS, MAX_PAGE_SIZE
from .database import scalar
from .sql_assessment import QUESTION_INDEX, QUESTIONS, assessment_payload, run_file
from .utils import ApiError, Filters, csv_response, memoize, ok, parse_int

api = Blueprint("api", __name__, url_prefix="/api")


def filters() -> Filters:
    return Filters(A.domain())


@api.get("/health")
def health():
    return ok({"service": "carrybee-operations-intelligence", "database": "ok" if scalar("SELECT 1") == 1 else "error",
               "orders": scalar("SELECT COUNT(*) FROM orders")}, cache=False)


@api.get("/metadata")
def metadata():
    return ok(A.metadata())


@api.get("/filters")
def filter_options():
    data = A.filters_payload()
    return ok(data)


@api.get("/overview")
def overview():
    f = filters()
    return ok(A.overview(f), {"filters": f.active()})


@api.get("/cities")
def cities():
    f = filters()
    return ok(A.cities(f), {"filters": f.active()})


@api.get("/cities/<city>")
def city_detail(city):
    f = filters()
    d = A.city_detail(f, city)
    if d is None:
        raise ApiError("City not found.", 404)
    return ok(d, {"filters": f.active()})


@api.get("/sla")
def sla():
    f = filters()
    return ok(A.sla(f), {"filters": f.active()})


@api.get("/delivery-men")
def delivery_men():
    f = filters()
    return ok(A.delivery_men(f), {"filters": f.active()})


@api.get("/customers")
def customers():
    f = filters()
    data = A.customers(f)
    data["q2"] = _official("q2")
    data["q3"] = _official("q3")
    return ok(data, {"filters": f.active()})


@api.get("/city-changes")
def city_changes():
    f = filters()
    data = A.city_changes(f)
    data["q6"] = _official("q6", include_main=False)
    return ok(data, {"filters": f.active()})


@api.get("/orders")
def orders():
    f = filters()
    page = parse_int("page", 1, 1, 100000)
    size = parse_int("page_size", DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE)
    sort = request.args.get("sort", "order_id")
    direction = request.args.get("dir", "asc")
    search = request.args.get("q") or None
    data = A.orders(f, page, size, sort, direction, search)
    return ok(data, {"filters": f.active()})


@api.get("/orders/<int:order_id>")
def order_detail(order_id):
    d = A.order_detail(order_id)
    if d is None:
        raise ApiError("Order not found.", 404)
    return ok(d)


@memoize()
def _assessment(qid: str) -> dict:
    return assessment_payload(qid)


def _official(qid: str, include_main: bool = True) -> dict:
    p = _assessment(qid)
    res = p["results"] if include_main else {k: v for k, v in p["results"].items() if k != "main"}
    return {"answer": p["answer"], "insights": p["insights"], "results": res}


@api.get("/sql-assessment")
def sql_assessment():
    return ok([_assessment(q["id"]) for q in QUESTIONS],
              {"note": "Official answers use the full documented scope and ignore dashboard filters."})


@api.get("/sql-assessment/<qid>")
def sql_assessment_one(qid):
    if qid not in QUESTION_INDEX:
        raise ApiError("Unknown question id. Use q1–q6.", 404)
    return ok(_assessment(qid))


@api.get("/data-quality")
def data_quality():
    return ok(A.data_quality())


EXPORTS = {
    "orders": "Filtered order list",
    "cities": "Delivery city performance",
    "pickup-cities": "Pickup city performance",
    "sla": "SLA breached orders",
    "delivery-men": "Delivery personnel performance",
    "city-changes": "City Change cases (Q6 fields)",
    **{f"{q['id']}-{name}": f"Q{q['number']} result: {name}" for q in QUESTIONS for name in ("main",)},
}


@api.get("/export")
def export():
    dataset = request.args.get("dataset", "")
    f = filters()
    if dataset == "orders":
        rows = A.orders_export(f, request.args.get("q") or None, EXPORT_MAX_ROWS)
    elif dataset == "cities":
        rows = A.group_by(f, "delivery_city")
    elif dataset == "pickup-cities":
        rows = A.group_by(f, "pickup_city")
    elif dataset == "sla":
        rows = A.sla(f)["breached_orders"]
    elif dataset == "delivery-men":
        rows = A.delivery_men(f)["rows"]
    elif dataset == "city-changes":
        rows = A.city_changes(f)["rows"]
    elif dataset.startswith("q") and "-" in dataset:
        qid, name = dataset.split("-", 1)
        if qid not in QUESTION_INDEX:
            raise ApiError("Unknown dataset.", 404)
        res = run_file(QUESTION_INDEX[qid]["file"])
        if name not in res:
            raise ApiError("Unknown result set.", 404)
        return csv_response(res[name]["rows"], f"{dataset}.csv", res[name]["columns"])
    else:
        raise ApiError("Unknown dataset. Options: " + ", ".join(EXPORTS), 400)
    # grouped results use a generic "key" column; name it after the dimension in the CSV
    label = {"cities": "delivery_city", "pickup-cities": "pickup_city"}.get(dataset)
    if label:
        rows = [{(label if k == "key" else k): v for k, v in r.items()} for r in rows]
    return csv_response(rows, f"carrybee_{dataset}.csv")
