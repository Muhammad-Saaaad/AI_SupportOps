const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
const TOKEN_KEY = "cartnest.token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized = () => {};
export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler;
}

function describeError(status, body) {
  const detail = body?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc: [...], msg: "..."}]
    return detail
      .map((d) => `${(d.loc || []).filter((p) => p !== "body").join(".")}: ${d.msg}`)
      .join("; ");
  }
  if (status === 0) return "Can't reach the API. Check that the backend is running.";
  return `Request failed (${status})`;
}

export async function request(path, { method = "GET", body, query } = {}) {
  const url = new URL(API_URL + path);
  if (query) {
    Object.entries(query).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, value);
    });
  }
  const headers = {};
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, describeError(0));
  }

  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && token) onUnauthorized();
    throw new ApiError(response.status, describeError(response.status, data));
  }
  return data;
}

// The existing list APIs return arrays without a total. Read every batch so
// client-side search and pagination include records beyond the first response.
export async function loadAllRows(load, query) {
  const rows = [];
  const limit = 500;
  let batch;
  do {
    batch = await load({ ...query, offset: rows.length, limit });
    rows.push(...batch);
  } while (batch.length === limit);
  return rows;
}

export const api = {
  // auth
  login: (email, password) => request("/auth/login", { method: "POST", body: { email, password } }),
  adminLogin: (email, password) =>
    request("/auth/admin/login", { method: "POST", body: { email, password } }),
  register: (payload) => request("/auth/register", { method: "POST", body: payload }),
  me: () => request("/auth/me"),

  // catalog / customers / orders
  products: (query) => request("/products", { query: { limit: 500, ...query } }),
  product: (id) => request(`/products/${encodeURIComponent(id)}`),
  createProduct: (body) => request("/products", { method: "POST", body }),
  updateProduct: (id, body) => request(`/products/${id}`, { method: "PATCH", body }),
  deleteProduct: (id) => request(`/products/${id}`, { method: "DELETE" }),

  customers: (query) => request("/customers", { query: { limit: 500, ...query } }),
  customer: (id) => request(`/customers/${id}`),
  createCustomer: (body) => request("/customers", { method: "POST", body }),
  updateCustomer: (id, body) => request(`/customers/${id}`, { method: "PATCH", body }),
  deleteCustomer: (id) => request(`/customers/${id}`, { method: "DELETE" }),

  orders: (query) => request("/orders", { query: { limit: 500, ...query } }),
  order: (id) => request(`/orders/${id}`),
  createOrder: (body) => request("/orders", { method: "POST", body }),
  checkout: (body) => request("/orders/checkout", { method: "POST", body }),
  updateOrder: (id, body) => request(`/orders/${id}`, { method: "PATCH", body }),
  deleteOrder: (id) => request(`/orders/${id}`, { method: "DELETE" }),

  // tickets
  tickets: (query) => request("/tickets", { query: { limit: 500, ...query } }),
  ticket: (id) => request(`/tickets/${id}`),
  ticketReplies: (id) => request(`/tickets/${id}/replies`),
  ticketEvents: (id) => request(`/tickets/${id}/events`),
  createTicket: (body) => request("/tickets", { method: "POST", body }),
  updateTicket: (id, body) => request(`/tickets/${id}`, { method: "PATCH", body }),
  deleteTicket: (id) => request(`/tickets/${id}`, { method: "DELETE" }),

  // approvals
  approvals: (query) => request("/approvals", { query: { limit: 500, ...query } }),
  requestApproval: (body) => request("/approvals", { method: "POST", body }),
  reviewApproval: (id, body) => request(`/approvals/${id}/review`, { method: "POST", body }),

  // admin
  stats: () => request("/admin/stats"),
  users: () => request("/admin/users"),
  createUser: (body) => request("/admin/users", { method: "POST", body }),
  updateUser: (id, body) => request(`/admin/users/${id}`, { method: "PATCH", body }),
  deleteUser: (id) => request(`/admin/users/${id}`, { method: "DELETE" }),

  // agent
  ask: (body) => request("/support/ask", { method: "POST", body }),
};
