import { t } from "./i18n.js";

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function describe(detail, fallback) {
  if (typeof detail === "string") return t(detail);
  // FastAPI validation errors: [{loc: [...], msg: "..."}]
  if (Array.isArray(detail) && detail[0]?.msg) {
    const field = detail[0].loc?.at(-1);
    return field ? `${field}: ${detail[0].msg}` : detail[0].msg;
  }
  return fallback;
}

export class Api {
  constructor() {
    this.server = "";
    this.token = "";
    this.onUnauthorized = () => {};
  }

  async request(path, { method = "GET", body, auth = true } = {}) {
    const headers = {};
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (auth) headers.Authorization = `Bearer ${this.token}`;

    let response;
    try {
      response = await fetch(this.server + path, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch {
      throw new ApiError(0, t("Can't reach the server. Check your connection and the server address."));
    }

    if (response.status === 401 && auth) this.onUnauthorized();
    if (response.status === 204) return null;

    let data = null;
    try {
      data = await response.json();
    } catch {
      /* not JSON */
    }

    if (!response.ok) {
      const generic = (response.status === 404 || response.status === 405) &&
        ["Not Found", "Method Not Allowed"].includes(data?.detail);
      throw new ApiError(
        response.status,
        generic
          ? t("The server is out of date and doesn't support this yet. Update and restart the server.")
          : describe(data?.detail, `Request failed (${response.status})`),
      );
    }
    return data;
  }

  authConfig() { return this.request("/auth/config", { auth: false }); }
  register(body) { return this.request("/auth/register", { method: "POST", body, auth: false }); }
  async login(email, appPassword) {
    const { token } = await this.request("/auth/login", {
      method: "POST", auth: false, body: { email, app_password: appPassword },
    });
    return token;
  }
  me() { return this.request("/me"); }
  syncNow() { return this.request("/me/sync", { method: "POST" }); }
  reconnectMoodle(body) { return this.request("/me/moodle", { method: "POST", body }); }
  timeline() { return this.request("/me/timeline"); }
  dismissDeadline(id, dismissed) { return this.request(`/me/timeline/${id}`, { method: "PATCH", body: { dismissed } }); }
  updates() { return this.request("/me/updates"); }
  readUpdates() { return this.request("/me/updates/read", { method: "POST" }); }
  conversations() { return this.request("/conversations"); }
  createConversation() { return this.request("/conversations", { method: "POST" }); }
  messages(id) { return this.request(`/conversations/${id}/messages`); }
  send(id, content) { return this.request(`/conversations/${id}/messages`, { method: "POST", body: { content } }); }
  rename(id, title) { return this.request(`/conversations/${id}`, { method: "PATCH", body: { title } }); }
  remove(id) { return this.request(`/conversations/${id}`, { method: "DELETE" }); }
}
