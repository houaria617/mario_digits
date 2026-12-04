/**
 * API client wrapper for Super Mario Digit Quest backend.
 */
(function () {
  const TOKEN_KEY = "mario_player_token";
  const ADMIN_TOKEN_KEY = "mario_admin_token";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY) || "";
  }

  function setToken(token) {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  }

  function getAdminToken() {
    return sessionStorage.getItem(ADMIN_TOKEN_KEY) || "";
  }

  function setAdminToken(token) {
    if (token) sessionStorage.setItem(ADMIN_TOKEN_KEY, token);
    else sessionStorage.removeItem(ADMIN_TOKEN_KEY);
  }

  async function request(path, options = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
    const token = getToken();
    if (token && !headers.Authorization) {
      headers.Authorization = `Bearer ${token}`;
    }
    const adminToken = getAdminToken();
    if (adminToken && !headers["X-Admin-Token"]) {
      headers["X-Admin-Token"] = adminToken;
    }

    const res = await fetch(path, {
      ...options,
      headers,
      credentials: "same-origin",
    });

    const contentType = res.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await res.json() : await res.text();

    if (!res.ok) {
      const err = new Error((data && data.message) || `Request failed (${res.status})`);
      err.status = res.status;
      err.code = data && data.error;
      err.data = data;
      throw err;
    }
    return data;
  }

  window.MarioAPI = {
    getToken,
    setToken,
    getAdminToken,
    setAdminToken,
    publicStats: () => request("/api/stats/public"),
    quickStart: (payload = {}) => request("/api/player/start", { method: "POST", body: JSON.stringify(payload) }),
    updateProfile: (payload) => request("/api/player/profile", { method: "PATCH", body: JSON.stringify(payload) }),
    me: () => request("/api/auth/me"),
    nextDigit: (exclude) =>
      request(exclude !== undefined && exclude !== null ? `/api/game/next-digit?exclude=${exclude}` : "/api/game/next-digit"),
    submitSample: (payload) => request("/api/samples", { method: "POST", body: JSON.stringify(payload) }),
    dashboard: () => request("/api/player/dashboard"),
    leaderboard: () => request("/api/leaderboard"),
    adminLogin: (passcode) => request("/api/admin/login", { method: "POST", body: JSON.stringify({ passcode }) }),
    adminStatus: () => request("/api/admin/status"),
    adminOverview: () => request("/api/admin/overview"),
    adminSamples: (params = {}) => {
      const qs = new URLSearchParams(params).toString();
      return request(`/api/admin/samples${qs ? "?" + qs : ""}`);
    },
    adminRemoveSample: (id, reason) =>
      request(`/api/admin/samples/${encodeURIComponent(id)}/remove`, {
        method: "POST",
        body: JSON.stringify({ reason }),
      }),
    adminRestoreSample: (id) =>
      request(`/api/admin/samples/${encodeURIComponent(id)}/restore`, { method: "POST", body: "{}" }),
    adminExportUrl: () => {
      const t = getAdminToken();
      return t ? `/api/admin/export?admin_token=${encodeURIComponent(t)}` : "/api/admin/export";
    },
  };
})();
