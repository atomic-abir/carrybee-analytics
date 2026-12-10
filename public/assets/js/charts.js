/* Chart.js helpers. Charts are created from factories that read the live CSS theme tokens,
   so a theme switch simply rebuilds every registered chart with the new colors. */
(function () {
  const registry = new Map();
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function palette() {
    return {
      text: css("--text"), text2: css("--text-2"), text3: css("--text-3"), grid: css("--grid"),
      surface: css("--surface"), border: css("--border"),
      success: css("--success"), warning: css("--warning"), danger: css("--danger"),
      neutral: css("--neutral"), accent: css("--accent"), brand: css("--brand-yellow"),
      series: [1, 2, 3, 4, 5, 6, 7, 8].map((i) => css(`--series-${i}`)),
    };
  }

  const STATUS_COLOR = (p) => ({ Delivery: p.success, Return: p.warning, Lost: p.danger });
  const SLA_COLOR = (p) => ({ Compliant: p.success, Breached: p.danger, Unknown: p.neutral });

  function applyDefaults() {
    const p = palette();
    const C = window.Chart;
    C.defaults.font.family = "Inter, system-ui, sans-serif";
    C.defaults.font.size = 12;
    C.defaults.color = p.text2;
    C.defaults.borderColor = p.grid;
    C.defaults.maintainAspectRatio = false;
    C.defaults.animation.duration = window.CB_SCREENSHOT ? 0 : 750;
    C.defaults.animation.easing = "easeOutQuart";
    C.defaults.plugins.legend.labels.usePointStyle = true;
    C.defaults.plugins.legend.labels.pointStyle = "rectRounded";
    C.defaults.plugins.legend.labels.boxWidth = 10;
    C.defaults.plugins.legend.labels.boxHeight = 10;
    C.defaults.plugins.legend.labels.padding = 14;
    C.defaults.plugins.legend.labels.color = p.text2;
    const tt = C.defaults.plugins.tooltip;
    tt.backgroundColor = document.documentElement.dataset.theme === "dark" ? "#1E293B" : "#1F2329";
    tt.titleColor = "#F8FAFC";
    tt.bodyColor = "#E2E8F0";
    tt.borderColor = document.documentElement.dataset.theme === "dark" ? "#33425A" : "#1F2329";
    tt.borderWidth = 1;
    tt.padding = 10;
    tt.cornerRadius = 8;
    tt.boxPadding = 4;
    tt.usePointStyle = true;
    tt.titleFont = { weight: "600" };
    C.defaults.elements.bar.borderRadius = 4;
    C.defaults.elements.line.borderWidth = 2;
    C.defaults.elements.line.tension = 0.25;
    C.defaults.elements.point.radius = 0;
    C.defaults.elements.point.hoverRadius = 5;
    C.defaults.elements.point.hitRadius = 10;
    C.defaults.elements.arc.borderWidth = 2;
    C.defaults.elements.arc.borderColor = p.surface;
    C.defaults.scale.grid.color = p.grid;
    C.defaults.scale.border = { display: false };
    C.defaults.scale.ticks.color = p.text2;
  }

  function build(entry) {
    applyDefaults();
    const cfg = entry.factory(palette());
    entry.chart = new window.Chart(entry.canvas, cfg);
    entry.type = cfg.type;
    entry.inlinePlugins = !!cfg.plugins;
    return entry.chart;
  }

  /** Update an existing chart in place so filter and theme changes transition smoothly
      instead of redrawing from zero. Returns false when a full rebuild is needed. */
  function morph(entry) {
    if (!entry.chart || entry.inlinePlugins) return false;
    applyDefaults();
    const cfg = entry.factory(palette());
    if (cfg.type !== entry.type || cfg.plugins) return false;
    try {
      entry.chart.data = cfg.data;
      entry.chart.options = cfg.options || {};
      entry.chart.update();
      return true;
    } catch (e) {
      return false;
    }
  }

  function create(canvasOrId, factory) {
    const canvas = typeof canvasOrId === "string" ? document.getElementById(canvasOrId) : canvasOrId;
    if (!canvas) return null;
    const key = canvas.id || canvas;
    const prev = registry.get(key);
    if (prev && prev.canvas === canvas && prev.chart) {
      prev.factory = factory;
      if (morph(prev)) return prev.chart;
      prev.chart.destroy();
      return build(prev);
    }
    if (prev?.chart) prev.chart.destroy();
    const entry = { factory, canvas, chart: null };
    registry.set(key, entry);
    // charts below the fold are built (and so animate) when they scroll into view
    const go = () => { if (registry.get(key) === entry && !entry.chart && document.body.contains(canvas)) build(entry); };
    if (window.CBMotion) window.CBMotion.whenVisible(canvas, go); else go();
    return entry.chart;
  }

  function rebuildAll() {
    registry.forEach((entry, key) => {
      if (!document.body.contains(entry.canvas)) { entry.chart?.destroy(); registry.delete(key); return; }
      if (!entry.chart) return; // not built yet; it will pick up the current theme when it is
      if (!morph(entry)) { entry.chart.destroy(); build(entry); }
    });
  }
  window.addEventListener("cb:themechange", rebuildAll);

  /* ------------------------------------------------------------ axis helpers */
  const pctAxis = (max = 100) => ({ min: 0, max, ticks: { callback: (v) => `${v}%` } });
  const countAxis = () => ({ beginAtZero: true, ticks: { precision: 0 } });
  const noGrid = { grid: { display: false } };

  /** Rounded data-end anchored to the baseline + 2px surface gap between stacked segments. */
  function barDataset(label, data, color, p, extra = {}) {
    return {
      label, data, backgroundColor: color, hoverBackgroundColor: color,
      borderColor: p.surface, borderWidth: extra.stacked ? { top: 2 } : 0, borderSkipped: "start",
      borderRadius: 4, maxBarThickness: 34, categoryPercentage: 0.72, barPercentage: 0.9, ...extra,
    };
  }
  function hbarDataset(label, data, color, p, extra = {}) {
    return { ...barDataset(label, data, color, p, extra), borderWidth: extra.stacked ? { right: 2 } : 0, maxBarThickness: 22 };
  }
  function lineDataset(label, data, color, extra = {}) {
    return {
      label, data, borderColor: color, backgroundColor: color, pointBackgroundColor: color,
      pointHoverBorderColor: "#fff", pointHoverBorderWidth: 2, fill: false, ...extra,
    };
  }

  const fmtPct = (v) => (v === null || v === undefined ? "—" : `${Number(v).toFixed(1)}%`);
  const tooltipPct = { callbacks: { label: (c) => ` ${c.dataset.label}: ${fmtPct(c.parsed.y ?? c.parsed.x ?? c.parsed)}` } };

  window.CBCharts = {
    create, rebuildAll, palette, STATUS_COLOR, SLA_COLOR,
    pctAxis, countAxis, noGrid, barDataset, hbarDataset, lineDataset, tooltipPct, fmtPct,
    get: (id) => registry.get(id)?.chart,
  };
})();
