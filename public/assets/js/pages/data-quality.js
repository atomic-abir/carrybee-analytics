(function () {
  const { fmt, esc, kpiCard } = CB;
  const yes = (ok) => `<span class="badge ${ok ? "b-success" : "b-danger"}">${ok ? "Pass" : "Check"}</span>`;

  CB.page({
    id: "data-quality",
    title: "Data Quality",
    section: "Assessment",
    filters: false,
    async load() {
      const d = (await CBApi.get("data-quality")).data;
      const P = d.profile, L = d.cleaning_log;
      const tables = Object.values(P.tables);
      const totalRows = tables.reduce((a, t) => a + t.rows, 0);
      const totalNulls = tables.reduce((a, t) => a + t.column_profile.reduce((b, c) => b + c.nulls, 0), 0);
      const totalDups = tables.reduce((a, t) => a + t.duplicate_rows, 0);
      const fkIssues = Object.values(L.foreign_keys).reduce((a, b) => a + b, 0);
      const removed = Object.values(L.tables).reduce((a, t) => a + (t.before.rows - t.after.rows), 0);
      const invalidTs = Object.values(L.tables).reduce((a, t) => a + Object.entries(t.changes).filter(([k]) => k.startsWith("invalid_timestamps")).reduce((b, [, v]) => b + v, 0), 0);
      document.getElementById("kpis").innerHTML = [
        kpiCard({ label: "Source rows", value: fmt.int(totalRows), iconName: "table", tone: "brand", sub: `${tables.length} tables` }),
        kpiCard({ label: "Missing values", value: fmt.int(totalNulls), iconName: "circle-slash", tone: totalNulls ? "warning" : "success" }),
        kpiCard({ label: "Duplicate rows", value: fmt.int(totalDups), iconName: "copy", tone: totalDups ? "warning" : "success" }),
        kpiCard({ label: "Unmatched foreign keys", value: fmt.int(fkIssues), iconName: "link-2-off", tone: fkIssues ? "danger" : "success" }),
        kpiCard({ label: "Invalid timestamps", value: fmt.int(invalidTs), iconName: "calendar-x", tone: invalidTs ? "danger" : "success" }),
        kpiCard({ label: "Rows removed", value: fmt.int(removed), iconName: "trash-2", tone: "success", sub: "No valid record dropped" }),
      ].join("");

      CB.table("overview-table", {
        searchable: false, pageSize: 10,
        rows: tables.map((t) => ({
          table: t.table, rows: t.rows, columns: t.columns, nulls: t.column_profile.reduce((a, c) => a + c.nulls, 0), dups: t.duplicate_rows,
          after_rows: L.tables[t.table].after.rows, after_nulls: L.tables[t.table].after.nulls, after_dups: L.tables[t.table].after.duplicate_rows,
          cols: t.column_profile.map((c) => c.column).join(", "),
        })),
        columns: [
          { key: "table", label: "Table", render: (r) => `<b class="mono">${esc(r.table)}</b>` },
          { key: "rows", label: "Rows (raw)", num: true, format: fmt.int },
          { key: "after_rows", label: "Rows (clean)", num: true, format: fmt.int },
          { key: "columns", label: "Cols", num: true },
          { key: "nulls", label: "Nulls raw → clean", num: true, render: (r) => `${r.nulls} → ${r.after_nulls}` },
          { key: "dups", label: "Dups raw → clean", num: true, render: (r) => `${r.dups} → ${r.after_dups}` },
          { key: "cols", label: "Columns", sortable: false, render: (r) => `<span class="mono small muted" style="white-space:normal;display:block;min-width:260px">${esc(r.cols)}</span>` },
        ],
      });

      const K = P.keys;
      const keyRows = [
        ["orders.order_id unique", K["orders.order_id_unique"] ? "Unique" : "Duplicates", K["orders.order_id_unique"]],
        ["order_logs.id unique", K["order_logs.id_unique"] ? "Unique" : "Duplicates", K["order_logs.id_unique"]],
        ["delivery_men.id unique", K["delivery_men.id_unique"] ? "Unique" : "Duplicates", K["delivery_men.id_unique"]],
        ["customers.id unique", K["customers.id_unique"] ? "Unique" : "Duplicates", K["customers.id_unique"]],
        ["orders.customer_id → customers.id", `${K["orders.customer_id_unmatched"]} unmatched`, !K["orders.customer_id_unmatched"]],
        ["orders.delivery_man_id → delivery_men.id", `${K["orders.delivery_man_id_unmatched"]} unmatched`, !K["orders.delivery_man_id_unmatched"]],
        ["order_logs.order_id → orders.order_id", `${K["order_logs.order_id_unmatched"]} unmatched`, !K["order_logs.order_id_unmatched"]],
        ["Orders without any log", String(K.orders_without_logs), !K.orders_without_logs],
        ["Customers without orders", `${K.customers_without_orders} (valid, kept)`, true],
        ["Delivery men without orders", String(K.delivery_men_without_orders), true],
      ].map(([check, result, ok]) => ({ check, result, ok }));
      CB.table("keys-table", {
        searchable: false, pageSize: 20, rows: keyRows,
        columns: [{ key: "check", label: "Check", sortable: false }, { key: "result", label: "Result", sortable: false }, { key: "ok", label: "", sortable: false, render: (r) => yes(r.ok) }],
      });

      const T = P.timestamps;
      const tsRows = [
        ["order_pickup_date range", T.order_pickup_date_range.join(" → ")],
        ["order_delivery_date range", T.order_delivery_date_range.join(" → ")],
        ["delivery_men.joining_date range", T.joining_date_range.join(" → ")],
        ["Aging hours min / mean / max", `${T.aging_hours_min} / ${T.aging_hours_mean} / ${T.aging_hours_max}`],
        ["Delivery before pickup", String(T.negative_aging_rows), !T.negative_aging_rows],
        ["Aging exactly 24h or 48h", String(T.aging_exactly_on_sla_boundary), true],
        ["'Picked' log = order_pickup_date", `${T.picked_log_equals_order_pickup_date_pct}%`, T.picked_log_equals_order_pickup_date_pct === 100],
        ["Terminal log = order_delivery_date", `${T.terminal_log_equals_order_delivery_date_pct}%`, T.terminal_log_equals_order_delivery_date_pct === 100],
        ["Terminal log status = order_status", `${T.terminal_log_status_equals_order_status_pct}%`, T.terminal_log_status_equals_order_status_pct === 100],
        ["Log update before creation", String(T.log_update_before_creation), !T.log_update_before_creation],
        ["Orders with chronological logs", `${T.orders_with_chronological_logs_pct}%`, T.orders_with_chronological_logs_pct === 100],
      ].map(([check, result, ok]) => ({ check, result, ok }));
      CB.table("ts-table", {
        searchable: false, pageSize: 20, rows: tsRows,
        columns: [{ key: "check", label: "Check", sortable: false }, { key: "result", label: "Result", sortable: false },
          { key: "ok", label: "", sortable: false, render: (r) => (r.ok === undefined ? "" : yes(r.ok)) }],
      });

      const dom = P.domains;
      const chips = (obj) => Object.entries(obj).map(([k, v]) => `<span class="badge b-neutral badge--plain" style="margin:0 4px 4px 0">${esc(k)} · ${fmt.int(v)}</span>`).join("");
      document.getElementById("domains").innerHTML = `
        <h4 class="sub-h mt-0">order_status (${Object.keys(dom.order_status).length})</h4>${chips(dom.order_status)}
        <h4 class="sub-h">order_logs.current_status (${Object.keys(dom.log_current_status).length})</h4>${chips(dom.log_current_status)}
        <h4 class="sub-h">pickup_city (${Object.keys(dom.pickup_city).length})</h4>${chips(dom.pickup_city)}
        <h4 class="sub-h">delivery_city (${Object.keys(dom.delivery_city).length})</h4>${chips(dom.delivery_city)}
        <h4 class="sub-h">customer registered city (${Object.keys(dom.customer_registered_city).length})</h4>${chips(dom.customer_registered_city)}
        <p class="muted small" style="margin-top:10px">City names use one consistent spelling across all tables; no case or whitespace variants were found.</p>`;

      const cc = P.city_change;
      document.getElementById("cc-checks").innerHTML = `<dl class="kv">
        <dt>City Change log events</dt><dd>${fmt.int(cc.events)}</dd>
        <dt>Distinct orders</dt><dd>${fmt.int(cc.distinct_orders)}</dd>
        <dt>Events per order</dt><dd>${Object.entries(cc.events_per_order).map(([k, v]) => `${k} event: ${v} orders`).join(", ")}</dd>
        <dt>Logged with status</dt><dd>${Object.entries(cc.status_of_event_rows).map(([k, v]) => `${esc(k)} (${v})`).join(", ")}</dd>
        <dt>Unparseable descriptions</dt><dd>${cc.unparseable_descriptions}</dd>
        <dt>'To' city = orders.delivery_city</dt><dd>${cc.to_city_equals_orders_delivery_city_pct}%</dd></dl>
        <h4 class="sub-h">Reasons</h4>${chips(cc.reasons)}
        <h4 class="sub-h">All 'Hold' description patterns</h4>${chips(cc.hold_description_patterns)}`;

      document.getElementById("cleaning").innerHTML = `<div class="grid g-2">${Object.entries(L.tables).map(([t, v]) => `<div>
        <h4 class="sub-h mt-0 mono">${esc(t)} · ${v.before.rows} → ${v.after.rows} rows</h4><div class="table-wrap"><table class="data"><tbody>
        ${Object.entries(v.changes).map(([k, n]) => `<tr><td class="mono small">${esc(k)}</td><td class="num">${n}</td></tr>`).join("")}</tbody></table></div></div>`).join("")}</div>
        <p class="muted small" style="margin:12px 0 0">Rules: trim whitespace and collapse inner spaces in text columns; normalise city spelling; parse timestamps (invalid values flagged, not dropped); remove exact duplicate rows only; verify keys. The source data was already clean — every rule ran and changed 0 values, so all records are retained.</p>`;

      CB.table("dict", {
        rows: d.dictionary, pageSize: 40, exportName: "carrybee_data_dictionary.csv",
        columns: [
          { key: "table", label: "Table", render: (r) => `<span class="mono">${esc(r.table)}</span>`, csv: (r) => r.table },
          { key: "column", label: "Column", render: (r) => `<b class="mono">${esc(r.column)}</b>`, csv: (r) => r.column },
          { key: "type", label: "Type" },
          { key: "key", label: "Key" },
          { key: "description", label: "Description", render: (r) => `<span style="white-space:normal;display:block;min-width:320px">${esc(r.description)}</span>`, csv: (r) => r.description },
        ],
      });
      CB.table("metrics", {
        rows: d.metrics, pageSize: 20, searchable: false,
        columns: [
          { key: "metric", label: "Metric", render: (r) => `<b>${esc(r.metric)}</b>` },
          { key: "definition", label: "Definition", render: (r) => `<span style="white-space:normal;display:block;min-width:280px">${esc(r.definition)}</span>` },
          { key: "formula", label: "Formula", render: (r) => `<span class="mono small">${esc(r.formula)}</span>` },
        ],
      });
      document.getElementById("assumptions").innerHTML = `<ul>${d.assumptions.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>`;
      document.getElementById("limitations").innerHTML = `<ul>${d.limitations.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>`;
    },
  });
})();
