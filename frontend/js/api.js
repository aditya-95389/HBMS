/* API client with Bearer token storage and clean error handling */
(function () {
  "use strict";

  const TOKEN_KEY = "hbms_access_token";
  const BASE = ((window.HBMS_CONFIG && window.HBMS_CONFIG.API_BASE_URL) || "").replace(/\/$/, "");

  function getToken() {
    try { return localStorage.getItem(TOKEN_KEY) || ""; } catch (_e) { return ""; }
  }
  function setToken(token) {
    try {
      if (token) localStorage.setItem(TOKEN_KEY, token);
      else localStorage.removeItem(TOKEN_KEY);
    } catch (_e) {}
  }

  async function request(path, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    const fetchOpts = Object.assign({}, options);
    const token = getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
    if (fetchOpts.body && typeof fetchOpts.body === "object" && !(fetchOpts.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
      fetchOpts.body = JSON.stringify(fetchOpts.body);
    }
    fetchOpts.headers = headers;
    const res = await fetch(`${BASE}/api${path}`, fetchOpts);
    let data = {};
    try { data = await res.json(); } catch (_e) {}
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function csvUrl(dataset) {
    const token = encodeURIComponent(getToken());
    return `${BASE}/api/reports/export/${dataset}.csv?token=${token}`;
  }

  window.API = {
    getToken,
    setToken,
    get: (p) => request(p, { method: "GET" }),
    post: (p, body) => request(p, { method: "POST", body }),
    patch: (p, body) => request(p, { method: "PATCH", body }),
    csvUrl,
  };
})();
