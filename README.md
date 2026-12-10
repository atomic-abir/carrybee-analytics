# CarryBee Express — Operations Intelligence

Data Analyst Technical Assessment for CarryBee Express Ltd. (a fictitious case study). It has two parts:

- **Task 1 — SQL assessment.** Six questions answered in SQLite. Every query was executed and then re-verified independently in pandas against the original Excel files.
- **Task 2 — Operations dashboard.** An 11-page web dashboard (HTML/CSS/vanilla JS and Chart.js) on a read-only Flask/SQLite API. The repository also includes Looker Studio datasets and a build guide for the official BI deliverable.

> **Live dashboard:** https://carrybee-analytics.vercel.app (Vercel). Looker Studio report: pending publication.

## Answers (from the provided data)

| # | Question | Answer |
|---|---|---|
| Q1 | Delivery success rate · daily average return ratio · SLA breaches | **67.57%** · **28.55%** (51 closure days; overall return rate 26.86%) · **282** orders (40.29%) |
| Q2 | Customers with more than one delivered order in the last 7 days | **22** (window 2026-04-15 → 2026-04-21, anchored on the latest closure date) |
| Q3 | Customers delivered to a city other than their registered address city | **66** customers (112 customer–city pairs) |
| Q4 | Top 3 delivery men per delivery_city by delivered orders | 36 rows (12 cities × 3); highest is lybd #529, 41 in Sylhet |
| Q5 | Tenure > 30 days and return ratio > 20% | **32 of 48** delivery men |
| Q6 | City Change orders · returned · SLA breached | **111** · **26** (23.42%) · **67** |

Assumptions are documented in each `sql/q*.sql` header, in `reports/methodology.md` and in the PDF report.
Some assumptions matter for the answers:
- `order_delivery_date` is the closure time for every outcome. It was verified against the terminal log for 100% of orders.
- 'Lost' orders stay in every denominator.
- An order breaches SLA only when its aging is strictly greater than the threshold. The comparison uses whole seconds, so floating-point error cannot affect the boundary.

## Project structure

```
api/index.py            Vercel serverless entry (WSGI app, API only)
backend/                Flask app: routes, analytics queries, filters, validation, SQL-assessment runner
sql/                    schema.sql (tables + views) and q1…q6 query files, all_queries.sql
public/                 Frontend: 11 HTML pages, assets/css, assets/js, vendored Chart.js + Lucide, downloads/
scripts/                Data pipeline, analysis, validation, screenshots, e2e checks, PDF, Looker export
tests/                  pytest: API, filters, security, exports, SQL edge cases
data/carrybee_public.db Sanitized SQLite DB (committed; the only DB used at runtime)
reports/                PDF + Markdown report, methodology, query results, screenshots, validation results
looker_studio/          Looker Studio CSVs + LOOKER_STUDIO_GUIDE.md
```

The following are excluded from Git by `.gitignore`:
- `data/raw/`: the original Excel files and brief.
- `data/carrybee.db`: the full database, which contains customer names and addresses.
- `data/processed/`
- virtual environments

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python run.py                     # http://127.0.0.1:5000
```

The committed `data/carrybee_public.db` is enough to run the dashboard. To rebuild everything from the original files, put the four Excel files in `data/raw/` and run:

```bash
cd scripts
python inspect_data.py        # profile → data/processed/data_profile_raw.json
python clean_data.py          # cleaning rules + log → data/processed/
python build_database.py      # full + sanitized SQLite DBs (schema, views, FK checks)
python run_analysis.py        # Q1–Q6 on both DBs (asserted equal), result CSVs, downloads, manifest
python validate_results.py    # independent pandas re-computation (22 checks)
python export_looker.py       # Looker Studio CSVs
python capture_screenshots.py --full      # needs `python run.py` running and Chrome installed
python generate_report.py     # PDF + Markdown report
cd .. && pytest               # 55 tests
python scripts/e2e_check.py   # 19 browser checks (server must be running)
```

## API (read-only, GET only)

All responses use the shape `{"status": "success", "data": …, "meta": …}`. Errors return `{"status": "error", "message": …}` with status 400, 404 or 405.

| Endpoint | Purpose |
|---|---|
| `/api/health` | Health and DB status |
| `/api/metadata` | Data range, definitions, assumptions, limitations, data dictionary |
| `/api/filters` | Valid filter values (cities, statuses, delivery men, date range) |
| `/api/overview` | KPIs, daily trend, status mix, city/route summaries, generated insights |
| `/api/cities`, `/api/cities/<city>` | City performance, origin→destination matrix, city drill-down |
| `/api/sla` | SLA KPIs, by city/route, aging histogram, breached orders |
| `/api/delivery-men` | Personnel performance, tenure, risk flags, top 3 per city |
| `/api/customers` | Customer activity (IDs only) plus the official Q2/Q3 results |
| `/api/city-changes` | City Change analysis plus the official Q6 results |
| `/api/orders`, `/api/orders/<id>` | Paginated, sortable, searchable orders; one order with its log timeline |
| `/api/sql-assessment`, `/api/sql-assessment/<q1…q6>` | Questions, SQL text, executed results, interpretation |
| `/api/data-quality` | Profiling and cleaning log |
| `/api/export?dataset=…` | CSV: `orders`, `cities`, `pickup-cities`, `sla`, `delivery-men`, `city-changes`, `q<N>-<result>` |

Global filter parameters (validated against the data, with parameterized SQL):
- `date_from`, `date_to` (closure date)
- `pickup_city`, `delivery_city`
- `status` (Delivery, Return or Lost)
- `delivery_man`
- `route` (same or outside)
- `sla` (breached or compliant)

The official SQL answers are always computed over the full dataset, as the questions define them.

## Security and privacy

- **No arbitrary SQL.** The API executes only the predefined queries in `backend/` and `sql/`. The database is opened read-only (`mode=ro`, `PRAGMA query_only`).
- **Injection and XSS.** All user input is validated (whitelisted sort columns and dimensions, domain-checked filters, bounded pagination) and bound as SQL parameters. The frontend escapes every value before inserting it into the DOM.
- **Security headers.** Responses send `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` and a Content Security Policy.
- **Personal data.** The deployed database replaces customer names with `Customer <id>` and keeps only the city part of each address. The source data contains no phone numbers. Delivery men appear by the short codes used in the source data, because Q4 and Q5 require them.
- **No secrets or login.** The app is a public, read-only dashboard.

## Deploy to Vercel

`vercel.json` serves `public/` as static files and rewrites `/api/*` to the Flask function in `api/index.py`. That function bundles `data/carrybee_public.db`, `sql/` and `backend/`. The runtime needs only `flask` (`requirements.txt`).

1. Push the repository to GitHub. Check that `data/raw/` and `data/carrybee.db` are **not** committed.
2. On vercel.com: **Add New → Project → Import** the repository, keep the defaults, then **Deploy**. With the CLI instead: `npm i -g vercel && vercel --prod`.
3. Open `https://<project>.vercel.app/api/health` and the dashboard pages to confirm they work.
4. Put the real URL in the PDF: `set DASHBOARD_URL=https://…` (PowerShell: `$env:DASHBOARD_URL="https://…"`), then run `python scripts/generate_report.py`.

## Looker Studio (official Task 2 BI deliverable)

Follow `looker_studio/LOOKER_STUDIO_GUIDE.md`. It covers:
- data sources
- calculated fields with expected check values
- a 3-page layout
- the steps to share the report publicly

After publishing, set `LOOKER_STUDIO_URL` and regenerate the PDF.

## Animations

`public/assets/css/motion.css` and `public/assets/js/motion.js` add motion without changing the design. They use plain CSS and JavaScript, with no libraries.

- **Entrances:** pages fade in, sections rise in turn, KPI cards stagger in, and sections further down reveal as you scroll.
- **Numbers and charts:** KPI numbers count up, and charts animate in when they come into view. Filter or theme changes update charts and KPIs in place.
- **Interactions:** buttons press, cards lift slightly on hover, the sidebar collapses smoothly, modals and toasts fade, and light/dark mode cross-fades.
- **Accessibility:** `prefers-reduced-motion` turns all of it off. Nothing is hidden if JavaScript fails, and finished animations are released so pages render exactly as before.

## Verification status

- `scripts/validate_results.py`: **22/22** SQL answers match an independent pandas computation from the raw Excel files.
- `pytest`: **55 passed**. Covers every endpoint, filter consistency across endpoints, validation errors, SQL injection, read-only methods, no PII in the public DB, and exports. SQL edge cases: exactly 24h/48h, 7-day window edges, tenure of exactly 30 days, and an order with two City Change events.
- `scripts/e2e_check.py`: **19/19** browser checks in Chrome:
  - filters apply and persist
  - theme persists
  - search, sort, modal and CSV export work
  - mobile drawer works
  - 65 links checked, none broken
  - no JavaScript errors
- `scripts/motion_check.py`: **32/32** checks on the animation layer and logo, run with animations on:
  - every page in light and dark, with no JavaScript errors
  - KPI counters end on exactly the rendered values
  - nothing is left hidden after scrolling, every chart is built, and nothing keeps animating once a page is idle
  - theme switch, filter updates, sidebar collapse, modal, mobile drawer and reduced-motion mode
- Screenshots: all 11 pages captured in light and dark at 1440 px, and at 1920, 1024, 768 and 390 px, with no console errors and no horizontal overflow.

## Limitations

- The data covers about seven historical weeks of closed orders. There is no live feed and no earlier period to compare against.
- There are no return or loss reason codes. Explanations in the insights are labelled as hypotheses.
- Order logs record each City Change once per order. The SQL still handles repeated events, which is tested.
- The logo image was supplied by the project author. This is an independent assessment project, not an official CarryBee product.
