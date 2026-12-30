// Talks to the server. The session is an HttpOnly cookie, so there is no token to keep here.
export class ApiError extends Error {
  constructor(status, body) {
    super(typeof body?.detail === "string" ? body.detail : Array.isArray(body?.detail) ? body.detail.map((d) => d.msg).join("; ") : status === 0 ? "Can't reach the server." : `The server answered ${status}.`);
    this.status = status;
  }
}

async function call(method, path, body, form) {
  const opt = { method, headers: {}, credentials: "same-origin" };
  if (method !== "GET") opt.headers["X-WebYard"] = "1";
  if (form) opt.body = form;
  else if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  let r;
  try { r = await fetch("/api/v1" + path, opt); } catch { throw new ApiError(0, null); }
  const json = await r.json().catch(() => null);
  if (!r.ok) {
    if (r.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("signed-out"));
    throw new ApiError(r.status, json);
  }
  return json;
}

export const get = (p) => call("GET", p);
export const post = (p, b = {}) => call("POST", p, b);
export const patch = (p, b) => call("PATCH", p, b);
export const del = (p) => call("DELETE", p);
export const uploadIcon = (id, file) => { const f = new FormData(); f.append("file", file, file.name); return call("PUT", `/sites/${encodeURIComponent(id)}/icon`, undefined, f); };
export const qrUrl = (id, link, v = "") => `/api/v1/sites/${encodeURIComponent(id)}/qr?v=${encodeURIComponent(v)}${link < 0 ? "" : "&link=" + link}`;
export const iconUrl = (id, v = "") => `/api/v1/sites/${encodeURIComponent(id)}/icon?v=${encodeURIComponent(v)}`;
