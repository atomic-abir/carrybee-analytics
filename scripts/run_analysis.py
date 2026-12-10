"""Phase 6: execute the six assessment SQL files and generate every static download.

- Runs each sql/qN_*.sql against BOTH the full and the sanitized DB and asserts identical results
  (proves sanitization does not change any official answer).
- Writes result sets to reports/query_results/*.csv and data/processed/sql_results.json.
- Builds sql/all_queries.sql.
- Generates public/assets/downloads/* (SQL files, result CSVs, city/SLA/personnel reports,
  data dictionary, methodology) and a manifest.json listing only files that exist.
"""
from __future__ import annotations

import csv
import shutil
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import sql_assessment as SA  # noqa: E402
from backend.metadata import ASSUMPTIONS, DATA_DICTIONARY, LIMITATIONS, METRIC_DEFINITIONS  # noqa: E402
from common import DOWNLOADS_DIR, FULL_DB, PROCESSED_DIR, PUBLIC_DB, QUERY_RESULTS_DIR, REPORTS_DIR, SQL_DIR, write_json  # noqa: E402


def write_csv(path: Path, rows: list[dict], columns: list[str] | None = None) -> None:
    cols = columns or (list(rows[0].keys()) if rows else [])
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def run_queries() -> dict:
    full, pub = ro(FULL_DB), ro(PUBLIC_DB)
    out = {}
    for q in SA.QUESTIONS:
        r_full = SA.run_file(q["file"], full)
        r_pub = SA.run_file(q["file"], pub)
        assert r_full == r_pub, f"{q['id']}: results differ between full and sanitized DB"
        interp = SA.interpret(q["id"], r_pub)
        out[q["id"]] = {"title": q["title"], "answer": interp["answer"], "insights": interp["insights"], "results": r_pub}
        for name, rs in r_pub.items():
            write_csv(QUERY_RESULTS_DIR / f"{q['id']}_{name}.csv", rs["rows"], rs["columns"])
        print(f"  {q['id']}: " + " | ".join(f"{a['label']} = {a['value']}" for a in interp["answer"]))
    full.close(); pub.close()
    write_json(PROCESSED_DIR / "sql_results.json", out)
    return out


def build_all_queries() -> None:
    parts = ["-- =====================================================================",
             "-- CarryBee Express Ltd. — Data Analyst Technical Assessment",
             "-- Task 1: all six SQL queries (SQLite 3). Each file is also provided separately.",
             "-- Run against data/carrybee.db (or the sanitized data/carrybee_public.db: identical results).",
             "-- =====================================================================", ""]
    for q in SA.QUESTIONS:
        parts.append(SA.read_sql(q["file"]).strip())
        parts.append("")
    (SQL_DIR / "all_queries.sql").write_text("\n".join(parts), encoding="utf-8")


def export_reports() -> None:
    """Performance reports straight from the sanitized DB (same logic as the API)."""
    from backend import analytics as A
    from backend import database
    database._local.con = None  # fresh connection
    con = ro(PUBLIC_DB)
    con.row_factory = sqlite3.Row

    def q(sql):
        return [dict(r) for r in con.execute(sql).fetchall()]

    agg = A.AGG
    cities = [A.with_rates(r) for r in q(f"SELECT delivery_city, {agg} FROM v_orders GROUP BY delivery_city ORDER BY orders DESC")]
    pickup = [A.with_rates(r) for r in q(f"SELECT pickup_city, {agg} FROM v_orders GROUP BY pickup_city ORDER BY orders DESC")]
    write_csv(DOWNLOADS_DIR / "city_performance_report.csv", cities)
    write_csv(DOWNLOADS_DIR / "pickup_city_performance_report.csv", pickup)
    sla_route = [A.with_rates(r) for r in q(f"SELECT route_type, sla_hours, {agg} FROM v_orders GROUP BY route_type")]
    sla_city = [A.with_rates(r) for r in q(f"SELECT delivery_city, {agg} FROM v_orders GROUP BY delivery_city ORDER BY breached DESC")]
    breached = q("SELECT order_id, order_status, pickup_city, delivery_city, route_type, sla_hours, aging_hours, "
                 "ROUND(aging_hours - sla_hours, 2) AS hours_over, delivery_man_id, closure_day FROM v_orders "
                 "WHERE sla_status = 'Breached' ORDER BY hours_over DESC")
    with (DOWNLOADS_DIR / "sla_performance_report.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        for title, rows in (("SLA by route type", sla_route), ("SLA by delivery city", sla_city), ("SLA breached orders", breached)):
            w.writerow([title]); w.writerow(rows[0].keys())
            for r in rows:
                w.writerow(r.values())
            w.writerow([])
    dm = [A.with_rates(r) for r in q("SELECT * FROM v_delivery_man_performance ORDER BY delivered_orders DESC")]
    write_csv(DOWNLOADS_DIR / "delivery_personnel_report.csv", dm)
    con.close()

    write_csv(DOWNLOADS_DIR / "data_dictionary.csv",
              [dict(zip(("table", "column", "type", "key", "description"), r)) for r in DATA_DICTIONARY])


def write_methodology(results: dict) -> Path:
    lines = ["# CarryBee Express — Methodology, Assumptions and Results", "",
             "Generated by `scripts/run_analysis.py` from the SQLite database built out of the four provided Excel files.", "",
             "## Official SQL answers", "", "| Question | Metric | Result |", "|---|---|---|"]
    for qid, r in results.items():
        for a in r["answer"]:
            lines.append(f"| {qid.upper()} — {r['title']} | {a['label']} | {a['value']} |")
    lines += ["", "## Assumptions", ""] + [f"{i}. {a}" for i, a in enumerate(ASSUMPTIONS, 1)]
    lines += ["", "## Metric definitions", "", "| Metric | Definition | Formula |", "|---|---|---|"]
    lines += [f"| {m} | {d} | `{f}` |" for m, d, f in METRIC_DEFINITIONS]
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in LIMITATIONS]
    lines += ["", "## Data dictionary", "", "| Table | Column | Type | Key | Description |", "|---|---|---|---|---|"]
    lines += [f"| {t} | {c} | {ty} | {k} | {d} |" for t, c, ty, k, d in DATA_DICTIONARY]
    path = REPORTS_DIR / "methodology.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def build_downloads(method_md: Path) -> None:
    for q in SA.QUESTIONS:
        shutil.copy(SQL_DIR / q["file"], DOWNLOADS_DIR / q["file"])
    shutil.copy(SQL_DIR / "all_queries.sql", DOWNLOADS_DIR / "all_queries.sql")
    shutil.copy(SQL_DIR / "schema.sql", DOWNLOADS_DIR / "schema.sql")
    shutil.copy(method_md, DOWNLOADS_DIR / "methodology.md")
    # one combined CSV per question's main result + all result sets zipped as individual CSVs
    for f in QUERY_RESULTS_DIR.glob("*.csv"):
        shutil.copy(f, DOWNLOADS_DIR / f"result_{f.name}")
    shutil.make_archive(str(DOWNLOADS_DIR / "sql_query_results"), "zip", QUERY_RESULTS_DIR)
    write_manifest()


def write_manifest() -> None:
    entries = [
        ("CarryBee_Assessment_Report.pdf", "Final assessment report (PDF)", "SQL, results, assumptions, screenshots, insights", "pdf"),
        ("all_queries.sql", "All six SQL queries", "Single file, editable text, with comments", "sql"),
        *[(q["file"], f"Q{q['number']} SQL — {q['title']}", "Individual query file", "sql") for q in SA.QUESTIONS],
        ("schema.sql", "Database schema & views", "Tables, indexes and analytical views", "sql"),
        ("sql_query_results.zip", "All SQL query results", "Every result set as CSV", "zip"),
        *[(f"result_{q['id']}_main.csv", f"Q{q['number']} main result", "CSV of the official answer", "csv") for q in SA.QUESTIONS],
        ("city_performance_report.csv", "City performance report", "Delivery-city KPIs", "csv"),
        ("pickup_city_performance_report.csv", "Pickup city performance report", "Pickup-city KPIs", "csv"),
        ("sla_performance_report.csv", "SLA performance report", "By route, by city, and every breached order", "csv"),
        ("delivery_personnel_report.csv", "Delivery personnel performance report", "All 48 delivery men", "csv"),
        ("data_dictionary.csv", "Data dictionary", "Source and derived columns", "csv"),
        ("methodology.md", "Methodology & assumptions", "Markdown; also the editable report source", "md"),
    ]
    files = []
    for file, title, desc, kind in entries:
        p = DOWNLOADS_DIR / file
        if p.exists():  # never list a file that does not exist
            files.append({"file": file, "title": title, "description": desc, "kind": kind,
                          "size_kb": max(1, round(p.stat().st_size / 1024))})
    write_json(DOWNLOADS_DIR / "manifest.json", {"files": files})
    print(f"  manifest: {len(files)} downloadable files")


def main():
    print("Executing assessment SQL on full and sanitized databases…")
    results = run_queries()
    build_all_queries()
    export_reports()
    md = write_methodology(results)
    build_downloads(md)
    print("Done.")


if __name__ == "__main__":
    main()
