import * as api from "./api.js";
import { $, h, icon, menu, toast, oops } from "./ui.js";
import { state, on, loadSites, startLive, stopLive, setQuery, canEdit, counts } from "./store.js";
import { gate } from "./pages/auth.js";
import { yardPage } from "./pages/yard.js";
import { sitePage } from "./pages/site.js";
import { formPage } from "./pages/form.js";
import { eventsPage } from "./pages/events.js";
import { discoverPage } from "./pages/discover.js";
import { settingsPage } from "./pages/settings.js";
import { openPalette } from "./pages/palette.js";
import { openQr } from "./pages/qr.js";

export function where() {
  const [path, query = ""] = (location.hash.slice(1) || "/").split("?");
  return { path, params: new URLSearchParams(query) };
}
export function go(hash) { if (location.hash === hash) render(); else location.hash = hash; }

const routes = [
  [/^\/$/, yardPage],
  [/^\/events$/, eventsPage],
  [/^\/discover$/, discoverPage],
  [/^\/settings$/, settingsPage],
  [/^\/new$/, formPage],
  [/^\/site\/([\w-]+)$/, sitePage],
  [/^\/site\/([\w-]+)\/edit$/, formPage],
];
const SECTIONS = [["/", "Yard"], ["/events", "Events"], ["/discover", "Discover"]];

// ---- top bar (built once per sign-in; only the highlights change) ----
function buildTop() {
  const top = $("#top"), q = h("input", { id: "q", type: "search", placeholder: "Search sites", "aria-label": "Search sites", autocomplete: "off", value: state.q,
    onkeydown: (e) => { if (e.key === "Escape") q.blur(); },
    oninput: () => { setQuery(q.value); if (where().path !== "/") location.hash = "#/"; } });
  const badge = h("span", { class: "badge", hidden: true });
  const links = SECTIONS.map(([p, t]) => h("a", { href: "#" + p, "data-path": p }, t, p === "/" ? badge : null));
  const me = h("button", { class: "me", type: "button", "aria-label": "Account menu", "aria-haspopup": "menu",
    onclick: (e) => menu(e.currentTarget, [{ head: state.me.name || state.me.email }, { head: state.me.email, }, { label: "Settings", run: () => go("#/settings") },
      { label: "Command palette (Ctrl K)", run: openPalette },
      { label: "Sign out", run: async () => { try { await api.post("/auth/logout"); } catch { /* cookie may be gone already */ } signedOut(); } }]) },
    (state.me.name || state.me.email || "?").trim()[0].toUpperCase());
  const burger = h("button", { class: "icon-btn burger", type: "button", "aria-label": "Menu", "aria-expanded": "false",
    onclick: () => { const o = top.classList.toggle("open"); burger.setAttribute("aria-expanded", o); } }, icon("list", 20));
  top.replaceChildren(h("div", { class: "bar" },
    h("a", { class: "brand", href: "#/", "aria-label": "WebYard, the yard" }, h("img", { src: "icon.svg", alt: "", width: 24, height: 24 }), h("span", {}, "WebYard")),
    h("nav", { "aria-label": "Sections" }, links),
    h("label", { class: "search" }, icon("search", 15), q, h("kbd", {}, "/")),
    canEdit() ? h("a", { class: "btn primary small add", href: "#/new" }, icon("plus", 15), h("span", {}, "New site")) : null,
    me, burger));
  mark();
}
function mark() {
  const { path } = where();
  document.querySelectorAll("#top nav a").forEach((a) => {
    const p = a.dataset.path;
    a.toggleAttribute("aria-current", p === "/" ? path === "/" || path.startsWith("/site") || path === "/new" : path === p);
    if (a.hasAttribute("aria-current")) a.setAttribute("aria-current", "page");
  });
  $("#top")?.classList.remove("open");
}
function badge() {
  const b = $("#top .badge"); if (!b) return;
  const n = counts().down; b.hidden = !n; b.textContent = n ? n + " down" : "";
}
on((t) => { if (t === "status" || t === "sites") badge(); });

function signedOut() {
  state.me = null; state.sites = []; state.loaded = false; stopLive();
  $("#top").replaceChildren(); document.title = "WebYard"; render();
}
addEventListener("signed-out", () => { if (state.me) { toast("You were signed out.", "bad"); signedOut(); } });

// ---- routing ----
let seq = 0, dispose = null;
export async function render() {
  const mine = ++seq, main = $("#main"), { path, params } = where();
  dispose?.(); dispose = null;
  if (!state.me) {
    try { state.me = (await api.get("/auth/me")).user; }
    catch (e) {
      if (mine !== seq) return;
      if (e.status && e.status !== 401) { main.replaceChildren(h("div", { class: "lonely" }, h("h1", {}, "Can't open WebYard"), h("p", { class: "dim" }, e.message), h("button", { class: "btn", onclick: () => render() }, "Try again"))); return; }
      const s = await api.get("/auth/state").catch(() => ({ needs_owner: false, registration_open: false }));
      if (mine !== seq) return;
      return main.replaceChildren(gate(s, async (user) => { state.me = user; location.hash = "#/"; render(); }));
    }
  }
  if (mine !== seq) return;
  if (!$("#top .bar")) buildTop();
  if (!state.loaded) { try { await loadSites(); } catch (e) { if (mine !== seq) return; main.replaceChildren(h("div", { class: "lonely" }, h("h1", {}, "Can't load your sites"), h("p", { class: "dim" }, e.message), h("button", { class: "btn", onclick: () => render() }, "Try again"))); return; } }
  if (mine !== seq) return;
  startLive(); badge(); mark();
  const hit = routes.map(([re, fn]) => [path.match(re), fn]).find(([m]) => m);
  if (!hit) return go("#/");
  main.replaceChildren();
  try { dispose = (await hit[1](main, params, hit[0])) || null; } catch (e) { if (mine === seq) main.replaceChildren(h("div", { class: "lonely" }, h("h1", {}, "Something went wrong"), h("p", { class: "dim" }, e.message))); return; }
  if (mine !== seq) { dispose?.(); dispose = null; return; }
  if (!params.has("keep")) scrollTo(0, 0);
}
addEventListener("hashchange", render);

// ---- keyboard ----
const typing = (t) => t && (t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName));
let g = 0;
addEventListener("keydown", (e) => {
  if (!state.me) return;
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); if (!$("dialog.pal")) openPalette(); return; }
  if (e.metaKey || e.ctrlKey || e.altKey || typing(e.target) || $("dialog[open]")) return;
  const k = e.key;
  if (k === "/") { e.preventDefault(); $("#q")?.focus(); }
  else if (k === "n" && canEdit()) go("#/new");
  else if (k === "g") g = Date.now();
  else if (g && Date.now() - g < 1200 && k === "e") { g = 0; go("#/events"); }
  else if (g && Date.now() - g < 1200 && k === "d") { g = 0; go("#/discover"); }
  else if (g && Date.now() - g < 1200 && k === "y") { g = 0; go("#/"); }
  else if (k === "i" || k === "q") { const c = $(".card:hover") || $(".card:focus-within"); if (c) k === "q" ? openQr(c.dataset.id) : go("#/site/" + c.dataset.id); }
  else if (k === "Escape" && document.activeElement === $("#q")) $("#q").blur();
});

render();
