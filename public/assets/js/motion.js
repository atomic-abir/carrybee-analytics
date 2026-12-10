/* Motion layer (vanilla JS, no libraries): page entrance stagger, scroll reveals
   (IntersectionObserver), KPI count-up (requestAnimationFrame) and table row fades.
   Progressive enhancement only:
   - content is hidden for animation only after <html class="motion"> is set here;
   - motion is skipped for prefers-reduced-motion and the ?screenshot mode;
   - counters always finish on the exact value the page rendered;
   - a failsafe reveals anything still hidden. */
(function () {
  const root = document.documentElement;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const enabled = () => !reduced.matches && !new URLSearchParams(location.search).has("screenshot");
  if (enabled()) root.classList.add("motion");
  const on = () => root.classList.contains("motion");
  const easeOutCubic = (t) => 1 - Math.pow(1 - t, 3);

  /* ------------------------------------------------------------ KPI count-up */
  const lastValues = new Map();
  const NUM = /^-?[\d,]*\.?\d+$/;
  function countUp(el) {
    const node = el.firstChild;
    if (!node || node.nodeType !== 3) return;
    const final = node.textContent.trim();
    if (!NUM.test(final)) return; // names, dashes, etc. are left as they are
    const target = parseFloat(final.replace(/,/g, ""));
    const decimals = (final.split(".")[1] || "").length;
    const grouped = final.includes(",");
    const key = el.closest(".kpi")?.querySelector(".kpi__label")?.textContent.trim() || final;
    const from = lastValues.has(key) ? lastValues.get(key) : 0; // filter change: count from the previous value
    lastValues.set(key, target);
    if (!on() || from === target) return;
    const format = (v) => v.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals, useGrouping: grouped });
    const duration = Math.min(1100, 700 + Math.log10(Math.abs(target - from) + 1) * 120);
    el.dataset.counting = "1";
    el.setAttribute("aria-label", final + (el.querySelector("small")?.textContent || ""));
    const start = performance.now();
    const step = (now) => {
      if (!el.isConnected) return;
      const t = Math.min(1, (now - start) / duration);
      node.textContent = t < 1 ? format(from + (target - from) * easeOutCubic(t)) : final;
      if (t < 1) requestAnimationFrame(step);
      else { delete el.dataset.counting; el.removeAttribute("aria-label"); }
    };
    node.textContent = format(from);
    requestAnimationFrame(step);
  }

  /* ------------------------------------------------------------ scroll reveal */
  const revealCallbacks = new WeakMap();
  const io = "IntersectionObserver" in window ? new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting) return;
      e.target.classList.add("revealed");
      io.unobserve(e.target);
      const cbs = revealCallbacks.get(e.target);
      if (cbs) { revealCallbacks.delete(e.target); setTimeout(() => cbs.forEach((cb) => cb()), 100); }
    });
  }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 }) : null;

  /** Run cb once el's reveal container is on screen (immediately when motion is off). Used so
      charts below the fold play their entry animation when they scroll into view. */
  function whenVisible(el, cb) {
    const box = el.closest("[data-reveal]");
    if (!box || box.classList.contains("revealed") || !io || !on()) { cb(); return; }
    const list = revealCallbacks.get(box) || [];
    list.push(cb);
    revealCallbacks.set(box, list);
  }

  function reveal(el) {
    io?.unobserve(el);
    el.classList.add("revealed");
    const cbs = revealCallbacks.get(el);
    if (cbs) { revealCallbacks.delete(el); cbs.forEach((cb) => cb()); }
  }

  function setupReveals() {
    const content = document.getElementById("main-content");
    if (!content) return;
    const kids = [...content.children];
    kids.forEach((el, i) => el.style.setProperty("--i", Math.min(i, 6)));
    if (!on() || !io) return;
    const fold = window.innerHeight * 0.92;
    kids.forEach((el) => {
      if (el.getBoundingClientRect().top < fold) return; // above the fold: plays the entrance animation
      const cols = el.matches(".grid") ? [...el.children] : [];
      if (cols.length > 1) {
        el.style.animation = "none";
        cols.forEach((c, i) => { c.dataset.reveal = ""; c.style.setProperty("--i", i); io.observe(c); });
      } else {
        el.dataset.reveal = "";
        el.style.setProperty("--i", 0);
        io.observe(el);
      }
    });
    // failsafe: never leave on-screen content hidden
    setTimeout(() => document.querySelectorAll("[data-reveal]:not(.revealed)").forEach((el) => {
      if (el.getBoundingClientRect().top < window.innerHeight) reveal(el);
    }), 2500);
    // printing: show every section and build every chart, scrolled to or not
    window.addEventListener("beforeprint", () => document.querySelectorAll("[data-reveal]:not(.revealed)").forEach(reveal));
  }

  /* ------------------------------------------------------------ table rows */
  function rows(tbody) {
    if (!on() || !tbody || tbody.querySelector(".skeleton")) return;
    const trs = tbody.querySelectorAll(":scope > tr");
    trs.forEach((tr, i) => tr.style.setProperty("--i", Math.min(i, 15)));
    tbody.classList.remove("rows-in");
    void tbody.offsetWidth; // restart the animation
    tbody.classList.add("rows-in");
  }

  /* ------------------------------------------------------------ dynamic content */
  function scan(node) {
    if (node.nodeType !== 1) return;
    if (node.matches(".kpi__value")) countUp(node);
    node.querySelectorAll(".kpi__value").forEach(countUp);
    const grids = node.matches(".kpi-grid") ? [node] : [...node.querySelectorAll(".kpi-grid")];
    const own = node.closest(".kpi-grid");
    if (own) grids.push(own);
    grids.forEach((g) => g.querySelectorAll(":scope > .kpi").forEach((k, i) => k.style.setProperty("--i", Math.min(i, 12))));
  }

  /* When an entrance animation finishes, release it: the element returns to its exact original
     rendering (a held end state would keep it on its own compositing layer, which subtly changes
     text antialiasing). Display toggles (filter panel, accordion, drawer) still replay it. */
  document.addEventListener("animationend", (e) => {
    if (!e.animationName.startsWith("cb-")) return;
    e.target.getAnimations().forEach((a) => { if (a.animationName === e.animationName) a.cancel(); });
  });

  function init() {
    setupReveals();
    const main = document.getElementById("main-content") || document.body;
    new MutationObserver((muts) => muts.forEach((m) => m.addedNodes.forEach(scan))).observe(main, { childList: true, subtree: true });
    scan(main);
    // smooth collapse/expand: labels fade back in once the sidebar has widened
    document.querySelector("[data-collapse]")?.addEventListener("click", () => {
      document.body.classList.add("sidebar-anim");
      clearTimeout(init.t);
      init.t = setTimeout(() => document.body.classList.remove("sidebar-anim"), 400);
    });
  }

  window.CBMotion = { init, rows, countUp, whenVisible, enabled };
})();
