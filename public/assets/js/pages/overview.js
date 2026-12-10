(function () {
  const { fmt, esc, kpiCard } = CB;
  const C = CBCharts;
  let trendMode = "stack";
  let last = null;

  function renderKpis(k) {
    const el = document.getElementById("kpis");
    el.innerHTML = [
      kpiCard({ label: "Total Orders", value: fmt.int(k.orders), iconName: "package", tone: "brand", tip: "Closed consignments in the current filter scope.", sub: `${fmt.int(k.days)} closure days in scope` }),
      kpiCard({ label: "Delivered Orders", value: fmt.int(k.delivered), iconName: "package-check", tone: "success", tip: "Orders whose final status is 'Delivery'.", sub: `${fmt.pct(k.success_rate)} of orders` }),
      kpiCard({ label: "Returned Orders", value: fmt.int(k.returned), iconName: "undo-2", tone: "warning", tip: "Orders whose final status is 'Return'.", sub: `${fmt.int(k.lost)} further orders lost` }),
      kpiCard({ label: "Delivery Success Rate", value: fmt.num(k.success_rate, 2), unit: "%", iconName: "target", tone: "success", tip: "Delivered ÷ all closed orders × 100 (lost orders count in the denominator).", bar: k.success_rate, barColor: "var(--success)", sub: "Delivered ÷ closed orders" }),
      kpiCard({ label: "Overall Return Rate", value: fmt.num(k.return_rate, 2), unit: "%", iconName: "rotate-ccw", tone: "warning", tip: "Returned ÷ all closed orders × 100.", bar: k.return_rate, barColor: "var(--warning)", sub: "Returned ÷ closed orders" }),
      kpiCard({ label: "Daily Avg Return Ratio", value: fmt.num(k.daily_avg_return_ratio, 2), unit: "%", iconName: "calendar-range", tone: "warning", tip: "Mean of each closure day's return ratio (returns ÷ orders closed that day). Every day is weighted equally, so it differs from the overall return rate.", sub: "Equal weight per closure day" }),
      kpiCard({ label: "SLA Breached Orders", value: fmt.int(k.breached), iconName: "alarm-clock-off", tone: "danger", tip: "Orders whose aging hours exceed 24h (same city) or 48h (outside city).", sub: `${fmt.pct(k.breach_rate)} breach rate` }),
      kpiCard({ label: "SLA Compliance Rate", value: fmt.num(k.compliance_rate, 2), unit: "%", iconName: "shield-check", tone: "success", tip: "Compliant ÷ SLA-evaluable orders × 100. Orders with missing timestamps would be 'Unknown', never compliant.", bar: k.compliance_rate, barColor: "var(--success)", sub: `${fmt.int(k.sla_unknown)} non-evaluable` }),
      kpiCard({ label: "Customers Served", value: fmt.int(k.customers), iconName: "users", tone: "accent", tip: "Distinct customers with at least one order in scope.", sub: `of ${fmt.int(k.registered_customers)} registered` }),
      kpiCard({ label: "Delivery Personnel", value: fmt.int(k.delivery_men), iconName: "bike", tone: "accent", tip: "Distinct delivery men with orders in scope.", sub: `of ${fmt.int(k.registered_delivery_men)} registered` }),
      kpiCard({ label: "Average Aging", value: fmt.num(k.avg_aging, 1), unit: "h", iconName: "hourglass", tip: "Mean hours from pickup to closure (order_delivery_date − order_pickup_date).", sub: "Pickup → closure" }),
      kpiCard({ label: "City Change Orders", value: fmt.int(k.city_change_orders), iconName: "shuffle", tip: "Distinct orders with a 'City Change' event in order_logs.", sub: `${fmt.pct(k.orders ? (100 * k.city_change_orders) / k.orders : null)} of orders` }),
    ].join("");
  }

  function renderTopDm(rows) {
    const el = document.getElementById("top-dm");
    el.innerHTML = rows.slice(0, 6).map((r, i) => `<li><span class="rank-num ${i === 0 ? "r1" : ""}">${i + 1}</span>
      <div class="grow"><b>${esc(r.delivery_man_name)}</b> <span class="muted">#${r.delivery_man_id} · ${esc(r.working_area)}</span></div>
      <div class="right"><b>${fmt.int(r.delivered)}</b><div class="muted">${fmt.pct(r.success_rate)} success</div></div></li>`).join("") || CB.emptyState();
  }

  function drawTrend(d) {
    C.create("c-daily", (p) => {
      const labels = d.daily.map((r) => r.day);
      const datasets = trendMode === "stack"
        ? [
            C.barDataset("Delivered", d.daily.map((r) => r.delivered), p.success, p, { stacked: true, stack: "s" }),
            C.barDataset("Returned", d.daily.map((r) => r.returned), p.warning, p, { stacked: true, stack: "s" }),
            C.barDataset("Lost", d.daily.map((r) => r.lost), p.danger, p, { stacked: true, stack: "s" }),
          ]
        : [C.lineDataset("Orders closed", d.daily.map((r) => r.orders), p.series[0], { fill: { target: "origin" }, backgroundColor: p.series[0] + "22" })];
      return {
        type: trendMode === "stack" ? "bar" : "line",
        data: { labels, datasets },
        options: {
          interaction: { mode: "index", intersect: false },
          plugins: { legend: { display: trendMode === "stack", position: "bottom" } },
          scales: { x: { stacked: true, ...C.noGrid, ticks: { maxTicksLimit: 10, maxRotation: 0 } }, y: { stacked: true, ...C.countAxis() } },
        },
      };
    });
  }

  function draw(d) {
    drawTrend(d);

    C.create("c-status", (p) => {
      const col = C.STATUS_COLOR(p);
      return {
        type: "doughnut",
        data: { labels: d.status_mix.map((s) => fmt.status(s.key)), datasets: [{ data: d.status_mix.map((s) => s.orders), backgroundColor: d.status_mix.map((s) => col[s.key]), hoverOffset: 6 }] },
        options: {
          cutout: "66%",
          plugins: {
            legend: { position: "bottom" },
            tooltip: { callbacks: { label: (c) => ` ${c.label}: ${fmt.int(c.parsed)} (${fmt.pct((100 * c.parsed) / d.kpis.orders)})` } },
          },
          onClick: (_, els) => { if (els.length) { CBFilters.patch({ status: d.status_mix[els[0].index].key }); CB.toast(`Filtered to ${fmt.status(d.status_mix[els[0].index].key)}`, "success"); } },
          onHover: (e, els) => { e.native.target.style.cursor = els.length ? "pointer" : "default"; },
        },
      };
    });

    C.create("c-delret", (p) => ({
      type: "line",
      data: {
        labels: d.daily.map((r) => r.day),
        datasets: [
          C.lineDataset("Delivered", d.daily.map((r) => r.delivered), p.success),
          C.lineDataset("Returned", d.daily.map((r) => r.returned), p.warning),
        ],
      },
      options: { interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" } },
        scales: { x: { ...C.noGrid, ticks: { maxTicksLimit: 8, maxRotation: 0 } }, y: C.countAxis() } },
    }));

    const cities = [...d.by_delivery_city].sort((a, b) => b.success_rate - a.success_rate);
    C.create("c-city-success", (p) => ({
      type: "bar",
      data: { labels: cities.map((c) => c.key), datasets: [C.hbarDataset("Success rate", cities.map((c) => c.success_rate), p.series[0], p)] },
      options: {
        indexAxis: "y",
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${fmt.pct(c.parsed.x)} success · ${fmt.int(cities[c.dataIndex].delivered)} of ${fmt.int(cities[c.dataIndex].orders)} orders` } } },
        scales: { x: C.pctAxis(100), y: C.noGrid },
        onClick: (_, els) => { if (els.length) location.href = `cities.html?city=${encodeURIComponent(cities[els[0].index].key)}`; },
        onHover: (e, els) => { e.native.target.style.cursor = els.length ? "pointer" : "default"; },
      },
    }));

    C.create("c-sla", (p) => {
      const col = C.SLA_COLOR(p);
      const rows = d.sla_mix.filter((s) => s.orders);
      return {
        type: "doughnut",
        data: { labels: rows.map((s) => s.key), datasets: [{ data: rows.map((s) => s.orders), backgroundColor: rows.map((s) => col[s.key]) }] },
        options: { cutout: "66%", plugins: { legend: { position: "bottom" },
          tooltip: { callbacks: { label: (c) => ` ${c.label}: ${fmt.int(c.parsed)} (${fmt.pct((100 * c.parsed) / d.kpis.orders)})` } } } },
      };
    });

    const routes = ["Same City", "Outside City"].map((k) => d.routes.find((r) => r.key === k) || { key: k });
    C.create("c-route", (p) => ({
      type: "bar",
      data: {
        labels: ["Success rate", "SLA breach rate", "Return rate"],
        datasets: routes.map((r, i) => C.barDataset(`${r.key} (${fmt.int(r.orders || 0)})`, [r.success_rate, r.breach_rate, r.return_rate], p.series[i], p)),
      },
      options: { plugins: { legend: { position: "bottom" }, tooltip: C.tooltipPct }, scales: { y: C.pctAxis(100), x: { ...C.noGrid, ticks: { maxRotation: 0, autoSkip: false } } } },
    }));

    const pick = Object.fromEntries(d.by_pickup_city.map((r) => [r.key, r.orders]));
    const del = Object.fromEntries(d.by_delivery_city.map((r) => [r.key, r.orders]));
    const all = [...new Set([...Object.keys(pick), ...Object.keys(del)])].sort((a, b) => (del[b] || 0) + (pick[b] || 0) - (del[a] || 0) - (pick[a] || 0));
    C.create("c-pickdel", (p) => ({
      type: "bar",
      data: { labels: all, datasets: [
        C.barDataset("Pickup (origin)", all.map((c) => pick[c] || 0), p.series[0], p),
        C.barDataset("Delivery (destination)", all.map((c) => del[c] || 0), p.series[1], p),
      ] },
      options: { interaction: { mode: "index", intersect: false }, plugins: { legend: { position: "bottom" } }, scales: { x: C.noGrid, y: C.countAxis() } },
    }));
  }

  document.addEventListener("click", (e) => {
    const tab = e.target.closest("#trend-tabs .tab");
    if (!tab || !last) return;
    document.querySelectorAll("#trend-tabs .tab").forEach((t) => t.classList.toggle("active", t === tab));
    trendMode = tab.dataset.mode;
    drawTrend(last);
  });

  CB.page({
    id: "overview",
    title: "Executive Overview",
    section: "Monitor",
    async load(filters) {
      document.getElementById("kpis").innerHTML = Array.from({ length: 12 }, () => `<div class="card kpi">${CB.skeleton(78)}</div>`).join("");
      const res = await CBApi.get("overview", filters);
      const d = res.data;
      last = d;
      renderKpis(d.kpis);
      document.getElementById("insights").innerHTML = CB.insightList(d.insights);
      renderTopDm(d.top_delivery_men);
      if (!d.kpis.orders) {
        CB.toast("No orders match the current filters", "error");
      }
      draw(d);
    },
  });
})();
