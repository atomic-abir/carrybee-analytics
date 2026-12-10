(function () {
  const { fmt, esc, kpiCard } = CB;
  const C = CBCharts;
  let officialDrawn = false;

  const answerTiles = (ans) => `<div class="answers">${ans.map((a) => `<div class="answer"><span>${esc(a.label)}</span><b>${esc(a.value)}</b></div>`).join("")}</div>`;

  function drawOfficial(d) {
    if (officialDrawn) return;
    officialDrawn = true;
    const q2 = d.q2, q3 = d.q3;
    document.getElementById("q2-answer").innerHTML = answerTiles(q2.answer) + `<p class="muted small" style="margin:10px 0 0">${esc(q2.insights[0])}</p>`;
    CB.table("q2-table", {
      rows: q2.results.customer_list.rows, pageSize: 6, searchable: false, exportName: "q2_customer_list.csv", sort: "delivered_orders", dir: "desc",
      columns: [
        { key: "customer_id", label: "Customer ID", render: (r) => `<b>C-${r.customer_id}</b>`, csv: (r) => r.customer_id },
        { key: "delivered_orders", label: "Delivered orders", num: true },
        { key: "first_delivery_in_window", label: "First in window" },
        { key: "last_delivery_in_window", label: "Last in window" },
      ],
    });
    document.getElementById("q3-answer").innerHTML = answerTiles(q3.answer) + `<p class="muted small" style="margin:10px 0 0">${esc(q3.insights[0])}</p>`;
    CB.table("q3-table", {
      rows: q3.results.mismatch_detail.rows, pageSize: 6, exportName: "q3_mismatch_detail.csv", searchPlaceholder: "Search ID or city…",
      columns: [
        { key: "customer_id", label: "Customer ID", render: (r) => `<b>C-${r.customer_id}</b>`, csv: (r) => r.customer_id, text: (r) => `C-${r.customer_id}` },
        { key: "registered_city", label: "Registered city" },
        { key: "actual_delivery_city", label: "Delivery city" },
        { key: "mismatched_deliveries", label: "Deliveries", num: true },
      ],
    });
  }

  CB.page({
    id: "customers",
    title: "Customer Analytics",
    async load(filters) {
      const d = (await CBApi.get("customers", filters)).data;
      const s = d.summary;
      drawOfficial(d);
      document.getElementById("kpis").innerHTML = [
        kpiCard({ label: "Registered customers", value: fmt.int(s.registered), iconName: "contact", tone: "brand" }),
        kpiCard({ label: "Customers with orders", value: fmt.int(s.with_orders), iconName: "users", tone: "accent", sub: `${fmt.num(s.avg_orders_per_customer, 2)} orders each on average` }),
        kpiCard({ label: "With successful deliveries", value: fmt.int(s.with_deliveries), iconName: "package-check", tone: "success" }),
        kpiCard({ label: "Repeat customers", value: fmt.int(s.repeat_customers), iconName: "repeat", tip: "Customers with more than one order (any status) in scope.", sub: `${fmt.int(s.repeat_delivered)} with > 1 delivered` }),
        kpiCard({ label: "Multi-delivery, last 7 days", value: d.q2.answer[0].value, iconName: "calendar-check", tone: "warning", tip: "Official Q2 answer (full dataset, 2026-04-15 to 2026-04-21).", sub: "Q2 · full dataset" }),
        kpiCard({ label: "City-mismatch customers", value: fmt.int(s.mismatched), iconName: "map-pinned", tone: "danger", tip: "Customers in scope with at least one delivered order outside their registered city.", sub: `Q3 official: ${d.q3.answer[0].value}` }),
      ].join("");

      const reg = d.by_registered_city;
      C.create("c-reg", (p) => ({
        type: "bar",
        data: { labels: reg.map((r) => r.city), datasets: [
          C.barDataset("Registered", reg.map((r) => r.customers), p.series[0], p),
          C.barDataset("With orders in scope", reg.map((r) => r.active), p.series[1], p),
        ] },
        options: { interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" } }, scales: { x: { ...C.noGrid, ticks: { maxRotation: 45, autoSkip: false } }, y: C.countAxis() } },
      }));
      C.create("c-freq", (p) => ({
        type: "bar",
        data: { labels: d.frequency.map((f) => f.bucket), datasets: [C.barDataset("Customers", d.frequency.map((f) => f.customers), p.series[0], p)] },
        options: { plugins: { legend: { display: false }, tooltip: { callbacks: { title: (it) => `${it[0].label} delivered order(s)` } } },
          scales: { x: { ...C.noGrid, title: { display: true, text: "Delivered orders per customer" } }, y: { ...C.countAxis(), title: { display: true, text: "Customers" } } } },
      }));
      const mis = reg.filter((r) => r.active).map((r) => ({ ...r, share: (100 * r.mismatched) / r.active })).sort((a, b) => b.share - a.share);
      C.create("c-mis", (p) => ({
        type: "bar",
        data: { labels: mis.map((r) => r.city), datasets: [C.hbarDataset("Mismatch share", mis.map((r) => r.share), p.series[0], p)] },
        options: { indexAxis: "y", plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${fmt.pct(c.parsed.x)} · ${mis[c.dataIndex].mismatched} of ${mis[c.dataIndex].active} active customers` } } },
          scales: { x: C.pctAxis(100), y: C.noGrid } },
      }));
      CB.table("top-table", {
        rows: d.top_customers, pageSize: 8, searchable: false, exportName: "carrybee_top_customers.csv",
        columns: [
          { key: "customer_id", label: "Customer ID", render: (r) => `<b>C-${r.customer_id}</b>`, csv: (r) => r.customer_id },
          { key: "registered_city", label: "Registered city" },
          { key: "orders", label: "Orders", num: true },
          { key: "delivered", label: "Delivered", num: true },
          { key: "mismatched", label: "Outside reg. city", num: true },
        ],
      });
    },
  });
})();
