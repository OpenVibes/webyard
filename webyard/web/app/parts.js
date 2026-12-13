// Site-specific building blocks shared by several screens.
import { h, icon } from "./ui.js";
import { iconUrl } from "./api.js";

export const WORD = { up: "Live", slow: "Slow", down: "Down", paused: "Paused", unknown: "Checking…" };
export const word = (state) => WORD[state] || WORD.unknown;

// status = a small solid dot plus a word, never colour alone
export function statusEl(state) { return h("span", { class: "st-inline", "data-state": state || "unknown" }, h("span", { class: "dot" }), word(state)); }

export function siteIcon(site, size = "m") {
  const w = h("span", { class: "ico " + size, "aria-hidden": "true" });
  if (site.accent) w.style.setProperty("--ac", site.accent);
  const letter = () => { w.classList.add("letter"); w.replaceChildren((site.name || "?").trim().slice(0, 1).toUpperCase() || "?"); };
  if (site.icon?.kind === "emoji" && site.icon.value) { w.classList.add("emoji"); w.textContent = site.icon.value; }
  else w.append(h("img", { src: iconUrl(site.id, site.updated_at), alt: "", loading: "lazy", decoding: "async", onerror: letter }));
  return w;
}

// Bars for a history: values are shares of up checks (0..1) or null.
export function bars(values, titles, cls = "") {
  const box = h("div", { class: "bars " + cls });
  values.forEach((v, i) => {
    const b = h("i", { class: v == null ? "n" : v >= 0.999 ? "u" : v <= 0.001 ? "d" : "p" });
    if (v != null) b.style.height = Math.max(18, Math.round(v * 100)) + "%";
    if (titles?.[i]) b.title = titles[i];
    box.append(b);
  });
  return box;
}

export const pct = (v) => v == null ? "—" : (v >= 0.9995 ? "100" : (v * 100).toFixed(1)) + "%";
export const latency = (s) => s.status?.latency_ms == null ? "" : s.status.latency_ms + " ms";
export const iconBtn = (name, label, onclick, extra = "") => h("button", { type: "button", class: "icon-btn " + extra, title: label, "aria-label": label, onclick }, icon(name));
