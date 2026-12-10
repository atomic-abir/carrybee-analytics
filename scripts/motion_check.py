"""Browser checks for the animation layer and logo (run against a live server: python run.py first).

Usage: python scripts/motion_check.py [base_url]

With animations ENABLED (no ?screenshot), for every page in light and dark:
  - no JavaScript or console errors
  - KPI count-up ends on exactly the value the page rendered
  - after scrolling, no reveal element is left hidden and every chart has been built
  - no animation keeps running once the page is idle
Plus: logo image and favicon, theme cross-fade with charts updated in place, filter change
(KPIs count to the new value, charts update in place), sidebar collapse, modal open/close,
prefers-reduced-motion, and the mobile drawer.
"""
from __future__ import annotations

import sys
import urllib.request

from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"
PAGES = ["index", "cities", "sla", "delivery-men", "customers", "city-changes", "orders",
         "sql-assessment", "data-quality", "reports", "about"]
results: list[bool] = []

KPI_CAPTURE = """
  window.__kpiFinal = [];
  new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => {
    if (n.nodeType === 1) n.querySelectorAll?.('.kpi__value').forEach((v) => window.__kpiFinal.push(v.firstChild?.textContent?.trim()));
  }))).observe(document, {childList: true, subtree: true});
"""
SCROLL = """async () => {
  const h = document.documentElement.scrollHeight;
  for (let y = 0; y <= h; y += 300) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 60)); }
  await new Promise(r => setTimeout(r, 1200));
}"""


def ok(name, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}{(' — ' + str(detail)) if detail else ''}")


def settle(page, timeout_ms=6000):
    page.wait_for_selector("body[data-ready='1']", timeout=20000)
    for _ in range(timeout_ms // 100):
        if page.locator("[data-counting]").count() == 0:
            return True
        page.wait_for_timeout(100)
    return False


def main() -> int:
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=True)
        for theme in ("light", "dark"):
            ctx = b.new_context(viewport={"width": 1440, "height": 900}, color_scheme=theme)
            ctx.add_init_script(f"localStorage.setItem('cb-theme','{theme}')")
            for slug in PAGES:
                page = ctx.new_page()
                errs = []
                page.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
                page.on("console", lambda m: errs.append(f"console: {m.text}") if m.type == "error" and "net::ERR_" not in m.text and "fonts.g" not in m.text else None)
                page.add_init_script(KPI_CAPTURE)
                page.goto(f"{BASE}/{slug}.html")
                motion = page.evaluate("document.documentElement.classList.contains('motion')")
                counted = settle(page)
                finals = page.evaluate("window.__kpiFinal.slice(-document.querySelectorAll('.kpi__value').length)")
                shown = page.eval_on_selector_all(".kpi__value", "els => els.map(e => e.firstChild?.textContent?.trim())")
                page.evaluate(SCROLL)
                hidden = page.evaluate("[...document.querySelectorAll('[data-reveal]')].filter(e => getComputedStyle(e).opacity < 0.99).length")
                unbuilt = page.evaluate("[...document.querySelectorAll('canvas')].filter(c => c.offsetParent && !window.Chart.getChart(c)).length")
                page.wait_for_timeout(1500)
                running = page.evaluate("document.getAnimations().filter(a => a.playState === 'running').length")
                good = motion and counted and finals == shown and hidden == 0 and unbuilt == 0 and running == 0 and not errs
                ok(f"{slug} [{theme}]", good,
                   f"kpis={len(shown)} hidden={hidden} unbuilt_charts={unbuilt} running_when_idle={running}"
                   + (f" MISMATCH {finals} vs {shown}" if finals != shown else "") + (f" ERR {errs[:2]}" if errs else ""))
                page.close()
            ctx.close()

        ctx = b.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script("if(!sessionStorage.getItem('i')){localStorage.setItem('cb-theme','light');sessionStorage.setItem('i','1')}")
        page = ctx.new_page()
        page.goto(f"{BASE}/index.html"); settle(page)

        # logo + favicon
        logo = page.evaluate("(() => { const i = document.querySelector('.sidebar__brand img.brand-logo'); const r = i.getBoundingClientRect(); return [i.complete, i.naturalWidth, i.naturalHeight, r.width, r.height, getComputedStyle(i).objectFit]; })()")
        ok("logo: provided image loaded, 34x34, aspect ratio kept", logo[0] and logo[1] == logo[2] == 447 and logo[3] == logo[4] == 34 and logo[5] == "contain", logo)
        icons = page.eval_on_selector_all("link[rel~='icon'], link[rel='apple-touch-icon']", "els => els.map(e => e.href)")
        codes = [urllib.request.urlopen(u).status for u in icons]
        ok("favicons served", len(icons) == 3 and all(c == 200 for c in codes), list(zip([u.rsplit('/', 1)[1] for u in icons], codes)))

        # theme switch: color cross-fade class, charts updated in place (same instance), persisted
        chart_id = page.evaluate("Chart.getChart(document.getElementById('c-daily')).id")
        grid_before = page.evaluate("Chart.getChart(document.getElementById('c-daily')).options.scales.x.grid.color")
        page.click("[data-theme-toggle]")
        switching = page.evaluate("document.documentElement.classList.contains('theme-switching')")
        page.wait_for_timeout(700)
        after = page.evaluate("[Chart.getChart(document.getElementById('c-daily')).id, Chart.getChart(document.getElementById('c-daily')).options.scales.x.grid.color, document.documentElement.classList.contains('theme-switching'), getComputedStyle(document.body).backgroundColor]")
        ok("theme switch: smooth cross-fade, charts recolored in place, original dark background",
           switching and not after[2] and after[0] == chart_id and after[1] != grid_before and after[3] == "rgb(11, 17, 32)", f"grid {grid_before}→{after[1]} bg={after[3]}")
        page.reload(); settle(page)
        ok("dark theme persisted across reload", page.evaluate("document.documentElement.dataset.theme") == "dark")

        # sidebar collapse / expand
        page.click("[data-collapse]"); page.wait_for_timeout(450)
        w = page.evaluate("document.querySelector('.sidebar').getBoundingClientRect().width")
        page.click("[data-collapse]"); page.wait_for_timeout(450)
        w2 = page.evaluate("document.querySelector('.sidebar').getBoundingClientRect().width")
        ok("sidebar collapses to 72px and expands to 252px", abs(w - 72) < 1 and abs(w2 - 252) < 1, f"{w} / {w2}")

        # filter change: KPI counts to the new value, charts update in place
        cid = page.evaluate("Chart.getChart(document.getElementById('c-daily')).id")
        page.click("[data-toggle-filters]"); page.wait_for_timeout(300)
        page.select_option("select[name=delivery_city]", "Sylhet")
        page.evaluate("document.body.dataset.ready=''")
        page.click("#filter-apply")
        page.wait_for_timeout(250)
        mid = page.locator("[data-counting]").count()
        settle(page)
        total = page.locator("#kpis .kpi__value").first.inner_text()
        cid2 = page.evaluate("Chart.getChart(document.getElementById('c-daily')).id")
        ok("filter change: KPIs count to new values (Total Orders 134), charts update in place", total == "134" and cid == cid2 and mid > 0, f"total={total} counting_mid={mid} same_chart={cid == cid2}")
        page.click("[data-reset-filters]") if page.locator("[data-reset-filters]").count() else None

        # modal open / close
        page.goto(f"{BASE}/orders.html"); settle(page)
        page.wait_for_selector("#orders-table tbody tr.clickable")
        page.click("#orders-table tbody tr.clickable")
        page.wait_for_selector("#cb-modal.open .timeline li"); page.wait_for_timeout(400)
        op = page.evaluate("getComputedStyle(document.getElementById('cb-modal')).opacity")
        page.keyboard.press("Escape"); page.wait_for_timeout(350)
        vis = page.evaluate("getComputedStyle(document.getElementById('cb-modal')).visibility")
        ok("modal fades in and out", op == "1" and vis == "hidden", f"open opacity={op} closed visibility={vis}")
        ctx.close()

        # reduced motion: no motion class, nothing hidden or counting
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
        page = ctx.new_page(); page.goto(f"{BASE}/index.html")
        page.wait_for_selector("body[data-ready='1']")
        rm = page.evaluate("[document.documentElement.classList.contains('motion'), document.querySelectorAll('[data-counting],[data-reveal]').length]")
        ok("prefers-reduced-motion: animations off, nothing hidden", rm == [False, 0], rm)
        ctx.close()

        # mobile drawer + logo in drawer
        ctx = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        page = ctx.new_page(); page.goto(f"{BASE}/index.html"); settle(page)
        page.click("[data-open-nav]"); page.wait_for_timeout(450)
        x = page.evaluate("document.querySelector('.sidebar').getBoundingClientRect().left")
        lg = page.evaluate("document.querySelector('.brand-logo').getBoundingClientRect().width")
        ok("mobile drawer slides in with the logo", abs(x) < 1 and lg == 34, f"left={x} logo={lg}")
        page.click(".overlay", position={"x": 370, "y": 400}); page.wait_for_timeout(450)
        ok("mobile drawer closes", page.evaluate("document.querySelector('.sidebar').getBoundingClientRect().right") <= 1)
        ctx.close()
        b.close()
    print(f"\n{sum(results)}/{len(results)} animation/logo checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
