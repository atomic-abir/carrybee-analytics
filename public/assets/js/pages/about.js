(function () {
  CB.page({
    id: "about",
    title: "About Project",
    section: "Assessment",
    filters: false,
    async load() {
      const d = (await CBApi.get("data-quality")).data;
      document.getElementById("method").innerHTML = `<ul>${d.assumptions.map((a) => `<li>${CB.esc(a)}</li>`).join("")}</ul>
        <p class="muted small">Full detail: <a href="data-quality.html">Data Quality</a> and <a href="sql-assessment.html">SQL Assessment</a>.</p>`;
    },
  });
})();
