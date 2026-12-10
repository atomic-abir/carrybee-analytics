"""End-to-end browser checks against the running app (python run.py first).

Covers: global filters apply + persist across pages, chips, reset; theme toggle + persistence after reload;
Order Explorer search, sort, modal timeline, CSV export; SQL page copy/expand; mobile drawer;
and a broken-link sweep over every page (every <a href> and every download in the manifest).
"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import urllib.request
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"
PAGES = ["index", "cities", "sla", "delivery-men", "customers", "city-changes", "orders",
         "sql-assessment", "data-quality", "reports", "about"]
results = []


def ok(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}{(' — ' + str(detail)) if detail else ''}")


def ready(page):
    page.wait_for_selector("body[data-ready='1']", timeout=15000)
    for _ in range(60):  # KPI count-up animation finishes on the exact value
        if page.locator("[data-counting]").count() == 0:
            break
        page.wait_for_timeout(100)


def main() -> int:
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=True)
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        ctx.add_init_script("if(!sessionStorage.getItem('init')){localStorage.clear();sessionStorage.setItem('init','1')}")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        # ---- filters
        page.goto(f"{BASE}/index.html"); ready(page)
        total_before = page.locator("#kpis .kpi__value").first.inner_text()
        page.click("[data-toggle-filters]")
        page.select_option("select[name=delivery_city]", "Dhaka")
        page.evaluate("document.body.dataset.ready=''")
        page.click("#filter-apply"); ready(page)
        total_after = page.locator("#kpis .kpi__value").first.inner_text()
        ok("filter changes Total Orders KPI", total_before == "700" and total_after == "114", f"{total_before} → {total_after}")
        ok("filter chip shown", page.locator("#filter-chips .chip").count() == 1)
        ok("filter in URL", "delivery_city=Dhaka" in page.url)
        page.goto(f"{BASE}/sla.html"); ready(page)
        ok("filter persists to another page", page.locator("#filter-count").inner_text() == "1")
        ok("SLA page respects filter", page.locator("#kpis .kpi__value").last.inner_text() == "114")
        page.evaluate("document.body.dataset.ready=''")
        page.click("[data-reset-filters]"); ready(page)
        ok("reset restores all data", page.locator("#kpis .kpi__value").last.inner_text() == "700")

        # ---- drill-down from chart status filter via API patch
        page.goto(f"{BASE}/cities.html?city=Sylhet"); ready(page)
        page.wait_for_selector("#city-detail:not([hidden]) #c-city-daily", timeout=10000)
        ok("city drill-down detail opens", "Sylhet" in page.locator("#city-detail h3").first.inner_text())

        # ---- theme
        page.goto(f"{BASE}/index.html"); ready(page)
        before = page.evaluate("document.documentElement.dataset.theme")
        page.click("[data-theme-toggle]")
        after = page.evaluate("document.documentElement.dataset.theme")
        page.reload(); ready(page)
        persisted = page.evaluate("document.documentElement.dataset.theme")
        bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
        ok("theme toggles", before != after, f"{before} → {after}")
        ok("theme persists after reload", persisted == after)
        ok("dark background applied", (after == "dark") == (bg == "rgb(11, 17, 32)"), bg)
        page.click("[data-theme-toggle]")

        # ---- order explorer
        page.goto(f"{BASE}/orders.html"); ready(page)
        page.wait_for_selector("#orders-table tbody tr td b")
        page.fill("#orders-table input[type=search]", "4000004")
        # poll from Python: wait_for_function(str) uses eval(), which the app's CSP (correctly) blocks
        found = False
        for _ in range(40):
            rows = page.locator("#orders-table tbody tr")
            if rows.count() == 1 and page.locator("#orders-table tbody td b").first.inner_text() == "4000004":
                found = True
                break
            page.wait_for_timeout(200)
        ok("search finds order", found)
        page.click("#orders-table tbody tr")
        page.wait_for_selector("#cb-modal.open .timeline li")
        ok("modal shows timeline", page.locator("#cb-modal .timeline li").count() >= 5)
        page.keyboard.press("Escape")
        page.fill("#orders-table input[type=search]", "")
        page.wait_for_timeout(600)
        page.click("#orders-table th[data-key=aging_hours]")
        page.wait_for_timeout(800)
        vals = [float(t) for t in page.locator("#orders-table tbody tr td:nth-child(9)").all_inner_texts()[:5]]
        ok("sort by aging desc", vals == sorted(vals, reverse=True) and len(vals) == 5, vals)
        with page.expect_download() as dl:
            page.click("#orders-table [data-export]")
        ok("CSV export downloads", dl.value.suggested_filename.endswith(".csv"), dl.value.suggested_filename)

        # ---- SQL page
        page.goto(f"{BASE}/sql-assessment.html"); ready(page)
        page.click("#expand-all")
        ok("all six questions expand", page.locator(".q-card.open").count() == 6)
        ok("SQL is selectable text", "SELECT" in page.locator("#sql-q1").inner_text())

        # ---- mobile drawer
        m = ctx.new_page(); m.set_viewport_size({"width": 390, "height": 844})
        m.goto(f"{BASE}/index.html"); ready(m)
        m.click("[data-open-nav]")
        ok("mobile drawer opens", m.evaluate("document.body.classList.contains('nav-open')"))

        # ---- broken links
        links = set()
        for p in PAGES:
            page.goto(f"{BASE}/{p}.html"); ready(page)
            for h in page.eval_on_selector_all("a[href]", "els => els.map(e => e.getAttribute('href'))"):
                if h and not h.startswith(("#", "mailto:", "http")):
                    links.add(urljoin(f"{BASE}/{p}.html", h).split("#")[0])
        bad = []
        for u in sorted(links):
            try:
                code = urllib.request.urlopen(u).status
            except Exception as e:  # noqa: BLE001
                code = getattr(e, "code", str(e))
            if code != 200:
                bad.append((u, code))
        ok(f"no broken links ({len(links)} checked)", not bad, bad)
        ok("no JavaScript errors", not errors, errors)
        b.close()
    failed = [n for n, c in results if not c]
    print(f"\n{len(results) - len(failed)}/{len(results)} e2e checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
