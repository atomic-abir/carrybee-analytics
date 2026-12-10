(function () {
  const { fmt, esc, kpiCard } = CB;
  const C = CBCharts;

  CB.page({
    id: "city-changes",
    title: "City Change Analysis",
    async load(filters) {
      const d = (await CBApi.get("city-changes", filters)).data;
      const s = d.summary, n = d.comparison;
      document.getElementById("kpis").innerHTML = [
        kpiCard({ label: "City Change orders", value: fmt.int(s.orders), iconName: "shuffle", tone: "brand", tip: "Distinct orders with a City Change log event." }),
        kpiCard({ label: "Delivered", value: fmt.int(s.delivered), iconName: "package-check", tone: "success", sub: `${fmt.pct(s.success_rate)} success` }),
        kpiCard({ label: "Returned", value: fmt.int(s.returned), iconName: "undo-2", tone: "warning", sub: `${fmt.int(s.lost)} lost` }),
        kpiCard({ label: "City Change return rate", value: fmt.num(s.return_rate, 2), unit: "%", iconName: "rotate-ccw", tone: "warning", sub: `vs ${fmt.pct(n.return_rate)} for other orders` }),
        kpiCard({ label: "SLA breaches", value: fmt.int(s.breached), iconName: "alarm-clock-off", tone: "danger", sub: `${fmt.pct(s.breach_rate)} vs ${fmt.pct(n.breach_rate)} others` }),
        kpiCard({ label: "Average aging", value: fmt.num(s.avg_aging, 1), unit: "h", iconName: "hourglass", sub: `vs ${fmt.hours(n.avg_aging)} for other orders` }),
      ].join("");

      C.create("c-compare", (p) => ({
        type: "bar",
        data: { labels: ["Success rate", "Return rate", "Lost rate", "SLA breach rate"], datasets: [
          C.barDataset(`City Change (${fmt.int(s.orders)})`, [s.success_rate, s.return_rate, s.lost_rate, s.breach_rate], p.series[0], p),
          C.barDataset(`No City Change (${fmt.int(n.orders)})`, [n.success_rate, n.return_rate, n.lost_rate, n.breach_rate], p.series[1], p),
        ] },
        options: { plugins: { legend: { position: "bottom" }, tooltip: C.tooltipPct }, scales: { y: C.pctAxis(100), x: C.noGrid } },
      }));
      document.getElementById("compare-note").textContent = s.orders && n.orders
        ? `Average aging: ${fmt.hours(s.avg_aging)} with a City Change vs ${fmt.hours(n.avg_aging)} without.` : "";

      // reasons x status
      const reasons = d.reasons;
      C.create("c-reasons", (p) => ({
        type: "bar",
        data: { labels: reasons.map((r) => r.key), datasets: [
          C.hbarDataset("Delivered", reasons.map((r) => r.delivered), p.success, p, { stacked: true }),
          C.hbarDataset("Returned", reasons.map((r) => r.returned), p.warning, p, { stacked: true }),
          C.hbarDataset("Lost", reasons.map((r) => r.lost), p.danger, p, { stacked: true }),
        ] },
        options: { indexAxis: "y", interaction: { mode: "index", intersect: false },
          plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { footer: (it) => { const r = reasons[it[0].dataIndex]; return `${r.orders} orders · ${fmt.pct(r.return_rate)} returned · ${fmt.pct(r.breach_rate)} SLA breach`; } } } },
          scales: { x: { stacked: true, ...C.countAxis() }, y: { stacked: true, ...C.noGrid } } },
      }));

      C.create("c-status", (p) => {
        const col = C.STATUS_COLOR(p);
        return {
          type: "doughnut",
          data: { labels: d.status_mix.map((x) => fmt.status(x.key)), datasets: [{ data: d.status_mix.map((x) => x.orders), backgroundColor: d.status_mix.map((x) => col[x.key]) }] },
          options: { cutout: "64%", plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { label: (c) => ` ${c.label}: ${c.parsed} (${fmt.pct((100 * c.parsed) / s.orders)})` } } } },
        };
      });

      CB.table("flows", {
        rows: d.flows, pageSize: 6, searchable: false,
        columns: [
          { key: "from_city", label: "From" },
          { key: "to_city", label: "To" },
          { key: "orders", label: "Orders", num: true },
        ],
      });

      const q = d.q6.results.summary.rows[0];
      document.getElementById("q6-summary").innerHTML = `<dl class="kv">
        <dt>City Change orders</dt><dd>${fmt.int(q.city_change_orders)}</dd>
        <dt>Ultimately returned</dt><dd><b class="t-danger">${fmt.int(q.returned_city_change_orders)}</b> (${fmt.pct(q.city_change_return_rate_pct, 2)})</dd>
        <dt>Delivered</dt><dd>${fmt.int(q.delivered_city_change_orders)}</dd>
        <dt>Lost</dt><dd>${fmt.int(q.lost_city_change_orders)}</dd>
        <dt>SLA breached</dt><dd>${fmt.int(q.sla_breached_orders)}</dd>
        <dt>Average aging</dt><dd>${fmt.num(q.avg_aging_hours, 2)} h</dd></dl>`;

      const ins = [];
      if (s.orders && n.orders) {
        ins.push({ type: "warning", title: "SLA impact", text: `City Change orders breached SLA at ${fmt.pct(s.breach_rate)} versus ${fmt.pct(n.breach_rate)} for other orders, with ${fmt.hours(s.avg_aging)} average aging versus ${fmt.hours(n.avg_aging)}.` });
        ins.push({ type: s.return_rate > n.return_rate ? "danger" : "info", title: "Return outcome", text: `City Change orders were returned at ${fmt.pct(s.return_rate)} versus ${fmt.pct(n.return_rate)} for other orders${s.return_rate <= n.return_rate ? " — a City Change is not, on its own, associated with more returns in this data" : ""}.` });
      }
      if (reasons.length) {
        const top = reasons[0];
        const hi = [...reasons].sort((a, b) => b.return_rate - a.return_rate)[0];
        ins.push({ type: "info", title: "Leading reason", text: `'${top.key}' accounts for ${top.orders} of ${s.orders} City Change orders (${fmt.pct((100 * top.orders) / s.orders)}).` });
        ins.push({ type: "danger", title: "Riskiest reason", text: `'${hi.key}' has the highest return rate among reasons at ${fmt.pct(hi.return_rate)} (${hi.returned} of ${hi.orders}).` });
        const unk = reasons.find((r) => r.key === "unknown");
        if (unk) ins.push({ type: "warning", title: "Data capture gap", text: `${unk.orders} City Change events are logged with reason 'unknown'; capturing a reason would make these actionable.` });
      }
      document.getElementById("insights").innerHTML = CB.insightList(ins);

      CB.table("cc-table", {
        rows: d.rows, pageSize: 12, exportName: "carrybee_city_change_cases.csv", searchPlaceholder: "Search order, reason, city…",
        onRowClick: (r) => window.CBOrderModal(r.order_id),
        columns: [
          { key: "order_id", label: "order_id", render: (r) => `<b>${r.order_id}</b>` , csv: (r) => r.order_id },
          { key: "city_change_reason", label: "city_change_reason" },
          { key: "final_status", label: "final_status", render: (r) => CB.statusBadge(r.final_status), csv: (r) => r.final_status, text: (r) => r.final_status },
          { key: "aging_hours", label: "aging_hours", num: true, format: (v) => fmt.num(v, 2) },
          { key: "sla_breached", label: "sla_breached", render: (r) => CB.slaBadge(r.sla_breached), csv: (r) => r.sla_breached, text: (r) => r.sla_breached },
          { key: "pickup_city", label: "Pickup" },
          { key: "original_delivery_city", label: "Original city" },
          { key: "changed_delivery_city", label: "New city" },
          { key: "sla_hours", label: "SLA (h)", num: true },
        ],
      });
    },
  });
})();
