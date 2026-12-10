/* Fetch wrapper for the read-only REST API. Relative URLs only (works locally and on Vercel). */
(function () {
  const cache = new Map();

  function qs(params) {
    const p = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") p.set(k, v);
    });
    const s = p.toString();
    return s ? `?${s}` : "";
  }

  async function get(path, params, { useCache = true } = {}) {
    const url = `/api/${path}${qs(params)}`;
    if (useCache && cache.has(url)) return cache.get(url);
    const promise = (async () => {
      let res;
      try {
        res = await fetch(url, { headers: { Accept: "application/json" } });
      } catch (e) {
        throw new Error("Network error — the API could not be reached.");
      }
      let body;
      try {
        body = await res.json();
      } catch (e) {
        throw new Error(`Unexpected response from server (HTTP ${res.status}).`);
      }
      if (!res.ok || body.status !== "success") {
        throw new Error(body?.error?.message || `Request failed (HTTP ${res.status}).`);
      }
      return body;
    })();
    cache.set(url, promise);
    promise.catch(() => cache.delete(url));
    return promise;
  }

  function exportUrl(dataset, params) {
    return `/api/export${qs({ ...params, dataset })}`;
  }

  window.CBApi = { get, qs, exportUrl };
})();
