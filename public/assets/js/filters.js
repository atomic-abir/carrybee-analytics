/* Global dashboard filters: options come from /api/filters (actual data), state is persisted in
   localStorage so it carries across pages, and mirrored into the URL for shareable links. */
(function () {
  const KEY = "cb-filters";
  const FIELDS = ["date_from", "date_to", "pickup_city", "delivery_city", "status", "delivery_man", "route", "sla"];
  const LABELS = {
    date_from: "From", date_to: "To", pickup_city: "Pickup", delivery_city: "Delivery",
    status: "Status", delivery_man: "Delivery man", route: "Route", sla: "SLA",
  };
  const STATUS_LABEL = { Delivery: "Delivered", Return: "Returned", Lost: "Lost" };
  let options = null;
  let state = {};
  const listeners = [];

  function load() {
    const url = new URLSearchParams(location.search);
    const fromUrl = {};
    FIELDS.forEach((f) => { if (url.get(f)) fromUrl[f] = url.get(f); });
    if (Object.keys(fromUrl).length) return fromUrl;
    try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; }
  }

  function save() {
    localStorage.setItem(KEY, JSON.stringify(state));
    const url = new URL(location.href);
    FIELDS.forEach((f) => url.searchParams.delete(f));
    Object.entries(state).forEach(([k, v]) => v && url.searchParams.set(k, v));
    history.replaceState(null, "", url);
  }

  function get() { return { ...state }; }
  function activeCount() { return Object.values(state).filter(Boolean).length; }

  function set(next, notify = true) {
    state = {};
    FIELDS.forEach((f) => { if (next[f]) state[f] = String(next[f]); });
    save();
    renderChips();
    syncForm();
    if (notify) listeners.forEach((fn) => fn(get()));
  }
  function patch(partial) { set({ ...state, ...partial }); }
  function reset() { set({}); }
  function onChange(fn) { listeners.push(fn); }

  function valueLabel(k, v) {
    if (k === "status") return STATUS_LABEL[v] || v;
    if (k === "delivery_man" && options) {
      const d = options.delivery_men.find((x) => String(x.id) === String(v));
      return d ? `#${d.id} ${d.name}` : v;
    }
    return v;
  }

  function renderChips() {
    const box = document.getElementById("filter-chips");
    const count = document.getElementById("filter-count");
    if (count) { count.textContent = activeCount(); count.hidden = !activeCount(); }
    if (!box) return;
    const esc = window.CB.esc;
    box.innerHTML = Object.entries(state).map(([k, v]) =>
      `<span class="chip">${esc(LABELS[k])}: <b>${esc(valueLabel(k, v))}</b>
        <button type="button" data-remove="${k}" aria-label="Remove ${esc(LABELS[k])} filter"><i data-lucide="x"></i></button></span>`
    ).join("") + (activeCount() ? `<button class="btn btn--ghost btn--sm" data-reset-filters>Clear all</button>` : "");
    box.hidden = !activeCount();
    box.querySelectorAll("[data-remove]").forEach((b) => b.addEventListener("click", () => {
      const n = get(); delete n[b.dataset.remove]; set(n); window.CB.toast("Filter removed");
    }));
    box.querySelector("[data-reset-filters]")?.addEventListener("click", () => { reset(); window.CB.toast("Filters reset"); });
    window.CB.refreshIcons();
  }

  function opt(value, label, selected) {
    return `<option value="${window.CB.esc(value)}"${selected ? " selected" : ""}>${window.CB.esc(label)}</option>`;
  }

  function buildForm(container) {
    const o = options;
    const s = state;
    const cityOpts = (sel) => opt("", "All cities", !sel) + o.cities.map((c) => opt(c, c, sel === c)).join("");
    container.innerHTML = `
      <form id="filter-form" class="filterbar__grid" autocomplete="off">
        <label class="field">Closure date from
          <input class="input" type="date" name="date_from" min="${o.date_range.min}" max="${o.date_range.max}" value="${s.date_from || ""}"></label>
        <label class="field">Closure date to
          <input class="input" type="date" name="date_to" min="${o.date_range.min}" max="${o.date_range.max}" value="${s.date_to || ""}"></label>
        <label class="field">Pickup city<select class="select" name="pickup_city">${cityOpts(s.pickup_city)}</select></label>
        <label class="field">Delivery city<select class="select" name="delivery_city">${cityOpts(s.delivery_city)}</select></label>
        <label class="field">Order status<select class="select" name="status">${opt("", "All statuses", !s.status)}${o.statuses.map((x) => opt(x, STATUS_LABEL[x] || x, s.status === x)).join("")}</select></label>
        <label class="field">Delivery man<select class="select" name="delivery_man">${opt("", "All delivery men", !s.delivery_man)}${o.delivery_men.map((d) => opt(d.id, `#${d.id} · ${d.name} (${d.working_area})`, String(s.delivery_man) === String(d.id))).join("")}</select></label>
        <label class="field">Route type<select class="select" name="route">${opt("", "Same & outside city", !s.route)}${o.routes.map((x) => opt(x, x, s.route === x)).join("")}</select></label>
        <label class="field">SLA status<select class="select" name="sla">${opt("", "All SLA statuses", !s.sla)}${o.sla_statuses.map((x) => opt(x, x, s.sla === x)).join("")}</select></label>
      </form>
      <div class="filterbar__actions">
        <span class="muted small" style="margin-right:auto;align-self:center">Data range ${o.date_range.min} → ${o.date_range.max} · dates filter on closure date (order_delivery_date)</span>
        <button class="btn" type="button" id="filter-reset"><i data-lucide="rotate-ccw"></i>Reset</button>
        <button class="btn btn--primary" type="button" id="filter-apply"><i data-lucide="check"></i>Apply filters</button>
      </div>`;
    container.querySelector("#filter-apply").addEventListener("click", () => {
      const fd = new FormData(container.querySelector("#filter-form"));
      const next = {};
      fd.forEach((v, k) => { if (v) next[k] = v; });
      if (next.date_from && next.date_to && next.date_from > next.date_to) {
        window.CB.toast("'From' date must be on or before 'To' date", "error");
        return;
      }
      set(next);
      window.CB.toast(activeCount() ? `${activeCount()} filter(s) applied` : "Showing all data", "success");
    });
    container.querySelector("#filter-reset").addEventListener("click", () => { reset(); window.CB.toast("Filters reset"); });
    window.CB.refreshIcons();
  }

  function syncForm() {
    const form = document.getElementById("filter-form");
    if (!form) return;
    FIELDS.forEach((f) => { if (form.elements[f]) form.elements[f].value = state[f] || ""; });
  }

  async function init(container) {
    state = load();
    const res = await window.CBApi.get("filters");
    options = res.data;
    // drop any persisted value that is no longer valid for this dataset
    const valid = {
      pickup_city: options.cities, delivery_city: options.cities, status: options.statuses,
      route: options.routes, sla: options.sla_statuses, delivery_man: options.delivery_men.map((d) => String(d.id)),
    };
    Object.entries(valid).forEach(([k, list]) => { if (state[k] && !list.includes(String(state[k]))) delete state[k]; });
    save();
    if (container) buildForm(container);
    renderChips();
    return options;
  }

  window.CBFilters = { init, get, set, patch, reset, onChange, activeCount, options: () => options, STATUS_LABEL };
})();
