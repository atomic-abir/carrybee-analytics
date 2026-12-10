(function () {
  const { fmt, esc, kpiCard } = CB;
  const C = CBCharts;

  function routeCard(r, hours) {
    if (!r) return `<div class="card"><div class="card__body">${CB.emptyState()}</div></div>`;
    return `<div class="card"><div class="card__head"><div><h3>${esc(r.key)} · ${hours}h SLA</h3><p>${fmt.int(r.orders)} orders · avg aging ${fmt.hours(r.avg_aging)}</p></div>
      <span class="badge ${r.breach_rate > 40 ? "b-danger" : "b-warning"} badge--plain">${fmt.pct(r.breach_rate)} breached</span></div>
      <div class="card__body"><div class="grid g-3" style="gap:10px">
        <div><div class="muted small">Compliant</div><div class="kpi__value t-success" style="margin-top:2px">${fmt.int(r.compliant)}</div></div>
        <div><div class="muted small">Breached</div><div class="kpi__value t-danger" style="margin-top:2px">${fmt.int(r.breached)}</div></div>
        <div><div class="muted small">Compliance rate</div><div class="kpi__value" style="margin-top:2px">${fmt.pct(r.compliance_rate)}</div></div>
      </div>
      <div class="kpi__bar" style="height:8px;display:flex;gap:2px;background:transparent"><span style="width:${r.compliance_rate}%;background:var(--success)"></span><span style="width:${r.breach_rate}%;background:var(--danger)"></span></div></div></div>`;
  }

  CB.page({
    id: "sla",
    title: "SLA Analytics",
    async load(filters) {
      const d = (await CBApi.get("sla", filters)).data;
      const k = d.kpis;
      document.getElementById("kpis").innerHTML = [
        kpiCard({ label: "SLA-evaluable orders", value: fmt.int(k.breached + k.compliant), iconName: "list-checks", tone: "brand", tip: "Orders with both pickup and closure timestamps.", sub: `${fmt.int(k.sla_unknown)} unknown / non-evaluable` }),
        kpiCard({ label: "SLA breached", value: fmt.int(k.breached), iconName: "alarm-clock-off", tone: "danger", tip: "Aging hours above 24h (same city) or 48h (outside city)." }),
        kpiCard({ label: "SLA compliance rate", value: fmt.num(k.compliance_rate, 2), unit: "%", iconName: "shield-check", tone: "success", bar: k.compliance_rate, barColor: "var(--success)" }),
        kpiCard({ label: "SLA breach rate", value: fmt.num(k.breach_rate, 2), unit: "%", iconName: "shield-alert", tone: "danger", bar: k.breach_rate, barColor: "var(--danger)" }),
        kpiCard({ label: "Average aging", value: fmt.num(k.avg_aging, 1), unit: "h", iconName: "hourglass", tip: "Mean pickup-to-closure hours." }),
        kpiCard({ label: "Orders in scope", value: fmt.int(k.orders), iconName: "package", sub: `${fmt.int(k.delivered)} delivered · ${fmt.int(k.returned)} returned` }),
      ].join("");
      const same = d.routes.find((r) => r.key === "Same City");
      const out = d.routes.find((r) => r.key === "Outside City");
      document.getElementById("route-cards").innerHTML = routeCard(same, 24) + routeCard(out, 48);

      const cities = d.by_delivery_city;
      C.create("c-city", (p) => ({
        type: "bar",
        data: { labels: cities.map((r) => r.key), datasets: [
          C.hbarDataset("Breached", cities.map((r) => r.breached), p.danger, p, { stacked: true }),
          C.hbarDataset("Compliant", cities.map((r) => r.compliant), p.success, p, { stacked: true }),
        ] },
        options: { indexAxis: "y", interaction: { mode: "index", intersect: false },
          plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { footer: (items) => `Breach rate: ${fmt.pct(cities[items[0].dataIndex].breach_rate)}` } } },
          scales: { x: { stacked: true, ...C.countAxis() }, y: { stacked: true, ...C.noGrid } } },
      }));

      const h = d.aging_histogram;
      C.create("c-hist", (p) => ({
        type: "bar",
        data: { labels: h.map((b) => `${b.bin}–${b.bin + 6}h`), datasets: [
          C.barDataset("Compliant", h.map((b) => b.compliant), p.success, p, { stacked: true, categoryPercentage: 0.92, barPercentage: 1 }),
          C.barDataset("Breached", h.map((b) => b.breached), p.danger, p, { stacked: true, categoryPercentage: 0.92, barPercentage: 1 }),
        ] },
        options: { interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" } },
          scales: { x: { stacked: true, ...C.noGrid, title: { display: true, text: "Aging hours (pickup → closure)" }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 9 } }, y: { stacked: true, ...C.countAxis() } } },
      }));

      C.create("c-daily", (p) => ({
        type: "bar",
        data: { labels: d.daily.map((r) => r.day), datasets: [
          C.barDataset("Compliant", d.daily.map((r) => r.compliant), p.success, p, { stacked: true }),
          C.barDataset("Breached", d.daily.map((r) => r.breached), p.danger, p, { stacked: true }),
        ] },
        options: { interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" } },
          scales: { x: { stacked: true, ...C.noGrid, ticks: { maxTicksLimit: 9, maxRotation: 0 } }, y: { stacked: true, ...C.countAxis() } } },
      }));

      C.create("c-status", (p) => {
        const col = C.STATUS_COLOR(p);
        return {
          type: "bar",
          data: { labels: d.by_status.map((s) => fmt.status(s.key)), datasets: [C.barDataset("Breach rate", d.by_status.map((s) => s.breach_rate), d.by_status.map((s) => col[s.key]), p)] },
          options: { plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${fmt.pct(c.parsed.y)} breached · ${d.by_status[c.dataIndex].breached} of ${d.by_status[c.dataIndex].orders}` } } },
            scales: { y: C.pctAxis(100), x: C.noGrid } },
        };
      });

      C.create("c-rate", (p) => ({
        type: "line",
        data: { labels: d.daily.map((r) => r.day), datasets: [C.lineDataset("Daily breach rate", d.daily.map((r) => r.breach_rate), p.danger, { pointRadius: 2 })] },
        options: { interaction: { mode: "index", intersect: false }, plugins: { legend: { display: false },
          tooltip: { callbacks: { label: (c) => ` ${fmt.pct(c.parsed.y)} (${d.daily[c.dataIndex].breached} of ${d.daily[c.dataIndex].orders})` } } },
          scales: { y: C.pctAxis(100), x: { ...C.noGrid, ticks: { maxTicksLimit: 10, maxRotation: 0 } } } },
      }));

      CB.table("breach-table", {
        rows: d.breached_orders, pageSize: 12, sort: "hours_over", dir: "desc",
        exportName: "carrybee_sla_breached_orders.csv", searchPlaceholder: "Search order, city…",
        onRowClick: (r) => window.CBOrderModal(r.order_id),
        columns: [
          { key: "order_id", label: "Order ID", render: (r) => `<b>${r.order_id}</b>` },
          { key: "order_status", label: "Final status", render: (r) => CB.statusBadge(r.order_status), csv: (r) => r.order_status },
          { key: "pickup_city", label: "Pickup" },
          { key: "delivery_city", label: "Delivery" },
          { key: "route_type", label: "Route" },
          { key: "sla_hours", label: "SLA (h)", num: true },
          { key: "aging_hours", label: "Aging (h)", num: true, format: (v) => fmt.num(v, 2) },
          { key: "hours_over", label: "Over by (h)", num: true, render: (r) => `<b class="t-danger">+${fmt.num(r.hours_over, 2)}</b>`, csv: (r) => r.hours_over },
          { key: "closure_day", label: "Closed" },
          { key: "delivery_man_id", label: "Delivery man", num: true },
        ],
      });
    },
  });
})();
