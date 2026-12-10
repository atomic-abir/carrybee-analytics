(function () {
  const { esc, icon } = CB;
  const ICON = { pdf: "file-text", sql: "database", csv: "sheet", md: "file-code-2", zip: "archive" };

  const dl = (href, title, desc, kind) => `<div class="dl"><span class="dl__icon">${icon(ICON[kind] || "file")}</span>
    <div class="dl__meta"><b>${esc(title)}</b><span>${esc(desc)}</span></div>
    <a class="btn btn--sm" href="${esc(href)}" download>${icon("download")}${esc(kind.toUpperCase())}</a></div>`;

  function renderLive() {
    const f = CBFilters.get();
    const n = CBFilters.activeCount();
    document.getElementById("live-sub").textContent = n ? `${n} filter(s) active — exports contain only matching orders` : "No filters active — exports contain all data";
    const items = [
      ["orders", "Order list", "Non-sensitive order fields with SLA status"],
      ["cities", "City performance report", "Per delivery city: volume, success, returns, SLA, aging"],
      ["pickup-cities", "Pickup city performance", "Per pickup (origin) city"],
      ["sla", "SLA performance report", "All SLA-breached orders with hours over threshold"],
      ["delivery-men", "Delivery personnel report", "Per delivery man: volume, success, returns, SLA, tenure, risk"],
      ["city-changes", "City Change cases", "Q6 fields plus routing context"],
    ];
    document.getElementById("live-dl").innerHTML = items.map(([ds, t, d]) => dl(CBApi.exportUrl(ds, f), t, d, "csv")).join("");
    CB.refreshIcons();
  }

  document.addEventListener("click", (e) => { if (e.target.closest("[data-print-page]")) window.print(); });

  CB.page({
    id: "reports",
    title: "Reports & Downloads",
    section: "Assessment",
    async load() {
      const res = await fetch("assets/downloads/manifest.json", { cache: "no-store" });
      if (!res.ok) throw new Error("Download manifest not found. Run scripts/run_analysis.py and scripts/generate_report.py.");
      const m = await res.json();
      document.getElementById("static-dl").innerHTML = m.files.map((f) => dl(`assets/downloads/${f.file}`, f.title, `${f.description} · ${f.size_kb} KB`, f.kind)).join("");
      renderLive();
    },
  });
})();
