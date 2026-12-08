/**
 * Client library for interacting with the Driver Drowsiness Monitor backend.
 */

class ApiError extends Error {
  constructor(message, status = 500, details = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}

const API_BASE = (import.meta.env?.VITE_API_BASE_URL || "/api").replace(/\/+$/, "");

async function request(endpoint, options = {}) {
  const url = endpoint.startsWith("http")
    ? endpoint
    : `${API_BASE}${endpoint.startsWith("/") ? "" : "/"}${endpoint}`;

  let response;
  try {
    response = await fetch(url, options);
  } catch (networkError) {
    throw new ApiError(
      "Network connection to backend failed. Please verify 'python server.py' is running.",
      0,
      networkError
    );
  }

  let data = {};
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch {
      data = {};
    }
  }

  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
    throw new ApiError(detail || `Request failed with status ${response.status}`, response.status, data);
  }
  return data;
}

function post(endpoint, body = {}) {
  return request(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const api = {
  health: () => request("/health"),
  createSession: (payload) => post("/sessions", payload),
  simulate: (payload) => post("/simulate", payload),
  importSession: (json) => post("/import", json),
  frame: (id, image, t, mesh = false) => post(`/sessions/${id}/frame`, { image, t, mesh }),
  recalibrate: (id) => post(`/sessions/${id}/recalibrate`),
  end: (id) => post(`/sessions/${id}/end`),
  events: (id) => request(`/sessions/${id}/events`),
  timeline: (id) => request(`/sessions/${id}/timeline`),
  insights: (id) => request(`/sessions/${id}/insights`),
  exportUrl: (id) => `${API_BASE}/sessions/${id}/export`,
};
