(function () {
  const { fmt, esc, kpiCard, meter } = CB;
  const C = CBCharts;
  let data = null;
  let matrixMetric = "orders";
  let dim = "delivery";
  let tbl = null;

  const cityCols = (label) => [
    { key: "key", label },
    { key: "orders", label: "Orders", num: true, format: fmt.int },
    { key: "delivered", label: "Delivered", num: true, format: fmt.int },
    { key: "returned", label: "Returned", num: true, format: fmt.int },
    { key: "lost", label: "Lost", num: true, format: fmt.int },
    { key: "success_rate", label: "Success rate", num: true, render: (r) => meter(r.success_rate, "var(--success)"), csv: (r) => r.success_rate },
    { key: "return_rate", label: "Return ratio", num: true, format: fmt.pct },
    { key: "breached", label: "SLA breached", num: true, format: fmt.int },
    { key: "breach_rate", label: "Breach rate", num: true, format: fmt.pct },
    { key: "avg_aging", label: "Avg aging (h)", num: true, format: (v) => fmt.num(v, 1) },
  ];

  function hbar(id, rows, value, color, label, axis) {
    C.create(id, (p) => ({
      type: "bar",
      data: { labels: rows.map((r) => r.key), datasets: [C.hbarDataset(label, rows.map(value), typeof color === "function" ? color(p) : color, p)] },
      options: {
        indexAxis: "y",
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${label}: ${axis === "pct" ? fmt.pct(c.parsed.x) : axis === "h" ? fmt.hours(c.parsed.x) : fmt.int(c.parsed.x)} · ${fmt.int(rows[c.dataIndex].orders)} orders` } } },
        scales: { x: axis === "pct" ? { beginAtZero: true, ticks: { callback: (v) => `${v}%` } } : { beginAtZero: true }, y: C.noGrid },
        onClick: (_, els) => { if (els.length) openCity(rows[els[0].index].key); },
        onHover: (e, els) => { e.native.target.style.cursor = els.length ? "pointer" : "default"; },
      },
    }));
  }

  function renderMatrix() {
    const m = data.matrix;
    const cell = Object.fromEntries(m.cells.map((c) => [`${c.pickup_city}|${c.delivery_city}`, c]));
    const vals = m.cells.map((c) => c[matrixMetric]);
    const max = Math.max(...vals, 1);
    const min = matrixMetric === "success_rate" ? Math.min(...vals) : 0;
    const ramp = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
    const color = (v) => ramp[Math.min(ramp.length - 1, Math.floor(((v - min) / Math.max(1e-9, max - min)) * (ramp.length - 1) + 1e-9))];
    const ink = (v) => (((v - min) / Math.max(1e-9, max - min)) > 0.5 ? "#fff" : "#0F172A");
    document.getElementById("matrix").innerHTML = `<table><thead><tr><th></th>${m.cities.map((c) => `<th class="col">${esc(c)}</th>`).join("")}</tr></thead><tbody>
      ${m.cities.map((pc) => `<tr><th class="row">${esc(pc)}</th>${m.cities.map((dc) => {
        const c = cell[`${pc}|${dc}`];
        if (!c) return `<td class="empty" title="${esc(pc)} → ${esc(dc)}: no orders">·</td>`;
        const v = c[matrixMetric];
        return `<td style="background:${color(v)};color:${ink(v)}" title="${esc(pc)} → ${esc(dc)}: ${c.orders} orders, ${fmt.pct(c.success_rate)} success, ${c.breached} SLA breaches">${matrixMetric === "orders" ? v : Math.round(v)}</td>`;
      }).join("")}</tr>`).join("")}</tbody></table>
      <div class="legend-scale"><span>${matrixMetric === "orders" ? "Fewer orders" : `${fmt.pct(min, 0)}`}</span><span class="ramp" style="background:linear-gradient(90deg,${ramp.join(",")})"></span><span>${matrixMetric === "orders" ? `${max} orders` : `${fmt.pct(max, 0)} success`}</span><span class="muted">· diagonal = same-city routes</span></div>`;
  }

  async function openCity(city) {
    const box = document.getElementById("city-detail");
    document.getElementById("city-select").value = city || "";
    if (!city) { box.hidden = true; return; }
    box.hidden = false;
    box.innerHTML = `<div class="card__body">${CB.skeleton(260)}</div>`;
    box.scrollIntoView({ behavior: window.CB_SCREENSHOT ? "auto" : "smooth", block: "start" });
    const url = new URL(location.href); url.searchParams.set("city", city); history.replaceState(null, "", url);
    try {
      const d = (await CBApi.get(`cities/${encodeURIComponent(city)}`, CBFilters.get())).data;
      const s = d.summary;
      box.innerHTML = `
        <div class="card__head"><div><h3>${esc(city)} — delivery city detail</h3><p>Orders delivered to ${esc(city)} in the current filter scope · as pickup city: ${fmt.int(d.as_pickup.orders)} orders, ${fmt.pct(d.as_pickup.success_rate)} success</p></div>
          <div class="card__tools"><button class="btn btn--sm" id="close-city">${CB.icon("x")}Close</button></div></div>
        <div class="card__body">
          <div class="grid kpi-grid kpi-grid--6">
            ${kpiCard({ label: "Orders", value: fmt.int(s.orders), iconName: "package", tone: "brand" })}
            ${kpiCard({ label: "Success rate", value: fmt.num(s.success_rate, 2), unit: "%", iconName: "target", tone: "success", bar: s.success_rate, barColor: "var(--success)" })}
            ${kpiCard({ label: "Return ratio", value: fmt.num(s.return_rate, 2), unit: "%", iconName: "undo-2", tone: "warning" })}
            ${kpiCard({ label: "SLA breached", value: fmt.int(s.breached), iconName: "alarm-clock-off", tone: "danger", sub: `${fmt.pct(s.breach_rate)} breach rate` })}
            ${kpiCard({ label: "Avg aging", value: fmt.num(s.avg_aging, 1), unit: "h", iconName: "hourglass" })}
            ${kpiCard({ label: "Lost", value: fmt.int(s.lost), iconName: "package-x", tone: "danger" })}
          </div>
          <div class="grid g-2-1" style="margin-top:16px">
            <div><h4 class="sub-h mt-0">Daily orders closed</h4><div class="chart-box chart-box--sm"><canvas id="c-city-daily"></canvas></div></div>
            <div><h4 class="sub-h mt-0">Top pickup sources</h4><div class="chart-box chart-box--sm"><canvas id="c-city-src"></canvas></div></div>
          </div>
          <h4 class="sub-h">Delivery men serving ${esc(city)}</h4>
          <div id="city-dm"></div>
        </div>`;
      document.getElementById("close-city").addEventListener("click", () => { openCity(""); const u = new URL(location.href); u.searchParams.delete("city"); history.replaceState(null, "", u); });
      C.create("c-city-daily", (p) => ({
        type: "bar",
        data: { labels: d.daily.map((r) => r.day), datasets: [
          C.barDataset("Delivered", d.daily.map((r) => r.delivered), p.success, p, { stacked: true }),
          C.barDataset("Returned", d.daily.map((r) => r.returned), p.warning, p, { stacked: true }),
          C.barDataset("Lost", d.daily.map((r) => r.lost), p.danger, p, { stacked: true }),
        ] },
        options: { interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" } }, scales: { x: { stacked: true, ...C.noGrid, ticks: { maxTicksLimit: 8, maxRotation: 0 } }, y: { stacked: true, ...C.countAxis() } } },
      }));
      const src = d.sources.slice(0, 8);
      C.create("c-city-src", (p) => ({
        type: "bar",
        data: { labels: src.map((r) => r.key), datasets: [C.hbarDataset("Orders", src.map((r) => r.orders), p.series[0], p)] },
        options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: C.countAxis(), y: C.noGrid } },
      }));
      CB.table("city-dm", {
        rows: d.delivery_men, pageSize: 8, exportName: `carrybee_${city}_delivery_men.csv`, sort: "delivered", dir: "desc",
        columns: [
          { key: "delivery_man_id", label: "ID", num: true },
          { key: "delivery_man_name", label: "Name" },
          { key: "orders", label: "Orders", num: true, format: fmt.int },
          { key: "delivered", label: "Delivered", num: true, format: fmt.int },
          { key: "returned", label: "Returned", num: true, format: fmt.int },
          { key: "success_rate", label: "Success", num: true, format: fmt.pct },
          { key: "breach_rate", label: "SLA breach", num: true, format: fmt.pct },
        ],
      });
      CB.refreshIcons();
    } catch (e) {
      box.innerHTML = CB.errorState(e.message);
      CB.refreshIcons();
    }
  }

  function renderTable() {
    const rows = dim === "delivery" ? data.by_delivery_city : data.by_pickup_city;
    const host = document.getElementById("city-table");
    tbl = CB.table(host, {
      rows, pageSize: 12, sort: "orders", dir: "desc",
      exportName: `carrybee_${dim}_city_performance.csv`, searchPlaceholder: "Search city…",
      columns: cityCols(dim === "delivery" ? "Delivery city" : "Pickup city"),
      onRowClick: dim === "delivery" ? (r) => openCity(r.key) : null,
    });
  }

  document.addEventListener("click", (e) => {
    const mt = e.target.closest("#matrix-tabs .tab");
    if (mt && data) { document.querySelectorAll("#matrix-tabs .tab").forEach((t) => t.classList.toggle("active", t === mt)); matrixMetric = mt.dataset.metric; renderMatrix(); }
    const dt = e.target.closest("#dim-tabs .tab");
    if (dt && data) { document.querySelectorAll("#dim-tabs .tab").forEach((t) => t.classList.toggle("active", t === dt)); dim = dt.dataset.dim; renderTable(); }
  });

  CB.page({
    id: "cities",
    title: "City Performance",
    async init() {
      const sel = document.getElementById("city-select");
      sel.innerHTML += CBFilters.options().cities.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
      sel.addEventListener("change", () => openCity(sel.value));
    },
    async load(filters) {
      data = (await CBApi.get("cities", filters)).data;
      const d = data;
      const all = d.by_delivery_city;
      const tot = all.reduce((a, r) => ({ o: a.o + r.orders, d: a.d + r.delivered }), { o: 0, d: 0 });
      const best = d.top[0], worst = d.bottom[0];
      document.getElementById("kpis").innerHTML = [
        kpiCard({ label: "Delivery cities in scope", value: fmt.int(all.length), iconName: "map-pin", tone: "brand", sub: `${fmt.int(d.by_pickup_city.length)} pickup cities` }),
        kpiCard({ label: "Network success rate", value: fmt.num(tot.o ? (100 * tot.d) / tot.o : null, 2), unit: "%", iconName: "target", tone: "success", sub: `${fmt.int(tot.d)} of ${fmt.int(tot.o)} delivered` }),
        kpiCard({ label: "Best delivery city", value: best ? esc(best.key) : "—", iconName: "trending-up", tone: "success", sub: best ? `${fmt.pct(best.success_rate)} success · ${best.orders} orders` : "", tip: "Highest delivery success rate among cities with ≥ 20 orders in scope." }),
        kpiCard({ label: "Weakest delivery city", value: worst ? esc(worst.key) : "—", iconName: "trending-down", tone: "danger", sub: worst ? `${fmt.pct(worst.success_rate)} success · ${worst.orders} orders` : "", tip: "Lowest delivery success rate among cities with ≥ 20 orders in scope." }),
      ].join("");

      const byOrders = [...all].sort((a, b) => b.orders - a.orders);
      C.create("c-orders", (p) => ({
        type: "bar",
        data: { labels: byOrders.map((r) => r.key), datasets: [
          C.hbarDataset("Delivered", byOrders.map((r) => r.delivered), p.success, p, { stacked: true }),
          C.hbarDataset("Returned", byOrders.map((r) => r.returned), p.warning, p, { stacked: true }),
          C.hbarDataset("Lost", byOrders.map((r) => r.lost), p.danger, p, { stacked: true }),
        ] },
        options: { indexAxis: "y", interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" } },
          scales: { x: { stacked: true, ...C.countAxis() }, y: { stacked: true, ...C.noGrid } },
          onClick: (_, els) => { if (els.length) openCity(byOrders[els[0].index].key); } },
      }));
      hbar("c-return", [...all].sort((a, b) => b.return_rate - a.return_rate), (r) => r.return_rate, (p) => p.warning, "Return ratio", "pct");
      hbar("c-breach", [...all].sort((a, b) => b.breached - a.breached), (r) => r.breached, (p) => p.danger, "SLA breached", "count");
      hbar("c-aging", [...all].sort((a, b) => b.avg_aging - a.avg_aging), (r) => r.avg_aging, (p) => p.series[0], "Avg aging", "h");
      const pk = [...d.by_pickup_city].sort((a, b) => b.success_rate - a.success_rate);
      C.create("c-pickup", (p) => ({
        type: "bar",
        data: { labels: pk.map((r) => r.key), datasets: [C.barDataset("Success rate", pk.map((r) => r.success_rate), p.series[0], p)] },
        options: { plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${fmt.pct(c.parsed.y)} success · ${pk[c.dataIndex].orders} orders picked up` } } },
          scales: { y: C.pctAxis(100), x: { ...C.noGrid, ticks: { maxRotation: 45, autoSkip: false } } } },
      }));

      const li = (r, i, good) => `<li><span class="rank-num ${i === 0 && good ? "r1" : ""}">${i + 1}</span><div class="grow"><b>${esc(r.key)}</b><div class="muted">${fmt.int(r.orders)} orders · ${fmt.pct(r.return_rate)} returns</div></div><b class="${good ? "t-success" : "t-danger"}">${fmt.pct(r.success_rate)}</b></li>`;
      document.getElementById("topbottom").innerHTML = `<h4 class="sub-h mt-0">Top 3</h4><ul class="rank-list">${d.top.map((r, i) => li(r, i, true)).join("")}</ul>
        <h4 class="sub-h">Bottom 3</h4><ul class="rank-list">${d.bottom.map((r, i) => li(r, i, false)).join("")}</ul>`;

      CB.table("route-table", {
        rows: d.routes, searchable: false, pageSize: 5,
        columns: [
          { key: "key", label: "Route type", render: (r) => `<b>${esc(r.key)}</b> <span class="muted">(${r.key === "Same City" ? "24h" : "48h"} SLA)</span>` },
          ...cityCols("").slice(1),
        ],
      });
      renderMatrix();
      renderTable();
      const wanted = new URLSearchParams(location.search).get("city");
      if (wanted) openCity(wanted);
    },
  });
})();
