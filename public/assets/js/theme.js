/* Theme handling. The first-paint decision is made by the tiny inline script in each page <head>
   (reads localStorage, falls back to prefers-color-scheme) so there is no flash of the wrong theme. */
(function () {
  const KEY = "cb-theme";
  const root = document.documentElement;

  function current() {
    return root.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  function apply(theme, persist) {
    root.setAttribute("data-theme", theme);
    if (persist) localStorage.setItem(KEY, theme);
    document.querySelectorAll("[data-theme-toggle]").forEach((b) => {
      b.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
      b.innerHTML = `<i data-lucide="${theme === "dark" ? "sun" : "moon"}"></i>`;
    });
    if (window.lucide) window.lucide.createIcons();
    window.dispatchEvent(new CustomEvent("cb:themechange", { detail: { theme } }));
  }

  function toggle() {
    // brief color cross-fade between themes (skipped for reduced motion)
    if (root.classList.contains("motion")) {
      root.classList.add("theme-switching");
      clearTimeout(toggle.t);
      toggle.t = setTimeout(() => root.classList.remove("theme-switching"), 320);
    }
    apply(current() === "dark" ? "light" : "dark", true);
  }

  // Follow OS changes only while the user has not chosen explicitly.
  const mq = window.matchMedia("(prefers-color-scheme: dark)");
  mq.addEventListener?.("change", (e) => {
    if (!localStorage.getItem(KEY)) apply(e.matches ? "dark" : "light", false);
  });

  // Keep several open tabs in sync.
  window.addEventListener("storage", (e) => {
    if (e.key === KEY && e.newValue) apply(e.newValue, false);
  });

  window.CBTheme = { current, apply, toggle };
  requestAnimationFrame(() => root.classList.add("theme-ready"));
})();
