/* Application shell and shared UI components. Each page script calls CB.page({...}). */
(function () {
  const NAV = [
    { section: "Monitor" },
    { id: "overview", href: "index.html", icon: "layout-dashboard", label: "Executive Overview" },
    { id: "cities", href: "cities.html", icon: "map-pin", label: "City Performance" },
    { id: "sla", href: "sla.html", icon: "timer", label: "SLA Analytics" },
    { id: "delivery-men", href: "delivery-men.html", icon: "bike", label: "Delivery Man Performance" },
    { id: "customers", href: "customers.html", icon: "users", label: "Customer Analytics" },
    { id: "city-changes", href: "city-changes.html", icon: "shuffle", label: "City Change Analysis" },
    { id: "orders", href: "orders.html", icon: "package-search", label: "Order Explorer" },
    { section: "Assessment" },
    { id: "sql", href: "sql-assessment.html", icon: "database", label: "SQL Assessment" },
    { id: "data-quality", href: "data-quality.html", icon: "shield-check", label: "Data Quality" },
    { id: "reports", href: "reports.html", icon: "file-down", label: "Reports & Downloads" },
    { id: "about", href: "about.html", icon: "info", label: "About Project" },
  ];

  /* ------------------------------------------------------------ utilities */
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const icon = (name, cls = "") => `<i data-lucide="${name}"${cls ? ` class="${cls}"` : ""}></i>`;
  const refreshIcons = () => window.lucide && window.lucide.createIcons();
  const nf = new Intl.NumberFormat("en-US");
  const fmt = {
    int: (v) => (v === null || v === undefined ? "—" : nf.format(Math.round(v))),
    num: (v, d = 1) => (v === null || v === undefined ? "—" : Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d })),
    pct: (v, d = 1) => (v === null || v === undefined ? "—" : `${Number(v).toFixed(d)}%`),
    hours: (v) => (v === null || v === undefined ? "—" : `${Number(v).toFixed(1)}h`),
    date: (v) => (v ? String(v).slice(0, 10) : "—"),
    dt: (v) => (v ? String(v).slice(0, 16).replace("T", " ") : "—"),
    status: (v) => ({ Delivery: "Delivered", Return: "Returned", Lost: "Lost" }[v] || v),
  };
  const statusBadge = (s) => {
    const cls = { Delivery: "b-success", Return: "b-warning", Lost: "b-danger" }[s] || "b-neutral";
    return `<span class="badge ${cls}">${esc(fmt.status(s))}</span>`;
  };
  const slaBadge = (s) => {
    const v = s === "Yes" ? "Breached" : s === "No" ? "Compliant" : s;
    const cls = { Compliant: "b-success", Breached: "b-danger" }[v] || "b-neutral";
    return `<span class="badge ${cls}">${esc(v)}</span>`;
  };
  const riskBadge = (r) => {
    const cls = { High: "b-danger", Elevated: "b-warning", Normal: "b-success" }[r] || "b-neutral";
    return `<span class="badge ${cls}">${esc(r)}</span>`;
  };
  const meter = (v, color = "var(--accent)", max = 100) =>
    `<span class="meter"><span class="meter__track"><span class="meter__fill" style="width:${Math.max(0, Math.min(100, (100 * (v || 0)) / max))}%;background:${color}"></span></span><span class="meter__val">${fmt.pct(v)}</span></span>`;
  const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
  const $ = (sel, root = document) => root.querySelector(sel);

  /* ------------------------------------------------------------ toast & modal */
  function toast(message, type = "info") {
    let box = document.querySelector(".toasts");
    if (!box) { box = document.createElement("div"); box.className = "toasts"; box.setAttribute("role", "status"); box.setAttribute("aria-live", "polite"); document.body.appendChild(box); }
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.innerHTML = `${icon(type === "error" ? "alert-circle" : type === "success" ? "check-circle-2" : "info")}<span>${esc(message)}</span>`;
    box.appendChild(el);
    refreshIcons();
    setTimeout(() => { el.classList.add("leaving"); setTimeout(() => el.remove(), 260); }, 2800);
  }

  function modal(title, bodyHtml) {
    let bd = document.getElementById("cb-modal");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "cb-modal";
      bd.className = "modal-backdrop";
      bd.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="cb-modal-title">
        <div class="modal__head"><h3 id="cb-modal-title"></h3><button class="btn btn--icon btn--ghost" data-close aria-label="Close">${icon("x")}</button></div>
        <div class="modal__body"></div></div>`;
      document.body.appendChild(bd);
      bd.addEventListener("click", (e) => { if (e.target === bd || e.target.closest("[data-close]")) closeModal(); });
      document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });
    }
    bd.querySelector("#cb-modal-title").textContent = title;
    bd.querySelector(".modal__body").innerHTML = bodyHtml;
    bd.classList.add("open");
    refreshIcons();
    bd.querySelector("[data-close]").focus();
    return bd.querySelector(".modal__body");
  }
  function closeModal() { document.getElementById("cb-modal")?.classList.remove("open"); }

  /* ------------------------------------------------------------ states */
  const skeleton = (h = 120) => `<div class="skeleton" style="height:${h}px"></div>`;
  const emptyState = (msg = "No records match the current filters.") => `<div class="state">${icon("inbox")}<b>No data</b><span>${esc(msg)}</span></div>`;
  const errorState = (msg) => `<div class="state error">${icon("alert-triangle")}<b>Could not load data</b><span>${esc(msg)}</span><button class="btn btn--sm" onclick="location.reload()">${icon("refresh-cw")}Retry</button></div>`;

  /* ------------------------------------------------------------ KPI card */
  function kpiCard({ label, value, unit = "", sub = "", iconName = "activity", tone = "", tip = "", bar = null, barColor = "var(--accent)" }) {
    return `<div class="card kpi">
      <div class="kpi__top">
        <span class="kpi__label">${esc(label)}${tip ? ` <button class="tip" type="button" aria-label="Definition of ${esc(label)}">${icon("info")}<span class="tip__body" role="tooltip">${esc(tip)}</span></button>` : ""}</span>
        <span class="kpi__icon ${tone ? `t-${tone}` : ""}">${icon(iconName)}</span>
      </div>
      <div class="kpi__value">${value}${unit ? `<small>${unit}</small>` : ""}</div>
      ${sub ? `<div class="kpi__sub">${sub}</div>` : ""}
      ${bar !== null ? `<div class="kpi__bar"><span style="width:${Math.max(0, Math.min(100, bar))}%;background:${barColor}"></span></div>` : ""}
    </div>`;
  }

  function insightList(items) {
    const map = {
      success: ["trending-up", "var(--success-soft)", "var(--success-ink)"],
      danger: ["trending-down", "var(--danger-soft)", "var(--danger-ink)"],
      warning: ["alert-triangle", "var(--warning-soft)", "var(--warning-ink)"],
      info: ["lightbulb", "var(--accent-soft)", "var(--accent)"],
    };
    if (!items?.length) return emptyState("No insights for the current selection.");
    return `<div class="insights">${items.map((i) => {
      const [ic, bg, fg] = map[i.type] || map.info;
      return `<div class="insight"><span class="insight__icon" style="background:${bg};color:${fg}">${icon(ic)}</span>
        <div><h4>${esc(i.title)}</h4><p>${esc(i.text)}</p></div></div>`;
    }).join("")}</div>`;
  }

  /* ------------------------------------------------------------ CSV */
  function toCsv(rows, columns) {
    const cols = columns || Object.keys(rows[0] || {}).map((k) => ({ key: k, label: k }));
    const cell = (v) => { const s = v === null || v === undefined ? "" : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
    return [cols.map((c) => cell(c.label)).join(","), ...rows.map((r) => cols.map((c) => cell(c.csv ? c.csv(r) : r[c.key])).join(","))].join("\n");
  }
  function downloadCsv(rows, columns, filename) {
    if (!rows.length) { toast("Nothing to export", "error"); return; }
    const blob = new Blob(["﻿" + toCsv(rows, columns)], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    toast(`Exported ${rows.length} rows`, "success");
  }

  /* ------------------------------------------------------------ data table
     Client mode: rows in memory (search/sort/paginate locally).
     Server mode: fetch(page, size, sort, dir, q) -> {rows, total}. */
  function table(container, opts) {
    const o = { pageSize: 10, searchable: true, exportName: null, server: null, sort: null, dir: "asc", toolsHtml: "", ...opts };
    const st = { page: 1, q: "", sort: o.sort, dir: o.dir, rows: o.rows || [], total: 0, loading: false };
    const host = typeof container === "string" ? document.getElementById(container) : container;
    host.innerHTML = `
      <div class="table-tools">
        ${o.searchable ? `<div class="search">${icon("search")}<input class="input" type="search" placeholder="${esc(o.searchPlaceholder || "Search…")}" aria-label="Search table"></div>` : "<span></span>"}
        <div class="table-tools__right">${o.toolsHtml}${o.exportName ? `<button class="btn btn--sm" data-export>${icon("download")}<span class="btn-label">Export CSV</span></button>` : ""}</div>
      </div>
      <div class="table-wrap"><table class="data"><thead></thead><tbody></tbody></table></div>
      <div class="table-foot"><span data-info></span><div class="pager" data-pager></div></div>`;
    const thead = host.querySelector("thead");
    const tbody = host.querySelector("tbody");

    function filtered() {
      let rows = st.rows;
      if (!o.server && st.q) {
        const q = st.q.toLowerCase();
        rows = rows.filter((r) => o.columns.some((c) => String(c.text ? c.text(r) : r[c.key] ?? "").toLowerCase().includes(q)));
      }
      if (!o.server && st.sort) {
        const col = o.columns.find((c) => c.key === st.sort);
        const val = (r) => (col?.sortValue ? col.sortValue(r) : r[st.sort]);
        rows = [...rows].sort((a, b) => {
          const x = val(a), y = val(b);
          if (x === y) return 0;
          if (x === null || x === undefined) return 1;
          if (y === null || y === undefined) return -1;
          const cmp = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true });
          return st.dir === "asc" ? cmp : -cmp;
        });
      }
      return rows;
    }

    function renderHead() {
      thead.innerHTML = `<tr>${o.columns.map((c) => {
        const sortable = c.sortable !== false;
        const sorted = st.sort === c.key;
        return `<th class="${sortable ? "sortable" : ""} ${sorted ? "sorted" : ""} ${c.num ? "num" : ""}" data-key="${c.key}" ${sortable ? `tabindex="0" aria-sort="${sorted ? (st.dir === "asc" ? "ascending" : "descending") : "none"}"` : ""}>${esc(c.label)}${sortable ? `<span class="sort-ind">${sorted ? (st.dir === "asc" ? "▲" : "▼") : "↕"}</span>` : ""}</th>`;
      }).join("")}</tr>`;
      thead.querySelectorAll("th.sortable").forEach((th) => {
        const go = () => {
          const k = th.dataset.key;
          st.dir = st.sort === k && st.dir === "desc" ? "asc" : st.sort === k ? "desc" : (o.columns.find((c) => c.key === k)?.num ? "desc" : "asc");
          st.sort = k; st.page = 1; refresh();
        };
        th.addEventListener("click", go);
        th.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      });
    }

    function renderBody(rows, total) {
      const pages = Math.max(1, Math.ceil(total / o.pageSize));
      if (st.page > pages) st.page = pages;
      const slice = o.server ? rows : rows.slice((st.page - 1) * o.pageSize, st.page * o.pageSize);
      tbody.innerHTML = slice.length ? slice.map((r, i) => `<tr class="${o.onRowClick ? "clickable" : ""}" data-i="${i}">${o.columns.map((c) =>
        `<td class="${c.num ? "num" : ""}">${c.render ? c.render(r) : esc(c.format ? c.format(r[c.key]) : r[c.key] ?? "—")}</td>`).join("")}</tr>`).join("")
        : `<tr><td colspan="${o.columns.length}">${emptyState(st.q ? `No rows match “${st.q}”.` : undefined)}</td></tr>`;
      if (o.onRowClick) tbody.querySelectorAll("tr.clickable").forEach((tr) => tr.addEventListener("click", () => o.onRowClick(slice[+tr.dataset.i])));
      const start = total ? (st.page - 1) * o.pageSize + 1 : 0;
      host.querySelector("[data-info]").textContent = `Showing ${fmt.int(start)}–${fmt.int(Math.min(st.page * o.pageSize, total))} of ${fmt.int(total)}`;
      const pager = host.querySelector("[data-pager]");
      const btn = (p, label, dis, cur) => `<button class="btn btn--sm ${cur ? "current" : ""}" data-p="${p}" ${dis ? "disabled" : ""} aria-label="${typeof label === "number" ? `Page ${label}` : label}">${label === "prev" ? icon("chevron-left") : label === "next" ? icon("chevron-right") : label}</button>`;
      let html = btn(st.page - 1, "prev", st.page === 1);
      const win = [1, st.page - 1, st.page, st.page + 1, pages].filter((p, i, a) => p >= 1 && p <= pages && a.indexOf(p) === i).sort((a, b) => a - b);
      win.forEach((p, i) => { if (i && p - win[i - 1] > 1) html += `<span class="muted">…</span>`; html += btn(p, p, false, p === st.page); });
      html += btn(st.page + 1, "next", st.page === pages);
      pager.innerHTML = pages > 1 ? html : "";
      window.CBMotion?.rows(tbody);
      pager.querySelectorAll("[data-p]").forEach((b) => b.addEventListener("click", () => { st.page = +b.dataset.p; refresh(); }));
      refreshIcons();
    }

    async function refresh() {
      renderHead();
      if (o.server) {
        tbody.innerHTML = Array.from({ length: Math.min(o.pageSize, 8) }, () => `<tr>${o.columns.map(() => `<td><div class="skeleton" style="height:14px"></div></td>`).join("")}</tr>`).join("");
        try {
          const res = await o.server({ page: st.page, size: o.pageSize, sort: st.sort, dir: st.dir, q: st.q });
          st.total = res.total;
          renderBody(res.rows, res.total);
        } catch (e) {
          tbody.innerHTML = `<tr><td colspan="${o.columns.length}">${errorState(e.message)}</td></tr>`;
          refreshIcons();
        }
      } else {
        const rows = filtered();
        renderBody(rows, rows.length);
      }
    }

    const search = host.querySelector('input[type="search"]');
    if (search) search.addEventListener("input", debounce(() => { st.q = search.value.trim(); st.page = 1; refresh(); }, 300));
    host.querySelector("[data-export]")?.addEventListener("click", () => {
      if (o.serverExport) { o.serverExport(st.q); return; }
      downloadCsv(filtered(), o.columns.filter((c) => c.export !== false).map((c) => ({ key: c.key, label: c.label, csv: c.csv })), o.exportName);
    });
    refresh();
    return {
      setRows(rows) { st.rows = rows; st.page = 1; refresh(); },
      reload() { st.page = 1; refresh(); },
      state: st,
    };
  }

  /* ------------------------------------------------------------ shell */
  function buildShell(pageDef) {
    const root = document.getElementById("page-root");
    const content = root.innerHTML;
    const current = NAV.find((n) => n.id === pageDef.id) || {};
    document.body.innerHTML = `
      <a class="sr-only" href="#main-content">Skip to content</a>
      <div class="shell">
        <aside class="sidebar" aria-label="Primary navigation">
          <div class="sidebar__brand">
            <img class="brand-mark brand-logo" src="assets/images/logo.png" alt="" width="34" height="34" aria-hidden="true">
            <span class="brand-text"><strong>CarryBee Express</strong><span>Operations Intelligence</span></span>
          </div>
          <nav class="sidebar__nav">
            ${NAV.map((n) => n.section ? `<div class="nav-section">${n.section}</div>`
              : `<a class="nav-link ${n.id === pageDef.id ? "active" : ""}" href="${n.href}" ${n.id === pageDef.id ? 'aria-current="page"' : ""} title="${esc(n.label)}">${icon(n.icon)}<span>${esc(n.label)}</span></a>`).join("")}
          </nav>
          <div class="sidebar__foot">Historical dataset<br><b id="sidebar-range">Loading…</b></div>
        </aside>
        <div class="overlay" data-close-nav></div>
        <div class="main">
          <header class="topbar">
            <button class="btn btn--icon btn--ghost mobile-only" data-open-nav aria-label="Open navigation">${icon("menu")}</button>
            <button class="btn btn--icon btn--ghost desktop-only" data-collapse aria-label="Collapse sidebar">${icon("panel-left")}</button>
            <div class="topbar__title">
              <div class="breadcrumb">CarryBee ${icon("chevron-right")} ${esc(pageDef.section || "Monitor")} ${icon("chevron-right")} <span>${esc(current.label || pageDef.title)}</span></div>
              <h1>${esc(pageDef.title || current.label)}</h1>
            </div>
            <div class="topbar__actions">
              <span class="data-badge" title="All orders are closed historical consignments"><i></i><span id="asof-badge">Historical data</span></span>
              ${pageDef.filters !== false ? `<button class="btn" data-toggle-filters aria-expanded="false" aria-controls="filterbar">${icon("sliders-horizontal")}<span class="btn-label">Filters</span><span class="count" id="filter-count" hidden>0</span></button>` : ""}
              <button class="btn btn--icon" data-print aria-label="Print this page" title="Print">${icon("printer")}</button>
              <button class="btn btn--icon" data-theme-toggle aria-label="Toggle theme"></button>
            </div>
          </header>
          ${pageDef.filters !== false ? `<div class="filterbar" id="filterbar"></div><div class="filter-chips" id="filter-chips" hidden></div>` : ""}
          <main class="content" id="main-content">${content}</main>
        </div>
      </div>`;

    if (localStorage.getItem("cb-sidebar") === "collapsed") document.body.classList.add("sidebar-collapsed");
    $("[data-collapse]")?.addEventListener("click", () => {
      document.body.classList.toggle("sidebar-collapsed");
      localStorage.setItem("cb-sidebar", document.body.classList.contains("sidebar-collapsed") ? "collapsed" : "open");
      setTimeout(() => window.dispatchEvent(new Event("resize")), 220);
    });
    $("[data-open-nav]")?.addEventListener("click", () => document.body.classList.add("nav-open"));
    $("[data-close-nav]")?.addEventListener("click", () => document.body.classList.remove("nav-open"));
    $("[data-print]")?.addEventListener("click", () => window.print());
    $("[data-theme-toggle]")?.addEventListener("click", () => window.CBTheme.toggle());
    $("[data-toggle-filters]")?.addEventListener("click", (e) => {
      const bar = $("#filterbar");
      const open = bar.classList.toggle("open");
      e.currentTarget.setAttribute("aria-expanded", String(open));
    });
    window.CBTheme.apply(window.CBTheme.current(), false);
  }

  async function page(def) {
    window.CB_SCREENSHOT = new URLSearchParams(location.search).has("screenshot");
    buildShell(def);
    refreshIcons();
    window.CBMotion?.init();
    window.CBApi.get("metadata").then((m) => {
      const d = m.data;
      $("#sidebar-range").textContent = `${d.closure_date_range[0]} → ${d.closure_date_range[1]}`;
      $("#asof-badge").textContent = `Data as of ${String(d.as_of).slice(0, 10)}`;
      document.querySelectorAll("[data-range]").forEach((el) => { el.textContent = `${d.closure_date_range[0]} → ${d.closure_date_range[1]}`; });
    }).catch(() => {});
    try {
      if (def.filters !== false) {
        await window.CBFilters.init($("#filterbar"));
        window.CBFilters.onChange((f) => run(f));
      }
      await (def.init ? def.init() : null);
    } catch (e) {
      $("#main-content").innerHTML = errorState(e.message);
      refreshIcons();
      return;
    }
    async function run(f) {
      try {
        await def.load(f || {});
      } catch (e) {
        console.error(e);
        toast(e.message, "error");
        document.querySelectorAll("[data-load-target]").forEach((el) => { el.innerHTML = errorState(e.message); });
      }
      refreshIcons();
      document.body.dataset.ready = "1";
    }
    await run(def.filters !== false ? window.CBFilters.get() : {});
  }

  /* ------------------------------------------------------------ order detail modal (shared) */
  window.CBOrderModal = async function (orderId) {
    const body = modal(`Order ${orderId}`, skeleton(300));
    try {
      const o = (await window.CBApi.get(`orders/${encodeURIComponent(orderId)}`)).data;
      const dotColor = (s) => ({ Delivery: "var(--success)", Return: "var(--warning)", Lost: "var(--danger)", Hold: "var(--warning)", Created: "var(--neutral)" }[s] || "var(--accent)");
      body.innerHTML = `
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px">${statusBadge(o.order_status)} ${slaBadge(o.sla_status)}
          ${o.has_city_change ? `<span class="badge b-accent">City Change</span>` : ""}</div>
        <div class="grid g-2" style="gap:18px">
          <dl class="kv">
            <dt>Route</dt><dd>${esc(o.pickup_city)} → ${esc(o.delivery_city)} <span class="muted">(${esc(o.route_type)})</span></dd>
            ${o.has_city_change ? `<dt>City Change</dt><dd>${esc(o.original_delivery_city)} → ${esc(o.delivery_city)}<div class="muted small">${esc(o.city_change_reason)}</div></dd>` : ""}
            <dt>Picked up</dt><dd>${fmt.dt(o.order_pickup_date)}</dd>
            <dt>Closed</dt><dd>${fmt.dt(o.order_delivery_date)}</dd>
          </dl>
          <dl class="kv">
            <dt>Aging</dt><dd>${fmt.num(o.aging_hours, 2)} h</dd>
            <dt>SLA threshold</dt><dd>${o.sla_hours} h</dd>
            <dt>Margin</dt><dd class="${o.aging_hours > o.sla_hours ? "t-danger" : "t-success"}">${o.aging_hours > o.sla_hours ? "+" : ""}${fmt.num(o.aging_hours - o.sla_hours, 2)} h</dd>
            <dt>Delivery man</dt><dd>#${o.delivery_man_id} ${esc(o.delivery_man_name)} <span class="muted">(${esc(o.working_area)})</span></dd>
          </dl>
        </div>
        <h4 class="sub-h">Order log timeline (${o.timeline.length} events)</h4>
        <ul class="timeline">${o.timeline.map((t) => `<li><span class="dot" style="background:${dotColor(t.current_status)}"></span>
          <div class="t-time">${fmt.dt(t.log_creation_time)} · ${esc(t.city)}</div>
          <div class="t-title">${esc(t.current_status)}</div><div class="t-desc">${esc(t.description)}</div></li>`).join("")}</ul>
        <p class="muted small" style="margin:6px 0 0">Customer identity is not shown on the public dashboard.</p>`;
    } catch (e) {
      body.innerHTML = errorState(e.message);
    }
    refreshIcons();
  };

  window.CB = {
    page, esc, icon, refreshIcons, fmt, statusBadge, slaBadge, riskBadge, meter, debounce, $,
    toast, modal, closeModal, skeleton, emptyState, errorState, kpiCard, insightList, table, downloadCsv, toCsv,
  };
})();
