(function () {
  const { fmt, esc, icon } = CB;
  const C = CBCharts;

  /* Safe SQL highlighter: tokenizes the raw text, escapes every token, then wraps it. */
  const KW = new Set("SELECT FROM WHERE AND OR NOT IN AS ON JOIN LEFT INNER CROSS GROUP BY ORDER HAVING WITH CASE WHEN THEN ELSE END DISTINCT LIMIT OFFSET DESC ASC OVER PARTITION UNION ALL IS NULL LIKE BETWEEN CAST INTEGER REAL TEXT".split(" "));
  const FN = new Set("COUNT SUM AVG MIN MAX ROUND DATE JULIANDAY TRIM SUBSTR INSTR LOWER UPPER LENGTH REPLACE COALESCE GROUP_CONCAT ROW_NUMBER DENSE_RANK RANK".split(" "));
  const TOKEN = /(--[^\n]*)|('(?:[^']|'')*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)|([\s\S])/g;
  function highlight(sql) {
    let out = "";
    sql.replace(TOKEN, (m, cm, str, num, word, other) => {
      if (cm) out += `<span class="cm">${esc(cm)}</span>`;
      else if (str) out += `<span class="str">${esc(str)}</span>`;
      else if (num) out += `<span class="num">${num}</span>`;
      else if (word) {
        const u = word.toUpperCase();
        out += KW.has(u) ? `<span class="kw">${esc(word)}</span>` : FN.has(u) ? `<span class="fn">${esc(word)}</span>` : esc(word);
      } else out += esc(other);
      return m;
    });
    return out;
  }

  function resultTable(id, rs) {
    CB.table(id, {
      rows: rs.rows, pageSize: 10, searchable: rs.rows.length > 10,
      columns: rs.columns.map((c) => ({ key: c, label: c, num: rs.rows.length && typeof rs.rows[0][c] === "number" })),
    });
  }

  function chartFor(q) {
    const r = q.results;
    if (q.id === "q1") {
      const d = r.daily_return_ratio.rows;
      const avg = r.main.rows[0].daily_avg_return_ratio_pct;
      C.create("chart-q1", (p) => ({
        type: "bar",
        data: { labels: d.map((x) => x.closure_day), datasets: [
          C.barDataset("Daily return ratio", d.map((x) => x.return_ratio_pct), p.warning, p),
          { ...C.lineDataset(`Daily average (${avg}%)`, d.map(() => avg), p.text2, { borderDash: [5, 4], borderWidth: 1.5 }), type: "line" },
        ] },
        options: { interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" },
          tooltip: { callbacks: { label: (c) => c.datasetIndex === 0 ? ` ${fmt.pct(c.parsed.y)} (${d[c.dataIndex].returned_orders}/${d[c.dataIndex].closed_orders})` : ` Average ${avg}%` } } },
          scales: { y: C.pctAxis(100), x: { ...C.noGrid, ticks: { maxTicksLimit: 10, maxRotation: 0 } } } },
      }));
    } else if (q.id === "q4") {
      const rows = r.main.rows;
      const cities = [...new Set(rows.map((x) => x.delivery_city))];
      C.create("chart-q4", (p) => ({
        type: "bar",
        data: { labels: cities, datasets: [1, 2, 3].map((rank) => C.barDataset(`Rank ${rank}`, cities.map((c) => rows.find((x) => x.delivery_city === c && x.city_rank === rank)?.total_delivered_orders ?? null), p.series[rank - 1], p)) },
        options: { interaction: { mode: "index", intersect: false },
          plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { label: (c) => { const x = rows.find((y) => y.delivery_city === cities[c.dataIndex] && y.city_rank === c.datasetIndex + 1); return x ? ` #${x.city_rank} ${x.delivery_man_name} (${x.delivery_man_id}): ${x.total_delivered_orders} delivered` : ""; } } } },
          scales: { x: { ...C.noGrid, ticks: { autoSkip: false, maxRotation: 45 } }, y: C.countAxis() } },
      }));
    } else if (q.id === "q5") {
      const rows = r.main.rows;
      C.create("chart-q5", (p) => ({
        type: "bar",
        data: { labels: rows.map((x) => `${x.delivery_man_name} #${x.delivery_man_id}`), datasets: [C.barDataset("Return ratio", rows.map((x) => x.return_ratio), rows.map((x) => (x.return_ratio > 30 ? p.danger : p.warning)), p)] },
        options: { plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${fmt.pct(c.parsed.y)} · ${rows[c.dataIndex].returned_orders}/${rows[c.dataIndex].total_orders} orders · ${rows[c.dataIndex].tenure_days} days tenure` } } },
          scales: { y: C.pctAxis(100), x: { ...C.noGrid, ticks: { autoSkip: false, maxRotation: 60, font: { size: 10 } } } } },
      }));
    } else if (q.id === "q6") {
      const rows = r.reason_distribution.rows;
      C.create("chart-q6", (p) => ({
        type: "bar",
        data: { labels: rows.map((x) => x.city_change_reason), datasets: [
          C.hbarDataset("Not returned", rows.map((x) => x.orders - x.returned), p.series[0], p, { stacked: true }),
          C.hbarDataset("Returned", rows.map((x) => x.returned), p.warning, p, { stacked: true }),
        ] },
        options: { indexAxis: "y", interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" },
          tooltip: { callbacks: { footer: (it) => `Return rate ${fmt.pct(rows[it[0].dataIndex].return_rate_pct)}` } } },
          scales: { x: { stacked: true, ...C.countAxis() }, y: { stacked: true, ...C.noGrid } } },
      }));
    } else if (q.id === "q2") {
      const rows = r.customer_list.rows;
      C.create("chart-q2", (p) => ({
        type: "bar",
        data: { labels: rows.map((x) => `C-${x.customer_id}`), datasets: [C.barDataset("Delivered orders in window", rows.map((x) => x.delivered_orders), p.series[0], p)] },
        options: { plugins: { legend: { display: false } }, scales: { y: C.countAxis(), x: { ...C.noGrid, ticks: { autoSkip: false, maxRotation: 60, font: { size: 10 } } } } },
      }));
    } else if (q.id === "q3") {
      const agg = {};
      r.mismatch_detail.rows.forEach((x) => { agg[x.actual_delivery_city] = (agg[x.actual_delivery_city] || 0) + x.mismatched_deliveries; });
      const rows = Object.entries(agg).sort((a, b) => b[1] - a[1]);
      C.create("chart-q3", (p) => ({
        type: "bar",
        data: { labels: rows.map((x) => x[0]), datasets: [C.hbarDataset("Mismatched deliveries", rows.map((x) => x[1]), p.series[0], p)] },
        options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: C.countAxis(), y: C.noGrid } },
      }));
    }
  }

  const CHART_TITLE = {
    q1: "Daily return ratio by closure day (the values averaged in the answer)",
    q2: "Delivered orders per qualifying customer in the window",
    q3: "Mismatched deliveries by actual delivery city",
    q4: "City-wise leaderboard: delivered orders of ranks 1–3",
    q5: "Return ratio of flagged delivery men",
    q6: "City Change reasons and returns",
  };

  function render(q) {
    const sets = Object.entries(q.results);
    return `<section class="card q-card" id="${q.id}">
      <div class="q-head" role="button" tabindex="0" aria-expanded="false">
        <span class="q-num">Q${q.number}</span>
        <div><h3>${esc(q.title)}</h3><p>${q.answer.map((a) => `${esc(a.label)}: <b>${esc(a.value)}</b>`).join(" · ")}</p></div>
        <span class="chev">${icon("chevron-down")}</span>
      </div>
      <div class="q-body">
        <div class="answers">${q.answer.map((a) => `<div class="answer"><span>${esc(a.label)}</span><b>${esc(a.value)}</b></div>`).join("")}</div>
        <div class="grid g-2" style="margin-top:16px">
          <div class="prose"><h4 class="sub-h mt-0">Original question</h4><p>${esc(q.question)}</p>
            <h4 class="sub-h">Business objective</h4><p>${esc(q.objective)}</p></div>
          <div class="prose"><h4 class="sub-h mt-0">Methodology</h4><ul>${q.methodology.map((m) => `<li>${esc(m)}</li>`).join("")}</ul></div>
        </div>
        <h4 class="sub-h" style="display:flex;justify-content:space-between;align-items:center">SQL query <span style="display:flex;gap:6px">
          <button class="btn btn--sm" data-copy="${q.id}">${icon("copy")}Copy SQL</button>
          <a class="btn btn--sm" href="assets/downloads/${esc(q.file)}" download>${icon("download")}Download .sql</a></span></h4>
        <pre class="code" id="sql-${q.id}">${highlight(q.sql)}</pre>
        <h4 class="sub-h">Actual query results</h4>
        ${sets.map(([name, rs]) => `<div class="card" style="margin-top:10px"><div class="card__head"><div><h3 class="mono" style="font-size:13px">${esc(name)}</h3><p>${rs.rows.length} row(s)</p></div>
          <div class="card__tools"><a class="btn btn--sm" href="${CBApi.exportUrl(`${q.id}-${name}`)}">${icon("download")}CSV</a></div></div>
          <div class="card__body card__body--flush" id="rs-${q.id}-${name}"></div></div>`).join("")}
        <h4 class="sub-h">Visualization</h4>
        <div class="card"><div class="card__head"><div><h3>${esc(CHART_TITLE[q.id])}</h3></div></div><div class="card__body"><div class="chart-box chart-box--lg"><canvas id="chart-${q.id}"></canvas></div></div></div>
        <div class="grid g-2" style="margin-top:6px">
          <div class="prose"><h4 class="sub-h">Assumptions</h4><ul>${q.assumptions.map((a) => `<li>${esc(a)}</li>`).join("")}</ul></div>
          <div class="prose"><h4 class="sub-h">Business interpretation</h4><ul>${q.insights.filter(Boolean).map((a) => `<li>${esc(a)}</li>`).join("")}</ul></div>
        </div>
      </div></section>`;
  }

  function open(card, state) {
    const willOpen = state ?? !card.classList.contains("open");
    card.classList.toggle("open", willOpen);
    card.querySelector(".q-head").setAttribute("aria-expanded", String(willOpen));
    if (willOpen && !card.dataset.drawn) {
      card.dataset.drawn = "1";
      const q = window.__questions.find((x) => x.id === card.id);
      Object.entries(q.results).forEach(([name, rs]) => resultTable(`rs-${q.id}-${name}`, rs));
      chartFor(q);
      CB.refreshIcons();
    }
  }

  CB.page({
    id: "sql",
    title: "SQL Assessment",
    section: "Assessment",
    filters: false,
    async load() {
      const res = await CBApi.get("sql-assessment");
      const qs = res.data;
      window.__questions = qs;
      CB.table("summary", {
        rows: qs.flatMap((q) => q.answer.map((a) => ({ q: `Q${q.number}`, title: q.title, metric: a.label, value: a.value }))),
        searchable: false, pageSize: 20,
        columns: [
          { key: "q", label: "#", sortable: false, render: (r) => `<b>${r.q}</b>` },
          { key: "title", label: "Question", sortable: false },
          { key: "metric", label: "Metric", sortable: false },
          { key: "value", label: "Result", sortable: false, render: (r) => `<b>${esc(r.value)}</b>` },
        ],
      });
      const box = document.getElementById("questions");
      box.innerHTML = qs.map(render).join("");
      box.querySelectorAll(".q-card").forEach((card) => {
        const head = card.querySelector(".q-head");
        head.addEventListener("click", () => open(card));
        head.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(card); } });
      });
      box.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async (e) => {
        e.stopPropagation();
        const q = qs.find((x) => x.id === b.dataset.copy);
        try { await navigator.clipboard.writeText(q.sql); CB.toast(`Q${q.number} SQL copied`, "success"); }
        catch { CB.toast("Copy failed — select the text manually", "error"); }
      }));
      let all = false;
      document.getElementById("expand-all").addEventListener("click", () => {
        all = !all;
        box.querySelectorAll(".q-card").forEach((c) => open(c, all));
      });
      const hash = location.hash.replace("#", "");
      const target = box.querySelector(`#${CSS.escape(hash || "q1")}`);
      if (window.CB_SCREENSHOT && !hash) { box.querySelectorAll(".q-card").forEach((c, i) => open(c, i === 0)); }
      else if (target) { open(target, true); if (hash) target.scrollIntoView({ block: "start" }); }
    },
  });
})();
