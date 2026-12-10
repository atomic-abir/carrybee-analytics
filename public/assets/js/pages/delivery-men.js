(function () {
  const { fmt, esc, kpiCard, meter } = CB;
  const C = CBCharts;
  let rows = [];
  let area = "";
  let tbl = null;

  const columns = [
    { key: "delivery_man_id", label: "ID", num: true },
    { key: "delivery_man_name", label: "Name", render: (r) => `<b>${esc(r.delivery_man_name)}</b>` , csv: (r) => r.delivery_man_name },
    { key: "working_area", label: "Working area" },
    { key: "tenure_days", label: "Tenure (d)", num: true },
    { key: "orders", label: "Assigned", num: true, format: fmt.int },
    { key: "delivered", label: "Delivered", num: true, format: fmt.int },
    { key: "returned", label: "Returned", num: true, format: fmt.int },
    { key: "lost", label: "Lost", num: true, format: fmt.int },
    { key: "success_rate", label: "Success rate", num: true, render: (r) => meter(r.success_rate, "var(--success)"), csv: (r) => r.success_rate },
    { key: "return_rate", label: "Return ratio", num: true, format: fmt.pct },
    { key: "breach_rate", label: "SLA breach", num: true, format: fmt.pct },
    { key: "avg_aging", label: "Avg aging (h)", num: true, format: (v) => fmt.num(v, 1) },
    { key: "risk", label: "Risk", render: (r) => CB.riskBadge(r.risk), csv: (r) => r.risk, sortValue: (r) => ({ High: 3, Elevated: 2, Normal: 1 }[r.risk] || 0) },
  ];

  function applyArea() {
    tbl.setRows(area ? rows.filter((r) => r.working_area === area) : rows);
  }

  CB.page({
    id: "delivery-men",
    title: "Delivery Man Performance",
    async init() {
      // Official Q5 table (full scope)
      const q5 = (await CBApi.get("sql-assessment/q5")).data;
      CB.table("q5-table", {
        rows: q5.results.main.rows, pageSize: 10, exportName: "q5_tenure_return_ratio.csv", sort: "return_ratio", dir: "desc",
        toolsHtml: `<span class="badge b-danger badge--plain">${esc(q5.answer[0].value)} flagged</span>`,
        columns: [
          { key: "delivery_man_id", label: "delivery_man_id", num: true },
          { key: "delivery_man_name", label: "delivery_man_name" },
          { key: "working_area", label: "working_area" },
          { key: "tenure_days", label: "tenure_days", num: true },
          { key: "total_orders", label: "total_orders", num: true },
          { key: "returned_orders", label: "returned_orders", num: true },
          { key: "return_ratio", label: "return_ratio (%)", num: true, render: (r) => meter(r.return_ratio, r.return_ratio > 30 ? "var(--danger)" : "var(--warning)"), csv: (r) => r.return_ratio },
        ],
      });
    },
    async load(filters) {
      const d = (await CBApi.get("delivery-men", filters)).data;
      rows = d.rows;
      const s = d.summary;
      document.getElementById("kpis").innerHTML = [
        kpiCard({ label: "Active delivery men", value: fmt.int(s.delivery_men), iconName: "bike", tone: "brand", sub: `of ${s.registered} registered`, tip: "Delivery men with at least one order in scope." }),
        kpiCard({ label: "Assigned orders", value: fmt.int(s.orders), iconName: "package", sub: `${fmt.num(s.delivery_men ? s.orders / s.delivery_men : null, 1)} per active rider` }),
        kpiCard({ label: "Successful deliveries", value: fmt.int(s.delivered), iconName: "package-check", tone: "success", sub: `${fmt.pct(s.success_rate)} success rate` }),
        kpiCard({ label: "Return ratio", value: fmt.num(s.return_rate, 2), unit: "%", iconName: "undo-2", tone: "warning", sub: `${fmt.int(s.returned)} returned`, tip: "Returned ÷ all assigned orders." }),
        kpiCard({ label: "SLA breach rate", value: fmt.num(s.breach_rate, 2), unit: "%", iconName: "alarm-clock-off", tone: "danger" }),
        kpiCard({ label: "Flagged (risk rule)", value: fmt.int(s.high_risk), iconName: "shield-alert", tone: "danger", sub: `avg tenure ${fmt.num(s.avg_tenure, 0)} days`, tip: "Tenure > 30 days and return ratio > 20% within the current filter scope." }),
      ].join("");

      const top = rows.filter((r) => r.orders).slice(0, 15);
      C.create("c-leader", (p) => ({
        type: "bar",
        data: { labels: top.map((r) => `${r.delivery_man_name} #${r.delivery_man_id}`), datasets: [
          C.hbarDataset("Delivered", top.map((r) => r.delivered), p.success, p, { stacked: true }),
          C.hbarDataset("Returned", top.map((r) => r.returned), p.warning, p, { stacked: true }),
          C.hbarDataset("Lost", top.map((r) => r.lost), p.danger, p, { stacked: true }),
        ] },
        options: { indexAxis: "y", interaction: { mode: "index", intersect: false },
          plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { footer: (it) => `${top[it[0].dataIndex].working_area} · ${fmt.pct(top[it[0].dataIndex].success_rate)} success` } } },
          scales: { x: { stacked: true, ...C.countAxis() }, y: { stacked: true, ...C.noGrid } } },
      }));

      const pts = rows.filter((r) => r.orders);
      const groups = [["Normal", "success"], ["Elevated", "warning"], ["High", "danger"]];
      C.create("c-scatter", (p) => ({
        type: "scatter",
        data: { datasets: groups.map(([g, c]) => ({
          label: g, data: pts.filter((r) => r.risk === g).map((r) => ({ x: r.tenure_days, y: r.return_rate, r })),
          backgroundColor: p[c], borderColor: p.surface, borderWidth: 2, pointRadius: 6, pointHoverRadius: 8,
        })) },
        options: {
          plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { label: (c) => { const r = c.raw.r; return ` ${r.delivery_man_name} #${r.delivery_man_id} (${r.working_area}): ${r.tenure_days}d, ${fmt.pct(r.return_rate)} return (${r.returned}/${r.orders})`; } } } },
          scales: { x: { title: { display: true, text: "Tenure (days)" }, beginAtZero: true }, y: { title: { display: true, text: "Return ratio" }, beginAtZero: true, ticks: { callback: (v) => `${v}%` } } },
        },
        plugins: [{
          id: "thresholds",
          afterDraw(chart) {
            const { ctx, chartArea: a, scales: { x, y } } = chart;
            ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = p.text3; ctx.lineWidth = 1;
            const xx = x.getPixelForValue(30), yy = y.getPixelForValue(20);
            ctx.beginPath(); ctx.moveTo(xx, a.top); ctx.lineTo(xx, a.bottom); ctx.moveTo(a.left, yy); ctx.lineTo(a.right, yy); ctx.stroke();
            ctx.setLineDash([]); ctx.fillStyle = p.text2; ctx.font = "11px Inter, sans-serif";
            ctx.fillText("30 days", xx + 4, a.top + 12); ctx.fillText("20%", a.left + 4, yy - 4);
            ctx.restore();
          },
        }],
      }));

      const byCity = {};
      d.top3_by_city.forEach((r) => (byCity[r.delivery_city] ||= []).push(r));
      document.getElementById("top3").innerHTML = Object.keys(byCity).sort().map((city) => `<div class="lb-card"><h4>${esc(city)} <a class="small" href="cities.html?city=${encodeURIComponent(city)}">City ›</a></h4>
        <ul class="rank-list">${byCity[city].map((r) => `<li><span class="rank-num ${r.rnk === 1 ? "r1" : ""}">${r.rnk}</span><div class="grow"><b>${esc(r.delivery_man_name)}</b> <span class="muted">#${r.delivery_man_id}</span></div><span><b>${r.delivered}</b> <span class="muted small">/ ${r.orders}</span></span></li>`).join("")}</ul></div>`).join("") || CB.emptyState();

      const areas = [...new Set(rows.map((r) => r.working_area))].sort();
      tbl = CB.table("dm-table", {
        rows, pageSize: 12, exportName: "carrybee_delivery_personnel_performance.csv", searchPlaceholder: "Search name, ID, area…",
        toolsHtml: `<select class="select" id="area-filter" style="width:auto;height:30px" aria-label="Working area"><option value="">All working areas</option>${areas.map((a) => `<option ${a === area ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>`,
        columns,
      });
      document.getElementById("area-filter").addEventListener("change", (e) => { area = e.target.value; applyArea(); });
      if (area) applyArea();
    },
  });
})();
