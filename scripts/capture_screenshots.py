"""Capture real screenshots of every dashboard page from the running app and report console errors.

Usage:  python run.py            (in another terminal)
        python scripts/capture_screenshots.py [--base http://127.0.0.1:5000] [--pages index,cities] [--widths 1440]
Uses the locally installed Google Chrome through Playwright (channel="chrome").
Output: reports/screenshots/<page>_<theme>_<width>.png
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "reports" / "screenshots"
PAGES = ["index", "cities", "sla", "delivery-men", "customers", "city-changes", "orders",
         "sql-assessment", "data-quality", "reports", "about"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:5000")
    ap.add_argument("--pages", default=",".join(PAGES))
    ap.add_argument("--themes", default="light,dark")
    ap.add_argument("--widths", default="1440")
    ap.add_argument("--full", action="store_true", help="full-page screenshot")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    problems = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for theme in args.themes.split(","):
            for width in [int(w) for w in args.widths.split(",")]:
                ctx = browser.new_context(viewport={"width": width, "height": 900 if width > 500 else 844},
                                          device_scale_factor=1 if width > 500 else 2)
                ctx.add_init_script(f"localStorage.setItem('cb-theme','{theme}');localStorage.removeItem('cb-filters');")
                for name in args.pages.split(","):
                    page = ctx.new_page()
                    errors = []
                    page.on("console", lambda m, e=errors: e.append(m.text) if m.type == "error" and "net::ERR_" not in m.text else None)
                    page.on("requestfailed", lambda r, e=errors: None if "fonts.g" in r.url else e.append(f"request failed: {r.url}"))
                    page.on("pageerror", lambda exc, e=errors: e.append(str(exc)))
                    page.goto(f"{args.base}/{name}.html?screenshot=1", wait_until="networkidle")
                    try:
                        page.wait_for_selector("body[data-ready='1']", timeout=15000)
                    except Exception:
                        errors.append("page never signalled ready")
                    page.wait_for_timeout(400)
                    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                    if overflow > 1:
                        errors.append(f"horizontal overflow {overflow}px")
                    path = OUT / f"{name}_{theme}_{width}.png"
                    page.screenshot(path=str(path), full_page=args.full)
                    status = "OK " if not errors else "ERR"
                    print(f"{status} {path.name}" + (f"  -> {errors}" if errors else ""))
                    if errors:
                        problems.append((path.name, errors))
                    page.close()
                ctx.close()
        browser.close()
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
