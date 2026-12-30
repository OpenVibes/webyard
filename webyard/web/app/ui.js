// Small DOM helpers. Text is always set as text, never as HTML. Styles are set through the CSSOM (no inline style attributes: CSP).
export function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith("aria-") && typeof v === "boolean") { el.setAttribute(k, String(v)); continue; }   // "false" is a value here
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "style") for (const [p, x] of Object.entries(v)) p.startsWith("--") ? el.style.setProperty(p, x) : (el.style[p] = x);
    else if (k === "list" || k === "form") el.setAttribute(k, v);
    else if (k in el && typeof v !== "string") el[k] = v;
    else if (k === "value") el.value = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false));
  return el;
}
export const $ = (s, r = document) => r.querySelector(s);

const PATHS = {
  plus: "M12 5v14M5 12h14", search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16.5 16.5 21 21", copy: "M9 9h10v11H9zM5 15V4h10",
  info: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v5.5M12 7.6v.01", more: "M5 12h.01M12 12h.01M19 12h.01", pin: "M9 4h6l-1 6 3 3H7l3-3zM12 13v7",
  ext: "M14 4h6v6M20 4l-9 9M18 14v5H5V6h5", refresh: "M20 11a8 8 0 0 0-14-4L4 9M4 4v5h5M4 13a8 8 0 0 0 14 4l2-2M20 20v-5h-5",
  bin: "M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13", pause: "M8 5v14M16 5v14", play: "M7 5l12 7-12 7z", edit: "M4 20h4L19 9l-4-4L4 16zM13 7l4 4",
  apps: "M5 5h.01M12 5h.01M19 5h.01M5 12h.01M12 12h.01M19 12h.01M5 19h.01M12 19h.01M19 19h.01",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", list: "M4 6h16M4 12h16M4 18h16", x: "M6 6l12 12M18 6 6 18", check: "M5 12.5 10 17l9-10",
  qr: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2.5v2.5H14zM20 14v2.5M14 20h2.5M20 20h-.01",
  back: "M15 5l-7 7 7 7", up: "M6 15l6-6 6 6", down: "M6 9l6 6 6-6",
};
export function icon(name, size = 16) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor", "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", class: "i" })) s.setAttribute(k, v);
  p.setAttribute("d", PATHS[name]); s.append(p); return s;
}

export function toast(text, kind = "") {
  const t = h("div", { class: "toast " + kind }, text), box = $("#toasts");
  box.popover = "manual"; if (box.matches(":popover-open")) box.hidePopover();
  box.append(t); box.showPopover();   // again each time, so it sits above any dialog
  setTimeout(() => t.classList.add("out"), 3800);
  setTimeout(() => { t.remove(); if (!box.children.length && box.matches(":popover-open")) box.hidePopover(); }, 4200);
}
export const oops = (e) => toast(e.message || String(e), "bad");

export async function copy(text, done = "Copied") {
  try { await navigator.clipboard.writeText(text); } catch {  // plain-HTTP pages have no Clipboard API
    const t = h("textarea", { style: { position: "fixed", opacity: 0 } }); t.value = text;
    document.body.append(t); t.select(); document.execCommand("copy"); t.remove();
  }
  toast(done, "good");
}

const ms = Date.parse;
export function dur(iso) {   // "3 min", "2 h"
  const s = Math.max(0, (Date.now() - ms(iso)) / 1000);
  if (s < 60) return Math.round(s) + " s";
  if (s < 3600) return Math.round(s / 60) + " min";
  if (s < 86400) return Math.round(s / 3600) + " h";
  return Math.round(s / 86400) + " d";
}
export function ago(iso) { if (!iso) return "never"; return Math.abs(Date.now() - ms(iso)) < 5000 ? "just now" : dur(iso) + " ago"; }
export const when = (iso) => new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "medium" });
export const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
export function hostPort(url) { try { return new URL(url).host; } catch { return url || ""; } }

// Who can open an address: null when it looks public, otherwise a sentence about what the phone needs.
export function reach(url) {
  let host; try { host = new URL(url).hostname.replace(/^\[|\]$/g, ""); } catch { return null; }
  const [a, b] = /^\d+(\.\d+){3}$/.test(host) ? host.split(".").map(Number) : [];
  if (host === "localhost" || host.endsWith(".localhost") || a === 127 || host === "::1") return "This address only works on the server itself, not on a phone.";
  if ((a === 100 && b >= 64 && b < 128) || host.endsWith(".ts.net") || host.startsWith("fd7a:115c:a1e0:")) return "Opens only on phones connected to your Tailscale network.";
  if (a === 10 || (a === 172 && b >= 16 && b < 32) || (a === 192 && b === 168) || (a === 169 && b === 254) || /^f[cde]/.test(host) && host.includes(":") || /\.(local|lan|home|internal|home\.arpa)$/.test(host) || (!host.includes(".") && !host.includes(":"))) return "Opens only on phones on the same network.";
  return null;
}

export function dialog(title, body, actions = [], cls = "") {
  const d = h("dialog", { class: "dlg " + cls, "aria-label": title });
  const close = () => d.close();
  d.append(h("form", { method: "dialog", class: "dlg-in", onsubmit: (e) => e.preventDefault() },
    h("header", {}, h("h2", {}, title), h("button", { type: "button", class: "icon-btn", "aria-label": "Close", onclick: close }, icon("x"))),
    h("div", { class: "dlg-body" }, body),
    actions.length ? h("footer", {}, actions.map((a) => h("button", {
      type: a.primary ? "submit" : "button", class: "btn " + (a.primary ? "primary" : a.danger ? "danger" : ""),
      onclick: async (e) => {
        e.preventDefault();
        const b = e.currentTarget; b.disabled = true;
        try { if (await a.run?.() !== false) close(); } catch (err) { oops(err); } finally { b.disabled = false; }
      } }, a.label))) : null));
  d.addEventListener("close", () => d.remove());
  d.addEventListener("mousedown", (e) => e.target === d && close());
  document.body.append(d); d.showModal();
  return { el: d, close };
}
export const confirmBox = (title, text, label, run) => dialog(title, h("p", {}, text), [{ label: "Cancel" }, { label, danger: true, run }]);

export function field(label, input, hint) {
  return h("label", { class: "field" }, h("span", {}, label), input, hint ? h("small", {}, hint) : null);
}
export const empty = (title, text, ...more) => h("div", { class: "empty" }, h("img", { src: "icon.svg", alt: "", width: 44, height: 44 }), h("h2", {}, title), h("p", {}, text), ...more);

// A small floating menu next to a button. items: {label, run, danger, off} or {head: "text"}.
export function menu(anchor, items) {
  document.querySelector(".menu")?.remove();
  const m = h("div", { class: "menu", role: "menu" }, items.filter(Boolean).map((it) => it.head
    ? h("div", { class: "menu-head" }, it.head)
    : h("button", { type: "button", role: "menuitem", class: it.danger ? "bad" : "", disabled: !!it.off, onclick: () => { close(); it.run(); } }, it.label)));
  const close = () => { m.remove(); removeEventListener("pointerdown", away, true); removeEventListener("keydown", esc, true); };
  const away = (e) => { if (!m.contains(e.target)) close(); };
  const esc = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); anchor.focus(); } };
  (anchor.closest("dialog") || document.body).append(m);   // a modal dialog covers everything outside it
  const r = anchor.getBoundingClientRect(), w = m.offsetWidth;
  m.style.top = Math.min(r.bottom + 4, innerHeight - m.offsetHeight - 8) + "px";
  m.style.left = Math.max(8, Math.min(r.right - w, innerWidth - w - 8)) + "px";
  setTimeout(() => { addEventListener("pointerdown", away, true); addEventListener("keydown", esc, true); });
  m.querySelector("button:not(:disabled)")?.focus();
  return close;
}
