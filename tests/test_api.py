"""API tests against the bundled sanitized database."""
import pytest

from backend import create_app


@pytest.fixture(scope="module")
def client():
    return create_app(serve_static=True).test_client()


def get(client, url, status=200):
    r = client.get(url)
    assert r.status_code == status, (url, r.status_code, r.data[:200])
    return r.get_json()


ENDPOINTS = ["/api/health", "/api/metadata", "/api/filters", "/api/overview", "/api/cities", "/api/cities/Dhaka",
             "/api/sla", "/api/delivery-men", "/api/customers", "/api/city-changes", "/api/orders",
             "/api/orders/4000001", "/api/sql-assessment", "/api/sql-assessment/q1", "/api/data-quality"]


@pytest.mark.parametrize("url", ENDPOINTS)
def test_endpoints_ok(client, url):
    body = get(client, url)
    assert body["status"] == "success"
    assert "data" in body


def test_overview_kpis_match_official_q1(client):
    k = get(client, "/api/overview")["data"]["kpis"]
    q1 = get(client, "/api/sql-assessment/q1")["data"]["results"]["main"]["rows"][0]
    assert k["orders"] == q1["total_orders"] == 700
    assert k["success_rate"] == q1["delivery_success_rate_pct"]
    assert k["daily_avg_return_ratio"] == q1["daily_avg_return_ratio_pct"]
    assert k["breached"] == q1["sla_breached_orders"]
    assert k["breached"] + k["compliant"] + k["sla_unknown"] == k["orders"]


def test_filters_are_consistent_across_endpoints(client):
    qs = "?delivery_city=Sylhet&status=Delivery"
    o = get(client, "/api/overview" + qs)["data"]["kpis"]
    orders = get(client, "/api/orders" + qs)["data"]
    sla = get(client, "/api/sla" + qs)["data"]["kpis"]
    cities = get(client, "/api/cities" + qs)["data"]["by_delivery_city"]
    assert o["orders"] == orders["total"] == sla["orders"] == sum(c["orders"] for c in cities)
    assert o["returned"] == 0 and o["delivered"] == o["orders"]
    assert [c["key"] for c in cities] == ["Sylhet"]


def test_date_filter_bounds(client):
    d = get(client, "/api/overview?date_from=2026-04-15&date_to=2026-04-21")["data"]
    assert all("2026-04-15" <= r["day"] <= "2026-04-21" for r in d["daily"])


def test_city_breakdown_sums_to_total(client):
    d = get(client, "/api/cities")["data"]
    assert sum(c["orders"] for c in d["by_delivery_city"]) == 700
    assert sum(c["orders"] for c in d["by_pickup_city"]) == 700
    assert sum(c["orders"] for c in d["matrix"]["cells"]) == 700


def test_pagination(client):
    p1 = get(client, "/api/orders?page=1&page_size=50")["data"]
    p2 = get(client, "/api/orders?page=2&page_size=50")["data"]
    assert p1["total"] == 700 and p1["pages"] == 14
    assert not {r["order_id"] for r in p1["rows"]} & {r["order_id"] for r in p2["rows"]}


def test_sort_and_search(client):
    rows = get(client, "/api/orders?sort=aging_hours&dir=desc&page_size=5")["data"]["rows"]
    assert rows == sorted(rows, key=lambda r: -r["aging_hours"])
    hit = get(client, "/api/orders?q=4000004")["data"]
    assert hit["total"] == 1 and hit["rows"][0]["order_id"] == 4000004


def test_order_detail_timeline(client):
    d = get(client, "/api/orders/4000004")["data"]
    assert d["has_city_change"] == 1 and len(d["timeline"]) >= 5
    assert "customer_id" not in d


@pytest.mark.parametrize("url,status", [
    ("/api/overview?delivery_city=Atlantis", 400),
    ("/api/overview?date_from=2026-13-01", 400),
    ("/api/overview?date_from=2026-04-10&date_to=2026-04-01", 400),
    ("/api/orders?page=0", 400),
    ("/api/orders?page_size=100000", 400),
    ("/api/overview?delivery_man=999", 400),
    ("/api/orders/123", 404),
    ("/api/sql-assessment/q7", 404),
    ("/api/cities/Nowhere", 404),
    ("/api/export?dataset=unknown", 400),
    ("/api/does-not-exist", 404),
])
def test_validation_errors(client, url, status):
    body = get(client, url, status)
    assert body["status"] == "error"


def test_sql_injection_is_inert(client):
    d = get(client, "/api/orders?q=%27%20OR%201%3D1%20--")["data"]
    assert d["total"] == 0
    d = get(client, "/api/orders?sort=order_id;DROP%20TABLE%20orders")["data"]
    assert d["total"] == 700  # invalid sort falls back to order_id; table still exists


def test_read_only(client):
    assert client.post("/api/overview").status_code == 405
    assert client.delete("/api/orders/4000001").status_code == 405


def test_no_pii_in_public_db(client):
    from backend.database import query
    assert query("SELECT COUNT(*) AS n FROM customers WHERE name NOT LIKE 'Customer %'")[0]["n"] == 0
    assert query("SELECT COUNT(*) AS n FROM customers WHERE address NOT LIKE 'REDACTED, REDACTED, %'")[0]["n"] == 0


@pytest.mark.parametrize("ds", ["orders", "cities", "pickup-cities", "sla", "delivery-men", "city-changes", "q1-main", "q6-reason_distribution"])
def test_exports(client, ds):
    r = client.get(f"/api/export?dataset={ds}&delivery_city=Dhaka")
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert len(r.data.decode("utf-8-sig").strip().splitlines()) >= 2


def test_static_pages_served(client):
    for p in ["/", "/cities.html", "/sql-assessment.html", "/assets/css/style.css", "/assets/downloads/manifest.json"]:
        assert client.get(p).status_code == 200, p


def test_profile_samples_are_redacted(client):
    """The data-quality profile travels in the public DB; its sample values must not expose customers."""
    import json
    from backend.database import query
    prof = json.loads(query("SELECT json FROM pipeline_meta WHERE key = 'profile'")[0]["json"])
    cols = {c["column"]: c for c in prof["tables"]["customers"]["column_profile"]}
    for col in ("name", "address"):
        assert set(cols[col].get("sample_values", [])) <= {"REDACTED"}, col
    assert client.get("/api/data-quality").status_code == 200
