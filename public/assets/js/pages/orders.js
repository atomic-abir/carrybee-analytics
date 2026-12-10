(function () {
  const { fmt, esc, kpiCard } = CB;
  let pageSize = 25;

  const columns = [
    { key: "order_id", label: "Order ID", render: (r) => `<b>${r.order_id}</b>` },
    { key: "order_status", label: "Status", render: (r) => CB.statusBadge(r.order_status) },
    { key: "pickup_city", label: "Pickup city" },
    { key: "delivery_city", label: "Delivery city", render: (r) => `${esc(r.delivery_city)}${r.has_city_change ? ` <span class="badge b-accent badge--plain" title="Delivery city changed in transit">City Change</span>` : ""}` },
    { key: "route_type", label: "Route" },
    { key: "order_pickup_date", label: "Picked up", format: fmt.dt },
    { key: "order_delivery_date", label: "Closed", format: fmt.dt },
    { key: "delivery_man_id", label: "Delivery man", num: true },
    { key: "aging_hours", label: "Aging (h)", num: true, format: (v) => fmt.num(v, 2) },
    { key: "sla_hours", label: "SLA (h)", num: true },
    { key: "sla_status", label: "SLA status", render: (r) => CB.slaBadge(r.sla_status) },
  ];

  function buildTable() {
    CB.table("orders-table", {
      pageSize, sort: "order_id", dir: "asc", exportName: "orders",
      searchPlaceholder: "Search order ID, city, status, delivery man…",
      toolsHtml: `<select class="select" id="page-size" style="width:auto;height:30px" aria-label="Rows per page">${[25, 50, 100]
        .map((n) => `<option value="${n}" ${n === pageSize ? "selected" : ""}>${n} / page</option>`).join("")}</select>`,
      server: async ({ page, size, sort, dir, q }) =>
        (await CBApi.get("orders", { ...CBFilters.get(), page, page_size: size, sort, dir, q }, { useCache: false })).data,
      serverExport: (q) => {
        const a = document.createElement("a");
        a.href = CBApi.exportUrl("orders", { ...CBFilters.get(), q });
        a.download = "carrybee_orders.csv";
        document.body.appendChild(a); a.click(); a.remove();
        CB.toast("Export started — all rows matching filters and search", "success");
      },
      onRowClick: (r) => window.CBOrderModal(r.order_id),
      columns,
    });
    document.getElementById("page-size").addEventListener("change", (e) => { pageSize = +e.target.value; buildTable(); });
  }

  CB.page({
    id: "orders",
    title: "Order Explorer",
    async load(filters) {
      const k = (await CBApi.get("overview", filters)).data.kpis;
      document.getElementById("kpis").innerHTML = [
        kpiCard({ label: "Orders matching filters", value: fmt.int(k.orders), iconName: "package-search", tone: "brand" }),
        kpiCard({ label: "Delivered", value: fmt.int(k.delivered), iconName: "package-check", tone: "success", sub: `${fmt.pct(k.success_rate)} success` }),
        kpiCard({ label: "SLA breached", value: fmt.int(k.breached), iconName: "alarm-clock-off", tone: "danger", sub: `${fmt.pct(k.breach_rate)} breach rate` }),
        kpiCard({ label: "Average aging", value: fmt.num(k.avg_aging, 1), unit: "h", iconName: "hourglass" }),
      ].join("");
      buildTable();
      const open = new URLSearchParams(location.search).get("order");
      if (open && /^\d+$/.test(open)) window.CBOrderModal(open);
    },
  });
})();
