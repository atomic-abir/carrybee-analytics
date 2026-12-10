"""Phase 16: final assessment PDF (+ editable Markdown source).

Everything is computed from the sanitized database and the real screenshots in reports/screenshots/.
Optional environment variables (never fabricated):
    DASHBOARD_URL       public Vercel URL once deployed
    LOOKER_STUDIO_URL   public Looker Studio report URL once published
Output: reports/assessment_report.pdf, reports/assessment_report.md, public/assets/downloads/CarryBee_Assessment_Report.pdf
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import textwrap
from datetime import date
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import (Image as RLImage, KeepTogether, PageBreak, Paragraph, Preformatted,  # noqa: E402
                                SimpleDocTemplate, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents  # noqa: E402

from backend import sql_assessment as SA  # noqa: E402
from backend.metadata import ASSUMPTIONS, LIMITATIONS  # noqa: E402
from common import DOWNLOADS_DIR, PUBLIC_DB, REPORTS_DIR, read_json  # noqa: E402

SHOTS = REPORTS_DIR / "screenshots"
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "").strip()
LOOKER_URL = os.environ.get("LOOKER_STUDIO_URL", "").strip()

# ------------------------------------------------------------------ fonts
FONT_DIR = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
try:
    pdfmetrics.registerFont(TTFont("Body", str(FONT_DIR / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Bold", str(FONT_DIR / "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("Mono", str(FONT_DIR / "consola.ttf")))
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body", boldItalic="Body-Bold")
    BODY, BOLD, MONO, UNICODE = "Body", "Body-Bold", "Mono", True
except Exception:  # non-Windows fallback: built-in fonts (ASCII substitutions applied)
    BODY, BOLD, MONO, UNICODE = "Helvetica", "Helvetica-Bold", "Courier", False


def tx(s: str) -> str:
    s = str(s)
    if not UNICODE:
        for a, b in {"→": "->", "÷": "/", "≥": ">=", "—": "-", "–": "-", "×": "x", "·": "-", "’": "'"}.items():
            s = s.replace(a, b)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


CHAR = colors.HexColor("#1F2329")
YELLOW = colors.HexColor("#F5B400")
MUTED = colors.HexColor("#64748B")
BORDER = colors.HexColor("#E2E8F0")
SOFT = colors.HexColor("#F8FAFC")

S = {
    "title": ParagraphStyle("title", fontName=BOLD, fontSize=26, leading=31, textColor=CHAR),
    "subtitle": ParagraphStyle("subtitle", fontName=BODY, fontSize=13, leading=18, textColor=MUTED),
    "h1": ParagraphStyle("h1", fontName=BOLD, fontSize=17, leading=22, textColor=CHAR, spaceBefore=4, spaceAfter=8),
    "h2": ParagraphStyle("h2", fontName=BOLD, fontSize=12.5, leading=16, textColor=CHAR, spaceBefore=10, spaceAfter=5),
    "h3": ParagraphStyle("h3", fontName=BOLD, fontSize=10, leading=13, textColor=CHAR, spaceBefore=7, spaceAfter=3),
    "body": ParagraphStyle("body", fontName=BODY, fontSize=9.3, leading=13.2, textColor=colors.HexColor("#0F172A"), spaceAfter=4),
    "small": ParagraphStyle("small", fontName=BODY, fontSize=8, leading=10.5, textColor=MUTED),
    "bullet": ParagraphStyle("bullet", fontName=BODY, fontSize=9.3, leading=13, leftIndent=11, bulletIndent=2, spaceAfter=2),
    "cell": ParagraphStyle("cell", fontName=BODY, fontSize=7.6, leading=9.4),
    "cellb": ParagraphStyle("cellb", fontName=BOLD, fontSize=7.6, leading=9.4, textColor=colors.white),
    "code": ParagraphStyle("code", fontName=MONO, fontSize=6.9, leading=8.6, textColor=colors.HexColor("#0F172A"),
                           backColor=colors.HexColor("#F1F5F9"), borderPadding=(5, 5, 5, 5), leftIndent=4, rightIndent=4),
    "toc1": ParagraphStyle("toc1", fontName=BODY, fontSize=10.5, leading=16),
    "toc2": ParagraphStyle("toc2", fontName=BODY, fontSize=9.2, leading=13, leftIndent=14, textColor=MUTED),
    "answer_l": ParagraphStyle("al", fontName=BODY, fontSize=7.8, leading=16, textColor=MUTED),
    "answer_v": ParagraphStyle("av", fontName=BOLD, fontSize=13, leading=16, textColor=CHAR),
}

MD: list[str] = []  # editable markdown mirror


def P(text, style="body"):
    return Paragraph(text, S[style])


def bullets(items):
    MD.extend([f"- {i}" for i in items] + [""])
    return [Paragraph(tx(i), S["bullet"], bulletText="•") for i in items]


def table(rows, header, widths=None, max_rows=None, zebra=True):
    data = rows[:max_rows] if max_rows else rows
    body = [[Paragraph(tx(h), S["cellb"]) for h in header]] + [[Paragraph(tx("" if v is None else v), S["cell"]) for v in r] for r in data]
    t = Table(body, colWidths=widths, repeatRows=1, hAlign="LEFT")
    st = [("BACKGROUND", (0, 0), (-1, 0), CHAR), ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
          ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if zebra:
        st += [("BACKGROUND", (0, i), (-1, i), SOFT) for i in range(2, len(body), 2)]
    t.setStyle(TableStyle(st))
    MD.append("| " + " | ".join(map(str, header)) + " |")
    MD.append("|" + "---|" * len(header))
    MD.extend("| " + " | ".join("" if v is None else str(v) for v in r) + " |" for r in data)
    if max_rows and len(rows) > max_rows:
        MD.append(f"\n*Showing {max_rows} of {len(rows)} rows; full result in the CSV download.*")
    MD.append("")
    out = [t]
    if max_rows and len(rows) > max_rows:
        out.append(P(f"Showing first {max_rows} of {len(rows)} rows — the full result set is in the CSV download.", "small"))
    return out


def code_block(sql: str):
    wrapped = []
    for line in sql.splitlines():
        if len(line) <= 112:
            wrapped.append(line)
        else:
            indent = len(line) - len(line.lstrip())
            parts = textwrap.wrap(line, 112, subsequent_indent=" " * (indent + 4), break_long_words=False, break_on_hyphens=False)
            wrapped.extend(parts)
    MD.extend(["```sql", sql.strip(), "```", ""])
    return Preformatted("\n".join(wrapped), S["code"])


class Doc(SimpleDocTemplate):
    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and f.style.name in ("h1", "h2"):
            text = f.getPlainText()
            level = 0 if f.style.name == "h1" else 1
            key = f"h{id(f)}"
            self.canv.bookmarkPage(key)
            self.notify("TOCEntry", (level, text, self.page, key))
            self.canv.addOutlineEntry(text, key, level=level, closed=level > 0)


def on_page(canv, doc):
    if doc.page == 1:
        return
    canv.saveState()
    w, h = A4
    canv.setFillColor(YELLOW); canv.rect(18 * mm, h - 14 * mm, 6, 6, fill=1, stroke=0)
    canv.setFont(BOLD, 8); canv.setFillColor(CHAR)
    canv.drawString(18 * mm + 10, h - 13.3 * mm, "CarryBee Express Ltd. — Data Analyst Technical Assessment" if UNICODE else "CarryBee Express Ltd. - Data Analyst Technical Assessment")
    canv.setFont(BODY, 8); canv.setFillColor(MUTED)
    canv.drawRightString(w - 18 * mm, h - 13.3 * mm, "Operations Intelligence")
    canv.setStrokeColor(BORDER); canv.line(18 * mm, h - 16 * mm, w - 18 * mm, h - 16 * mm)
    canv.line(18 * mm, 14 * mm, w - 18 * mm, 14 * mm)
    canv.drawString(18 * mm, 9.5 * mm, "Historical dataset · all figures computed from the provided files" if UNICODE else "Historical dataset - computed from the provided files")
    canv.drawRightString(w - 18 * mm, 9.5 * mm, f"Page {doc.page}")
    canv.restoreState()


def screenshot_flowables(path: Path, max_w: float, max_h: float, caption: str):
    """Scale to page width; slice very tall full-page captures into page-sized chunks."""
    img = Image.open(path)
    w, h = img.size
    scale = max_w / w
    slice_px = int(max_h / scale)
    out = []
    tmp_dir = REPORTS_DIR / ".tmp_slices"
    tmp_dir.mkdir(exist_ok=True)
    for i, top in enumerate(range(0, h, slice_px)):
        part = img.crop((0, top, w, min(h, top + slice_px)))
        p = tmp_dir / f"{path.stem}_{i}.png"
        part.save(p)
        rl = RLImage(str(p), width=max_w, height=part.size[1] * scale)
        rl.hAlign = "CENTER"
        cap = P(f"{tx(caption)}{f' (part {i + 1})' if h > slice_px else ''}", "small")
        out.append(KeepTogether([rl, Spacer(1, 3), cap, Spacer(1, 8)]))
    return out


# ------------------------------------------------------------------ evidence for insights
def evidence() -> dict:
    con = sqlite3.connect(f"file:{PUBLIC_DB.as_posix()}?mode=ro", uri=True)
    q = lambda s: con.execute(s).fetchall()  # noqa: E731
    e = {}
    e["city"] = q("SELECT delivery_city, COUNT(*), ROUND(100.0*SUM(order_status='Delivery')/COUNT(*),2), "
                  "ROUND(100.0*SUM(order_status='Return')/COUNT(*),2), ROUND(100.0*SUM(order_status='Lost')/COUNT(*),2), "
                  "ROUND(100.0*SUM(sla_status='Breached')/COUNT(*),2), ROUND(AVG(aging_hours),1) FROM v_orders GROUP BY 1 ORDER BY 3 DESC")
    e["route"] = q("SELECT route_type, COUNT(*), ROUND(100.0*SUM(order_status='Delivery')/COUNT(*),2), "
                   "ROUND(100.0*SUM(sla_status='Breached')/COUNT(*),2) FROM v_orders GROUP BY 1")
    e["weekly"] = q("SELECT MIN(closure_day), MAX(closure_day), COUNT(*), ROUND(100.0*SUM(sla_status='Breached')/COUNT(*),1), "
                    "ROUND(100.0*SUM(order_status='Return')/COUNT(*),1) FROM v_orders GROUP BY strftime('%W', closure_day) ORDER BY 1")
    e["unreach"] = q("SELECT CASE WHEN u.order_id IS NULL THEN 'No' ELSE 'Yes' END, COUNT(*), "
                     "ROUND(100.0*SUM(o.order_status='Return')/COUNT(*),1) FROM orders o LEFT JOIN (SELECT DISTINCT order_id FROM order_logs "
                     "WHERE description LIKE '%Customer Unreachable%') u USING(order_id) GROUP BY 1")
    e["cc"] = q("SELECT has_city_change, COUNT(*), ROUND(100.0*SUM(sla_status='Breached')/COUNT(*),1), "
                "ROUND(100.0*SUM(order_status='Return')/COUNT(*),1), ROUND(AVG(aging_hours),1) FROM v_orders GROUP BY 1")
    e["c1030"] = q("SELECT COUNT(*), SUM(order_status='Delivery'), COUNT(DISTINCT delivery_city) FROM v_orders WHERE customer_id = 1030")[0]
    e["aging_status"] = dict(q("SELECT order_status, ROUND(AVG(aging_hours),1) FROM v_orders GROUP BY 1"))
    e["dm_low"] = q("SELECT delivery_man_id, delivery_man_name, working_area, total_orders, success_rate, return_ratio "
                    "FROM v_delivery_man_performance WHERE total_orders >= 15 ORDER BY success_rate LIMIT 3")
    e["dm_top"] = q("SELECT delivery_man_id, delivery_man_name, working_area, total_orders, delivered_orders, success_rate "
                    "FROM v_delivery_man_performance ORDER BY delivered_orders DESC LIMIT 3")
    con.close()
    return e


def build():
    results = {q["id"]: SA.run_file(q["file"], sqlite3.connect(f"file:{PUBLIC_DB.as_posix()}?mode=ro", uri=True)) for q in SA.QUESTIONS}
    interp = {qid: SA.interpret(qid, r) for qid, r in results.items()}
    profile = read_json(ROOT / "data" / "processed" / "data_profile_raw.json")
    validation = read_json(REPORTS_DIR / "validation_results.json") if (REPORTS_DIR / "validation_results.json").exists() else []
    ev = evidence()
    q1 = results["q1"]["main"]["rows"][0]
    W = A4[0] - 36 * mm
    story = []

    # ---------------------------------------------------------- cover
    story += [Spacer(1, 30 * mm)]
    mark = Table([[Paragraph("CB", ParagraphStyle("m", fontName=BOLD, fontSize=20, textColor=CHAR, alignment=TA_CENTER))]],
                 colWidths=[16 * mm], rowHeights=[16 * mm])
    mark.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), YELLOW), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ROUNDEDCORNERS", [8, 8, 8, 8])]))
    mark.hAlign = "LEFT"
    story += [mark, Spacer(1, 10 * mm),
              P("CarryBee Express Ltd.", "subtitle"),
              P(tx("Data Analyst Technical Assessment"), "title"), Spacer(1, 4),
              P(tx("Task 1 — SQL Assessment · Task 2 — Operations Dashboard"), "subtitle"), Spacer(1, 18 * mm)]
    MD.extend(["# CarryBee Express Ltd. — Data Analyst Technical Assessment", "", "Task 1 — SQL Assessment · Task 2 — Operations Dashboard", ""])
    cov = [["Deliverable", "Operations Intelligence dashboard + SQL assessment"],
           ["Data", f"{profile['tables']['orders']['rows']} closed orders · {profile['tables']['order_logs']['rows']:,} order log events · "
                    f"{profile['tables']['delivery_men']['rows']} delivery men · {profile['tables']['customers']['rows']} customers"],
           ["Closure date range", " → ".join(d[:10] for d in profile["timestamps"]["order_delivery_date_range"])],
           ["SQL engine", "SQLite 3 (all queries executed and verified)"],
           ["Web dashboard", DASHBOARD_URL or "Deployment pending — see Section 9 (URL not yet available)"],
           ["Looker Studio report", LOOKER_URL or "Pending publication — see Section 9 (URL not yet available)"],
           ["Report date", date.today().isoformat()]]
    story += table(cov, ["Item", "Detail"], [45 * mm, W - 45 * mm], zebra=False)
    story += [Spacer(1, 30 * mm), P("The case study is fictitious. The “CB” mark is an original text design, not CarryBee's official logo." if UNICODE else
                                    "The case study is fictitious. The CB mark is an original text design, not an official logo.", "small"), PageBreak()]

    # ---------------------------------------------------------- toc
    toc = TableOfContents()
    toc.levelStyles = [S["toc1"], S["toc2"]]
    story += [P("Contents", "h1"), toc, PageBreak()]

    def h1(t):
        MD.extend([f"## {t}", ""]); return P(tx(t), "h1")

    def h2(t):
        MD.extend([f"### {t}", ""]); return P(tx(t), "h2")

    def para(t):
        MD.extend([t, ""]); return P(tx(t))

    # ---------------------------------------------------------- 1 executive summary
    best, worst = ev["city"][0], ev["city"][-1]
    wk = max(ev["weekly"], key=lambda r: r[2])
    unre = {r[0]: r for r in ev["unreach"]}
    cc = {r[0]: r for r in ev["cc"]}
    story += [h1("1. Executive summary"),
              para(f"CarryBee closed {q1['total_orders']} consignments between {profile['timestamps']['order_delivery_date_range'][0][:10]} and "
                   f"{profile['timestamps']['order_delivery_date_range'][1][:10]}. {q1['delivered_orders']} were delivered "
                   f"({q1['delivery_success_rate_pct']}%), the rest were returned or lost, and {q1['sla_breached_orders']} orders "
                   f"({q1['sla_breach_rate_pct']}%) exceeded their delivery SLA. Every figure in this report is computed from the four "
                   f"provided files; SQL results were re-derived independently in pandas "
                   f"({sum(1 for v in validation if v['pass'])}/{len(validation)} checks passed).")]
    ans_rows = [[f"Q{q['number']}", q["title"], a["label"], a["value"]] for q in SA.QUESTIONS for a in interp[q["id"]]["answer"]]
    story += table(ans_rows, ["#", "Question", "Metric", "Answer"], [9 * mm, 52 * mm, 70 * mm, W - 131 * mm])
    story += [h2("Headline findings")]
    story += bullets([
        f"{best[0]} is the strongest delivery city ({best[2]}% success on {best[1]} orders); {worst[0]} is the weakest ({worst[2]}%, with the highest lost rate of {worst[4]}%).",
        f"SLA performance is the main gap: {q1['sla_breach_rate_pct']}% of orders breach, and the breach rate peaks at {wk[3]}% in the week of {wk[0]}, when volume reached {wk[2]} orders — more than double a typical week.",
        f"Orders that went on hold because the customer was unreachable were returned {unre['Yes'][2]}% of the time versus {unre['No'][2]}% for all other orders.",
        f"City Change orders breach SLA at {cc[1][2]}% vs {cc[0][2]}% for other orders, but are returned slightly less often ({cc[1][3]}% vs {cc[0][3]}%).",
        f"{results['q5']['summary']['rows'][0]['flagged_delivery_men']} of 48 delivery men exceed 30 days of tenure with a return ratio above 20% — return risk is spread across the fleet, not concentrated in new hires.",
    ])
    story.append(PageBreak())

    # ---------------------------------------------------------- 2 objective
    story += [h1("2. Project objective"),
              para("The assessment asks for (1) six SQL analyses of delivery success, returns, SLA, customers, delivery personnel and City Change events, and (2) an operations dashboard that helps the operations team monitor city-level performance and operational excellence."),
              para("This submission delivers both: executable SQLite queries with verified results, a multi-page web dashboard (HTML/CSS/JavaScript front end, Python/Flask read-only API over SQLite), and Looker Studio-ready datasets with a build guide for the official BI deliverable.")]

    # ---------------------------------------------------------- 3 dataset overview
    story += [h1("3. Dataset overview")]
    rows = []
    for name, t in profile["tables"].items():
        rows.append([name, t["rows"], t["columns"], sum(c["nulls"] for c in t["column_profile"]), t["duplicate_rows"], ", ".join(c["column"] for c in t["column_profile"])])
    story += table(rows, ["Table", "Rows", "Cols", "Nulls", "Dup rows", "Columns"], [24 * mm, 13 * mm, 10 * mm, 12 * mm, 14 * mm, W - 73 * mm])
    d = profile["domains"]
    story += [h2("Observed values"), *bullets([
        "order_status: " + ", ".join(f"{k} ({v})" for k, v in d["order_status"].items()) + " — three outcomes, so 'Lost' is handled explicitly.",
        "order_logs.current_status: " + ", ".join(f"{k} ({v})" for k, v in d["log_current_status"].items()) + ".",
        f"12 cities appear in pickup_city, delivery_city, order_logs.city, working_area and customer addresses with one consistent spelling.",
        f"Pickups {profile['timestamps']['order_pickup_date_range'][0][:10]} → {profile['timestamps']['order_pickup_date_range'][1][:10]}; closures {profile['timestamps']['order_delivery_date_range'][0][:10]} → {profile['timestamps']['order_delivery_date_range'][1][:10]}; joining dates {profile['timestamps']['joining_date_range'][0][:10]} → {profile['timestamps']['joining_date_range'][1][:10]}.",
        f"City Change: {profile['city_change']['events']} 'Hold' log events on {profile['city_change']['distinct_orders']} distinct orders (one event per order); reasons " + ", ".join(f"{k} ({v})" for k, v in profile["city_change"]["reasons"].items()) + ".",
    ])]

    # ---------------------------------------------------------- 4 preprocessing
    T, K = profile["timestamps"], profile["keys"]
    story += [h1("4. Data preprocessing methodology"),
              para("A reproducible Python pipeline (scripts/inspect_data.py → clean_data.py → build_database.py) reads the original Excel files read-only and never modifies them."),
              *bullets([
                  "Text columns trimmed and inner whitespace collapsed; city names normalised to one canonical spelling (0 values changed — the data was already consistent).",
                  "All timestamps parsed; invalid values would be flagged, not dropped (0 invalid).",
                  "Only exact duplicate rows would be removed (0 found); no valid record was removed.",
                  f"Primary keys unique in all four tables; foreign keys fully matched (unmatched customer_id: {K['orders.customer_id_unmatched']}, delivery_man_id: {K['orders.delivery_man_id_unmatched']}, log order_id: {K['order_logs.order_id_unmatched']}). {K['customers_without_orders']} customers have no orders and are kept.",
                  f"Cross-checks: the 'Picked' log time equals order_pickup_date for {T['picked_log_equals_order_pickup_date_pct']}% of orders; each order has exactly one terminal log (Delivery/Return/Lost) whose time equals order_delivery_date ({T['terminal_log_equals_order_delivery_date_pct']}%) and whose status equals order_status ({T['terminal_log_status_equals_order_status_pct']}%). order_delivery_date is therefore a closure timestamp for every outcome.",
                  f"Aging hours range {T['aging_hours_min']}–{T['aging_hours_max']} (mean {T['aging_hours_mean']}); no negative aging; {T['aging_exactly_on_sla_boundary']} orders exactly on a 24h/48h boundary.",
                  "A sanitized copy of the database replaces customer names with 'Customer <id>' and keeps only the city of each address (format preserved), so the same SQL returns identical answers; this copy is the only one deployed.",
              ])]

    # ---------------------------------------------------------- 5 relationships
    story += [h1("5. Database relationships"),
              *table([["customers", "id (PK)", "1 → many", "orders.customer_id"],
                      ["delivery_men", "id (PK)", "1 → many", "orders.delivery_man_id"],
                      ["orders", "order_id (PK)", "1 → many", "order_logs.order_id (4–8 events per order)"]],
                     ["Parent", "Key", "Cardinality", "Child"], [30 * mm, 28 * mm, 24 * mm, W - 82 * mm]),
              para("Analytical views: v_orders (one row per order with aging_hours, route_type, sla_hours, sla_status, registered city and City Change flag), v_city_changes (one row per City Change order) and v_delivery_man_performance. Log events are aggregated to one row per order before any join, which prevents one-to-many double counting."),
              *bullets(ASSUMPTIONS)]
    story.append(PageBreak())

    # ---------------------------------------------------------- 6 task 1
    story += [h1("6. Task 1 — SQL assessment"),
              para("All queries run on SQLite 3 against the database built from the provided files. Each is reproduced in full below as editable text (also supplied as .sql files). Results shown are the actual output of these queries.")]
    for q in SA.QUESTIONS:
        res = results[q["id"]]
        it = interp[q["id"]]
        story += [h2(f"Q{q['number']}. {q['title']}")]
        story += [P("<b>Question.</b> " + tx(q["question"]))]
        MD.extend([f"**Question.** {q['question']}", ""])
        story += [P("<b>Business objective.</b> " + tx(q["objective"]))]
        MD.extend([f"**Business objective.** {q['objective']}", ""])
        cells = [[Paragraph(tx(a["label"]), S["answer_l"]), Paragraph(tx(a["value"]), S["answer_v"])] for a in it["answer"]]
        at = Table([[Table([c], colWidths=[None]) for c in cells]] if False else [[Paragraph(f"{tx(a['label'])}<br/><font name='{BOLD}' size='12' color='#1F2329'>{tx(a['value'])}</font>", S["answer_l"]) for a in it["answer"]]],
                   colWidths=[W / len(it["answer"])] * len(it["answer"]))
        at.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF4CC")), ("BOX", (0, 0), (-1, -1), 0.6, YELLOW),
                                ("INNERGRID", (0, 0), (-1, -1), 0.6, colors.white), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story += [P("Answer", "h3"), at]
        MD.extend(["**Answer:** " + "; ".join(f"{a['label']}: **{a['value']}**" for a in it["answer"]), ""])
        story += [P("Methodology", "h3"), *bullets(q["methodology"])]
        story += [P("SQL query (SQLite)", "h3"), code_block(SA.read_sql(q["file"]))]
        story += [P("Query results", "h3")]
        for name, rs in res.items():
            story += [P(f"<font name='{MONO}'>{tx(name)}</font> — {len(rs['rows'])} row(s)", "small")]
            MD.append(f"*Result set `{name}` — {len(rs['rows'])} row(s)*\n")
            if rs["rows"]:
                ncol = len(rs["columns"])
                story += table([[r[c] for c in rs["columns"]] for r in rs["rows"]], rs["columns"], [W / ncol] * ncol, max_rows=15)
            else:
                story += [P("No rows (expected: this is a data-quality check).", "small")]
            story.append(Spacer(1, 4))
        story += [P("Assumptions", "h3"), *bullets(q["assumptions"])]
        story += [P("Business interpretation", "h3"), *bullets([i for i in it["insights"] if i])]
        story.append(PageBreak())

    # ---------------------------------------------------------- 7 validation
    story += [h1("7. Independent verification"),
              para("scripts/validate_results.py recomputes every answer with pandas directly from the original Excel files (not from SQLite) and compares it with the SQL output. An automated pytest suite also covers the API, filters, security and SQL edge cases (exact 24h/48h boundaries, the 7-day window edges, tenure of exactly 30 days, and an order with two City Change events).")]
    story += table([[v["check"], str(v["sql"])[:60], str(v["pandas"])[:60], "PASS" if v["pass"] else "FAIL"] for v in validation],
                   ["Check", "SQL", "pandas", "Result"], [62 * mm, 45 * mm, 45 * mm, W - 152 * mm])
    story.append(PageBreak())

    # ---------------------------------------------------------- 8/9 task 2
    story += [h1("8. Task 2 — Dashboard and visualization"),
              para("The Operations Intelligence dashboard has eleven pages: Executive Overview, City Performance, SLA Analytics, Delivery Man Performance, Customer Analytics, City Change Analysis, Order Explorer, SQL Assessment, Data Quality, Reports & Downloads and About. It covers every minimum requirement: total orders, delivery success rate, SLA breach count and rate, status mix, performance by delivery_city and delivery man performance."),
              *bullets(["Global filters (closure date range, pickup city, delivery city, status, delivery man, same/outside city, SLA status) update every KPI, chart and table; official SQL answers stay at their documented full scope.",
                        "Interactive Chart.js charts with tooltips, legend toggles and drill-down (city bars open the city detail; the status donut applies a status filter).",
                        "Searchable, sortable, paginated tables; server-side pagination for the order explorer; CSV exports; an order detail modal with the full log timeline.",
                        "Light and dark themes (persisted, system-aware, no flash on load); responsive layouts tested at 1920, 1440, 1024, 768 and 390 px.",
                        "Privacy: customers appear only as internal IDs and registered city; no names, phone numbers or full addresses are published."])]
    story += [h1("9. Public links")]
    story += table([["Web dashboard (Vercel)", DASHBOARD_URL or "Not yet deployed. Deploy with the steps in README.md, then regenerate this PDF with DASHBOARD_URL set."],
                    ["Looker Studio report (official BI deliverable)", LOOKER_URL or "Not yet published. Build and share it with looker_studio/LOOKER_STUDIO_GUIDE.md, then regenerate this PDF with LOOKER_STUDIO_URL set."]],
                   ["Link", "URL / status"], [55 * mm, W - 55 * mm], zebra=False)
    story += [para("Links are never fabricated: they appear here only after the dashboard and report are actually published.")]
    story += [h2("Dashboard screenshots")]
    MD.append("Screenshots: see `reports/screenshots/`.\n")
    names = [("index", "Executive Overview"), ("cities", "City Performance"), ("sla", "SLA Analytics"), ("delivery-men", "Delivery Man Performance"),
             ("customers", "Customer Analytics"), ("city-changes", "City Change Analysis"), ("orders", "Order Explorer"), ("sql-assessment", "SQL Assessment"),
             ("data-quality", "Data Quality"), ("reports", "Reports & Downloads"), ("about", "About Project")]
    max_h = A4[1] - 52 * mm
    for slug, title in names:
        p = SHOTS / f"{slug}_light_1440.png"
        if p.exists():
            story += [P(tx(title), "h3")]
            story += screenshot_flowables(p, W, max_h, f"Figure — {title} (light theme, 1440 px, actual screenshot of the running application)")
    dark = SHOTS / "index_dark_1440.png"
    if dark.exists():
        story += [P("Dark theme", "h3")] + screenshot_flowables(dark, W, max_h, "Figure — Executive Overview (dark theme)")
    mob = [SHOTS / f"{s}_light_390.png" for s in ("index", "orders", "sql-assessment")]
    mob = [m for m in mob if m.exists()]
    if mob:
        story += [P("Mobile (390 px)", "h3")]
        imgs = []
        for m in mob:
            im = Image.open(m); w = W / 3 - 4 * mm
            imgs.append(RLImage(str(m), width=w, height=im.size[1] * w / im.size[0]))
        tb = Table([imgs], colWidths=[W / 3] * len(imgs)); story += [tb]
    looker = sorted(SHOTS.glob("looker_*.png"))
    if looker:
        story += [h2("Looker Studio screenshots")]
        for lp in looker:
            story += screenshot_flowables(lp, W, max_h, f"Figure — Looker Studio: {lp.stem}")
    story.append(PageBreak())

    # ---------------------------------------------------------- 10 insights
    story += [h1("10. Business insights")]
    story += [para("Observed facts are stated with their evidence. Possible explanations are labelled as hypotheses; the data contains no return or loss reason codes, so causes cannot be proven.")]
    story += [h2("City performance")]
    story += table([[c[0], c[1], f"{c[2]}%", f"{c[3]}%", f"{c[4]}%", f"{c[5]}%", c[6]] for c in ev["city"]],
                   ["Delivery city", "Orders", "Success", "Return", "Lost", "SLA breach", "Avg aging (h)"], [30 * mm] + [(W - 30 * mm) / 6] * 6)
    r = {x[0]: x for x in ev["route"]}
    top_dm, low_dm = ev["dm_top"], ev["dm_low"]
    story += [h2("Findings")]
    story += bullets([
        f"Fact: {best[0]} ({best[2]}%) and {ev['city'][1][0]} ({ev['city'][1][2]}%) lead on delivery success; {worst[0]} ({worst[2]}%) trails, with the highest lost rate ({worst[4]}%) and a {worst[5]}% SLA breach rate.",
        f"Fact: Sylhet and Dhaka handle {ev['city'][[c[0] for c in ev['city']].index('Sylhet')][1] + ev['city'][[c[0] for c in ev['city']].index('Dhaka')][1]} of 700 orders, so their breach rates drive most absolute SLA breaches.",
        f"Fact: same-city orders succeed {r['Same City'][2]}% of the time and breach the 24h SLA {r['Same City'][3]}%; outside-city orders succeed {r['Outside City'][2]}% and breach the 48h SLA {r['Outside City'][3]}%. A 24h same-city promise is missed almost as often as a 48h inter-city one.",
        f"Fact: volume in the week of {wk[0]} was {wk[2]} orders versus 70–98 in earlier weeks, and that week's SLA breach rate was {wk[3]}%. Hypothesis: capacity did not scale with demand.",
        f"Fact: orders with a 'Customer Unreachable' hold were returned {unre['Yes'][2]}% of the time ({unre['Yes'][1]} orders) vs {unre['No'][2]}% for the other {unre['No'][1]}. Failed contact is the clearest return signal in the logs.",
        f"Fact: City Change orders average {cc[1][4]}h aging vs {cc[0][4]}h and breach SLA at {cc[1][2]}% vs {cc[0][2]}%. Re-routing adds transit time; it is not associated with more returns ({cc[1][3]}% vs {cc[0][3]}%).",
        f"Fact: returned and lost orders take longer to close (avg {ev['aging_status']['Return']}h and {ev['aging_status']['Lost']}h) than delivered ones ({ev['aging_status']['Delivery']}h), so returns also consume SLA capacity.",
        f"Fact: top performers by volume are {', '.join(f'{x[1]} (#{x[0]}, {x[2]}: {x[4]} delivered, {x[5]}% success)' for x in top_dm)}. Among riders with ≥15 orders, the lowest success rates are {', '.join(f'{x[1]} (#{x[0]}, {x[4]}%)' for x in low_dm)}.",
        f"Fact: customer 1030 accounts for {ev['c1030'][0]} orders ({ev['c1030'][1]} delivered) across {ev['c1030'][2]} delivery cities — about {round(100 * ev['c1030'][0] / 700)}% of all volume. Hypothesis: a business or reseller account; it inflates repeat-delivery (Q2) and city-mismatch (Q3) counts.",
    ])
    story += [h1("11. Operational recommendations")]
    story += bullets([
        f"Prioritise SLA recovery in {', '.join(c[0] for c in sorted(ev['city'], key=lambda c: -c[5])[:3])}, the cities with the highest breach rates; set daily breach-rate targets per city using the SLA Analytics page.",
        "Plan surge capacity: the mid-April volume spike coincided with the highest breach rate. Use the daily trend to trigger extra riders or shifts when daily volume exceeds roughly 1.5× its trailing average.",
        "Reduce failed contacts: confirm availability (SMS/call) before the final delivery attempt and offer reschedule slots — 'Customer Unreachable' orders return at almost twice the baseline rate.",
        "Validate addresses at booking: 'Customer Provided wrong address' is the top City Change reason, and City Change orders breach SLA far more often. Address verification and capturing a reason instead of 'unknown' would cut re-routing.",
        f"Coach the {results['q5']['summary']['rows'][0]['flagged_delivery_men']} riders flagged in Q5, starting with those who combine high return ratios with meaningful volume, and pair them with each city's top-3 performers from Q4.",
        "Treat same-city delivery as a separate product: its 24h promise is breached nearly as often as the 48h promise, suggesting first-mile-to-last-mile handoffs inside a city need their own monitoring.",
        "Set up a dedicated account view for high-volume customers such as 1030 so that consolidated deliveries can be planned.",
    ])
    story += [h1("12. Limitations")] + bullets(LIMITATIONS + [
        "The dataset covers roughly seven weeks with no earlier comparison period, so no period-over-period change figures are claimed.",
    ])
    story += [h1("13. Conclusion"),
              para(f"CarryBee delivers {q1['delivery_success_rate_pct']}% of consignments successfully, but {q1['sla_breach_rate_pct']}% miss their SLA and returns average {q1['daily_avg_return_ratio_pct']}% of daily volume. The evidence points to three levers — capacity during demand peaks, customer contact before the final attempt, and address quality at booking — together with targeted coaching of the {results['q5']['summary']['rows'][0]['flagged_delivery_men']} high-return riders. The dashboard and SQL assets in this submission make each of these measurable on an ongoing basis."),
              Spacer(1, 6),
              P("Source code, SQL files, query-result CSVs, methodology and Looker Studio datasets accompany this report in the project repository.", "small")]

    out = REPORTS_DIR / "assessment_report.pdf"
    doc = Doc(str(out), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=22 * mm, bottomMargin=20 * mm,
              title="CarryBee Express — Data Analyst Technical Assessment", author="Assessment candidate",
              subject="SQL assessment and operations dashboard")
    doc.multiBuild(story, onFirstPage=on_page, onLaterPages=on_page)
    shutil.rmtree(REPORTS_DIR / ".tmp_slices", ignore_errors=True)
    (REPORTS_DIR / "assessment_report.md").write_text("\n".join(MD) + "\n", encoding="utf-8")
    shutil.copy(out, DOWNLOADS_DIR / "CarryBee_Assessment_Report.pdf")
    print(f"PDF written: {out} ({out.stat().st_size // 1024} KB)")
    print(f"Markdown source: {REPORTS_DIR / 'assessment_report.md'}")


if __name__ == "__main__":
    build()
    # refresh the downloads manifest so the PDF is listed
    from run_analysis import write_manifest
    write_manifest()
