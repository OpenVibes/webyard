import * as api from "../api.js";
import { h, icon, menu, copy, oops, hostPort, dur, empty } from "../ui.js";
import { state, on, byId, counts, canEdit, setSite } from "../store.js";
import { siteIcon, bars, statusEl, word, pct, latency, iconBtn } from "../parts.js";
import { go } from "../app.js";

const VIEW = "webyard.view";
let fState = "all", fGroup = "", view = localStorage.getItem(VIEW) === "list" ? "list" : "cards";
let entered = false;   // cards stagger in once, on the first draw

const byOrder = (a, b) => (a.order - b.order) || a.name.localeCompare(b.name);
const hay = (s) => [s.name, s.url, s.group, s.description, (s.tags || []).join(" ")].join(" ").toLowerCase();
const filtered = () => fState !== "all" || fGroup || state.q.trim();

function visible() {
  const q = state.q.trim().toLowerCase();
  return state.sites.filter((s) => (fState === "all" || s.status?.state === fState) && (!fGroup || (s.group || "") === fGroup) && (!q || hay(s).includes(q)));
}
// Pinned first, then group headings (in the order of their first site), then `order`.
export function sections(list, all = false) {
  const pinned = list.filter((s) => s.pinned).sort(byOrder), groups = new Map();
  for (const s of list.filter((x) => !x.pinned).sort(byOrder)) { const g = s.group || ""; if (!groups.has(g)) groups.set(g, []); groups.get(g).push(s); }
  const named = [...groups.keys()].filter(Boolean), out = [];
  if (pinned.length) out.push({ key: "\0pin", title: "Pinned", sites: pinned });
  for (const g of named) out.push({ key: g, title: g, sites: groups.get(g) });
  if (groups.has("")) out.push({ key: "", title: out.length ? "Other" : "", sites: groups.get("") });
  if (!all && out.length === 1 && !out[0].title) return out;
  return out;
}

function skeleton(id) {
  const name = h("a", { class: "name", target: "_blank", rel: "noopener", draggable: "false" });
  const t = h("div", { class: "t" }, h("div", { class: "nm" }, name, h("span", { class: "pin", title: "Pinned" }, icon("pin", 12))), h("span", { class: "url mono" }), h("span", { class: "note" }));
  const st = h("div", { class: "st" }, h("span", { class: "dot" }), h("span", { class: "word" }), h("span", { class: "ms mono" }));
  const more = iconBtn("more", "More", (e) => cardMenu(id, e.currentTarget));
  const acts = h("div", { class: "acts" },
    iconBtn("copy", "Copy link", () => copy(byId(id)?.url || "", "Link copied")),
    iconBtn("info", "Details (i)", () => go("#/site/" + id)), more);
  const el = h("article", { class: "card", "data-id": id },
    h("span", { class: "ico-slot" }), t, st, h("div", { class: "spark", role: "img" }), h("div", { class: "foot" }, h("span", { class: "up" }), acts));
  el.addEventListener("dragstart", (e) => { if (!draggable()) return e.preventDefault(); drag = el; el.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", id); });
  el.addEventListener("dragover", (e) => {
    if (!drag || drag === el || drag.closest(".sec") !== el.closest(".sec")) return;
    e.preventDefault();
    const r = el.getBoundingClientRect(), before = view === "list" ? e.clientY < r.top + r.height / 2 : e.clientX < r.left + r.width / 2;
    el.parentNode.insertBefore(drag, before ? el : el.nextSibling);
  });
  el.addEventListener("dragend", () => { el.classList.remove("dragging"); drag = null; commitDom(); });
  return el;
}
let drag = null;
const draggable = () => canEdit() && !filtered();

function update(el, s) {
  const st = s.status || {}, sig = [s.name, s.accent, s.updated_at, s.icon?.kind, s.icon?.value].join("|");
  el.dataset.state = st.state || "unknown";
  el.classList.toggle("is-pinned", !!s.pinned);
  el.draggable = draggable();
  if (el._sig !== sig) { el._sig = sig; el.querySelector(".ico-slot").replaceChildren(siteIcon(s)); }
  const a = el.querySelector(".name"); a.textContent = s.name; a.href = s.url; a.title = `Open ${s.name} in a new tab`;
  el.querySelector(".url").textContent = hostPort(s.url);
  el.querySelector(".note").textContent = st.state === "down" ? [st.message || "Not answering", st.since ? "since " + dur(st.since) : ""].filter(Boolean).join(" · ") : "";
  el.querySelector(".word").textContent = word(st.state);
  el.querySelector(".ms").textContent = st.state === "paused" ? "" : latency(s);
  el.querySelector(".up").textContent = st.uptime_24h == null ? "No history yet" : pct(st.uptime_24h) + " uptime";
  const sp = el.querySelector(".spark"), key = (st.spark || []).join(",");
  if (sp._k !== key) { sp._k = key; sp.setAttribute("aria-label", "Last 24 hours, " + (st.uptime_24h == null ? "no data" : pct(st.uptime_24h) + " up")); sp.replaceChildren(bars(st.spark || [], null)); }
}

function cardMenu(id, anchor) {
  const s = byId(id); if (!s) return;
  const list = sections(state.sites).find((x) => x.sites.some((y) => y.id === id))?.sites || [], i = list.findIndex((y) => y.id === id);
  menu(anchor, [
    { label: "Open in a new tab", run: () => window.open(s.url, "_blank", "noopener") },
    { label: "Check now", run: async () => { try { setSite((await api.post(`/sites/${id}/check`)).site); } catch (e) { oops(e); } } },
    canEdit() && { label: s.pinned ? "Unpin" : "Pin to top", run: async () => { try { setSite((await api.patch("/sites/" + id, { pinned: !s.pinned })).site); draw(); } catch (e) { oops(e); } } },
    canEdit() && { label: "Move earlier", off: i <= 0, run: () => move(list, i, -1) },
    canEdit() && { label: "Move later", off: i < 0 || i >= list.length - 1, run: () => move(list, i, 1) },
    { label: "Details", run: () => go("#/site/" + id) },
  ]);
}
function move(list, i, d) {
  const secs = sections(state.sites), sec = secs.find((x) => x.sites.some((y) => y.id === list[i].id));
  [sec.sites[i], sec.sites[i + d]] = [sec.sites[i + d], sec.sites[i]];
  commit(secs.flatMap((x) => x.sites).map((s) => s.id));
}
async function commitDom() {
  if (!grid) return;
  const ids = [...grid.querySelectorAll(".card")].map((c) => c.dataset.id);
  if (ids.join() !== sections(state.sites).flatMap((x) => x.sites).map((s) => s.id).join()) await commit(ids);
}
async function commit(ids) {
  ids.forEach((id, n) => { const s = byId(id); if (s) s.order = n; });
  draw();
  try { await api.post("/sites/reorder", { ids }); } catch (e) { oops(e); }
}

// ---- page ----
let grid = null, head = null, cards = new Map(), sig = "";
export function yardPage(main) {
  head = h("div", { class: "yard-head" }); grid = h("div", { class: "yard" });
  main.replaceChildren(h("div", { class: "page" }, head, grid));
  cards = new Map(); sig = "";
  draw();
  const off = on((t, id) => { if (t === "status") quick(id); else if (t === "sites" || t === "q" || t === "live") draw(); });
  const tick = setInterval(draw, 20000);
  return () => { off(); clearInterval(tick); grid = head = null };
}
function quick(id) {   // a status patch: update that card in place; rebuild only if the layout would change
  const s = byId(id), el = cards.get(id);
  if (s && el && layoutSig() === sig) { update(el, s); drawHead(); } else draw();
}
const layoutSig = () => (fState + "|" + fGroup + "|" + view + "|" + visible().map((s) => s.id + (s.pinned ? "*" : "")).join());

function chip(label, n, on_, fn) {
  return h("button", { class: "chip", type: "button", "aria-pressed": on_, onclick: fn }, label, n != null ? h("small", {}, n) : null);
}
function drawHead() {
  if (!head) return;
  const c = counts(), all = state.sites;
  const down = all.filter((s) => s.status?.state === "down");
  const sum = h("p", { class: "sum" });
  if (c.total) {
    if (!c.down && !c.unknown && !c.paused) sum.append(h("strong", {}, `All ${c.total} live`));
    else sum.append(h("strong", {}, `${c.live} of ${c.total} live`));
    if (c.down) { sum.append(" · ", h("span", { class: "bad" }, `${c.down} down`), ": ", ...down.flatMap((s, i) => [i ? ", " : "", h("a", { href: "#/site/" + s.id }, s.name)])); }
    if (c.slow) sum.append(" · ", h("span", { class: "warn" }, `${c.slow} slow`));
    if (c.paused) sum.append(" · ", h("span", { class: "dim" }, `${c.paused} paused`));
    if (c.unknown) sum.append(" · ", h("span", { class: "dim" }, `${c.unknown} checking…`));
    if (!state.live) sum.append(" · ", h("span", { class: "dim", title: "The live stream is down. Updating every 30 s." }, "polling"));
  }
  const states = [["all", "All", c.total], ["up", "Live", c.up], ["down", "Down", c.down], ["slow", "Slow", c.slow], ["paused", "Paused", c.paused]];
  const groups = [...new Set(all.map((s) => s.group).filter(Boolean))];
  const seg = h("div", { class: "seg", role: "group", "aria-label": "View" }, ["cards", "list"].map((v) =>
    h("button", { type: "button", "aria-pressed": view === v, title: v === "cards" ? "Cards" : "Compact list", onclick: () => { view = v; localStorage.setItem(VIEW, v); draw(); } }, icon(v === "cards" ? "grid" : "list", 15), h("span", {}, v === "cards" ? "Cards" : "List"))));
  head.replaceChildren(
    h("div", { class: "yard-top" }, sum, seg),
    c.total ? h("div", { class: "chips", role: "group", "aria-label": "Filter by status" }, states.map(([k, l, n]) => chip(l, n, fState === k, () => { fState = k; draw(); }))) : null,
    groups.length ? h("div", { class: "chips groups", role: "group", "aria-label": "Filter by group" }, chip("All groups", null, !fGroup, () => { fGroup = ""; draw(); }), groups.map((g) => chip(g, null, fGroup === g, () => { fGroup = fGroup === g ? "" : g; draw(); }))) : null);
}

function draw() {
  if (!grid) return;
  drawHead();
  const list = visible(), keep = new Set(state.sites.map((s) => s.id));
  for (const id of [...cards.keys()]) if (!keep.has(id)) cards.delete(id);
  for (const s of state.sites) { if (!cards.has(s.id)) cards.set(s.id, skeleton(s.id)); update(cards.get(s.id), s); }
  sig = layoutSig();
  grid.className = "yard " + view;
  if (!state.sites.length) return grid.replaceChildren(empty("Your yard is empty", "Add the web apps you run, or let WebYard find what is listening on this server.",
    canEdit() ? h("div", { class: "row" }, h("a", { class: "btn primary", href: "#/new" }, "Add a site"), h("a", { class: "btn", href: "#/discover" }, "Discover")) : null));
  if (!list.length) return grid.replaceChildren(h("p", { class: "none" }, "No sites match.", h("button", { class: "link", type: "button", onclick: () => { fState = "all"; fGroup = ""; document.querySelector("#q").value = ""; state.q = ""; draw(); } }, "Clear filters")));
  const secs = sections(list);
  let n = 0;
  grid.replaceChildren(...secs.map((sec) => h("section", { class: "sec" },
    sec.title ? h("h2", {}, sec.title, h("small", {}, sec.sites.length)) : null,
    h("div", { class: "cards" }, sec.sites.map((s) => { const el = cards.get(s.id); el.classList.toggle("enter", !entered); el.style.setProperty("--n", Math.min(n++, 14)); return el; })))));
  if (!entered) { entered = true; setTimeout(() => cards.forEach((el) => el.classList.remove("enter")), 1200); }
}
