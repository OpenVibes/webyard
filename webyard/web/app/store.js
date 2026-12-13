// Shared state, the live stream (SSE, with polling as the fallback), title and favicon.
import * as api from "./api.js";
import { $, toast } from "./ui.js";

export const state = { me: null, sites: [], loaded: false, q: "", live: false };
const subs = new Set();
export const on = (fn) => { subs.add(fn); return () => subs.delete(fn); };
export const emit = (type, data) => subs.forEach((f) => f(type, data));
export const canEdit = () => state.me && state.me.role !== "member";
export const byId = (id) => state.sites.find((s) => s.id === id);

export function counts(sites = state.sites) {
  const c = { total: sites.length, up: 0, slow: 0, down: 0, unknown: 0, paused: 0 };
  for (const s of sites) c[s.status?.state in c ? s.status.state : "unknown"]++;
  c.live = c.up + c.slow;
  return c;
}

function chrome() {
  const n = counts().down;
  document.title = n ? `${n} down · WebYard` : "WebYard";
  const fav = $("#fav"), href = n ? "icon-down.svg" : "icon.svg";
  if (fav && fav.getAttribute("href") !== href) fav.setAttribute("href", href);
}

export async function loadSites() {
  const r = await api.get("/sites");
  state.sites = r.sites; state.loaded = true;
  chrome(); emit("sites");
}
export function setSite(site) {
  const i = state.sites.findIndex((s) => s.id === site.id);
  if (i < 0) state.sites.push(site); else state.sites[i] = site;
  chrome(); emit("status", site.id);
}
export const setQuery = (q) => { state.q = q; emit("q"); };

// ---- live ----
let es = null, poll = null, retry = null, wait = 1000, running = false;
function say(ev) {
  const at = ev.site_name || ev.site_id;
  if (ev.to === "down") toast(`${at} went down${ev.message ? ": " + ev.message : ""}`, "bad");
  else if (ev.from === "down" && (ev.to === "up" || ev.to === "slow")) toast(`${at} is back`, "good");
}
function connect() {
  if (!running) return;
  es = new EventSource("/api/v1/stream");
  es.onopen = () => { wait = 1000; state.live = true; clearInterval(poll); poll = null; loadSites().catch(() => {}); emit("live"); };
  es.addEventListener("status", (e) => {
    const d = JSON.parse(e.data), s = byId(d.id);
    if (s) { s.status = d.status; chrome(); emit("status", d.id); }
  });
  es.addEventListener("sites", () => loadSites().catch(() => {}));
  es.addEventListener("event", (e) => { const ev = JSON.parse(e.data); say(ev); emit("event", ev); });
  es.onerror = () => {
    es.close(); es = null; state.live = false; emit("live");
    if (!poll) poll = setInterval(() => loadSites().catch(() => {}), 30000);
    retry = setTimeout(connect, wait); wait = Math.min(wait * 2, 30000);
  };
}
export function startLive() { if (running) return; running = true; connect(); }
export function stopLive() { running = false; es?.close(); es = null; clearInterval(poll); poll = null; clearTimeout(retry); state.live = false; }
