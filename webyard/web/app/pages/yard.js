import * as api from "../api.js";
import { h, icon, menu, copy, oops, hostPort, dur, empty } from "../ui.js";
import { state, on, byId, counts, canEdit, setSite } from "../store.js";
import { siteIcon, bars, statusEl, word, pct, latency, iconBtn } from "../parts.js";
import { openQr } from "./qr.js";
import { go } from "../app.js";

const VIEW = "webyard.view.2";   // .2: icons became the default, so an old saved "cards" doesn't hide them
const VIEWS = { icons: ["Icons", "apps", "Small icons, click one for its card"], cards: ["Cards", "grid", "Cards"], list: ["List", "list", "Compact list"] };
let fState = "all", fGroup = "", view = localStorage.getItem(VIEW) || localStorage.getItem("webyard.view");
if (!(view in VIEWS) || (view === "cards" && !localStorage.getItem(VIEW))) view = "icons";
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

function skeleton(id, popped = false) {
  // In the icons view a plain click opens the card; Cmd, Ctrl or middle click still opens the app itself.
  const name = h("a", { class: "name", target: "_blank", rel: "noopener", draggable: "false",
    onclick: (e) => { if (popped || view !== "icons" || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); openPop(id); } });
  const t = h("div", { class: "t" }, h("div", { class: "nm" }, name, h("span", { class: "pin", title: "Pinned" }, icon("pin", 12))), h("span", { class: "url mono" }), h("span", { class: "note" }));
  const st = h("div", { class: "st" }, h("span", { class: "dot" }), h("span", { class: "word" }), h("span", { class: "ms mono" }));
  const more = iconBtn("more", "More", (e) => cardMenu(id, e.currentTarget));
  const acts = h("div", { class: "acts" },
    iconBtn("copy", "Copy link", () => copy(byId(id)?.url || "", "Link copied")),
    iconBtn("qr", "Show QR code (q)", () => openQr(id)),
    iconBtn("info", "Details (i)", () => go("#/site/" + id)), more);
  const el = h("article", { class: "card", "data-id": id },
    h("span", { class: "ico-slot" }), t, st, h("div", { class: "spark", role: "img" }), h("div", { class: "foot" }, h("span", { class: "up" }), acts));
  if (popped) return el;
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

function update(el, s, popped = false) {
  const st = s.status || {}, sig = [s.name, s.accent, s.updated_at, s.icon?.kind, s.icon?.value].join("|");
  el.dataset.state = st.state || "unknown";
  el.classList.toggle("is-pinned", !!s.pinned);
  el.draggable = !popped && draggable();
  if (el._sig !== sig) { el._sig = sig; el.querySelector(".ico-slot").replaceChildren(siteIcon(s)); }
  const a = el.querySelector(".name"); a.textContent = s.name; a.href = s.url; a.title = !popped && view === "icons" ? [s.name, word(st.state), st.state === "down" ? st.message : latency(s)].filter(Boolean).join(" · ") : `Open ${s.name} in a new tab`;
  if (!popped && view === "icons") { a.setAttribute("aria-haspopup", "dialog"); a.setAttribute("aria-label", `${s.name}, ${word(st.state)}`); } else { a.removeAttribute("aria-haspopup"); a.removeAttribute("aria-label"); }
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

// ---- the card that grows out of an icon ----
const OPEN = "linear(0, .058, .194, .361, .527, .674, .793, .883, .945, .986, 1.009, 1.02, 1.022, 1.02, 1.015, 1.006, 1.001, .999, 1)";
const CLOSE = "cubic-bezier(.3, 0, .1, 1)";
const still = matchMedia("(prefers-reduced-motion: reduce)");
let pop = null;   // { id, el (dialog), card, desc, closing }

// Where the icon tile sits inside the open card, as a clip; null when it has scrolled away from it.
function tileClip(p) {
  const tile = cards.get(p.id); if (!tile?.isConnected) return null;
  const a = tile.getBoundingClientRect(), b = p.el.getBoundingClientRect();
  const v = [a.top - b.top, b.right - a.right, b.bottom - a.bottom, a.left - b.left];
  return v.some((x) => x < -2) ? null : `inset(${v.map((x) => x + "px").join(" ")} round 12px)`;
}
function iconShift(p) {
  const from = cards.get(p.id)?.querySelector(".ico"), to = p.card.querySelector(".ico"); if (!from || !to) return "none";
  const a = from.getBoundingClientRect(), b = to.getBoundingClientRect();
  return `translate(${a.left + a.width / 2 - b.left - b.width / 2}px, ${a.top + a.height / 2 - b.top - b.height / 2}px) scale(${a.width / b.width})`;
}
const rest = (p) => [...p.card.children].filter((x) => !x.classList.contains("ico-slot"));

function place(p) {
  const tile = cards.get(p.id)?.getBoundingClientRect(); if (!tile) return;
  const W = document.documentElement.clientWidth, w = p.el.offsetWidth, hh = p.el.offsetHeight, fit = (v, max) => Math.max(12, Math.min(v, max - 12));
  p.el.style.left = fit(tile.left + tile.width / 2 - w / 2, W - w) + "px";
  p.el.style.top = fit(tile.top - 4, innerHeight - hh) + "px";
}
function updatePop() {
  if (!pop) return;
  const s = byId(pop.id); if (!s) return closePop(true);
  update(pop.card, s, true);
  pop.desc.textContent = s.description || ""; pop.desc.hidden = !s.description;
  pop.open.href = s.url;
}
function openPop(id) {
  closePop(true);
  const tile = cards.get(id), s = byId(id); if (!tile?.isConnected || !s) return;
  tile.scrollIntoView({ block: "nearest" });
  const card = skeleton(id, true), desc = h("p", { class: "desc" });
  const open = h("a", { class: "btn primary go", target: "_blank", rel: "noopener", autofocus: true, onclick: () => closePop() }, icon("ext", 15), "Open");
  card.insertBefore(desc, card.querySelector(".st")); card.querySelector(".foot").after(open);
  const el = h("dialog", { class: "pop", "aria-label": s.name }, card), p = pop = { id, el, card, desc, open, closing: false };
  el.addEventListener("cancel", (e) => { e.preventDefault(); closePop(); });
  el.addEventListener("close", () => { el.remove(); if (pop === p) pop = null; });
  el.addEventListener("click", (e) => {
    if (e.target !== el && !p.closing) return;
    // A click beside the card closes it, and goes straight to another icon when it landed on one.
    const under = (closePop(true, false), document.elementFromPoint(e.clientX, e.clientY)?.closest(".yard.icons .card"));
    if (under) openPop(under.dataset.id);
  });
  el.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || el.querySelector(".menu")) return;
    const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (d) { e.preventDefault(); const ids = [...grid.querySelectorAll(".card")].map((c) => c.dataset.id), i = ids.indexOf(id); openPop(ids[(i + d + ids.length) % ids.length]); }
    else if (e.key === "i") go("#/site/" + id);
    else if (e.key === "q") openQr(id);
  });
  document.body.append(el); updatePop(); el.showModal(); place(p);
  if (still.matches) return;
  const from = tileClip(p);
  if (from) el.animate({ clipPath: [from, "inset(-50px -50px -50px -50px round 12px)"] }, { duration: 520, easing: OPEN });
  card.querySelector(".ico").animate({ transform: [iconShift(p), "none"] }, { duration: 520, easing: OPEN });
  rest(p).forEach((x, i) => x.animate({ opacity: [0, 1], transform: ["translateY(6px)", "none"] }, { duration: 240, delay: 70 + i * 28, easing: "cubic-bezier(.16, 1, .3, 1)", fill: "backwards" }));
}
function closePop(now = false, focus = true) {
  const p = pop; if (!p || (p.closing && !now)) return;
  const done = () => { if (!p.el.open) return; p.el.close(); if (pop === p) pop = null; p.el.remove(); if (focus) cards.get(p.id)?.querySelector(".name").focus({ preventScroll: true }); };
  if (now || still.matches) return done();
  p.closing = true; p.el.classList.add("closing");
  // Start from what is on screen now, so closing halfway through opening doesn't jump.
  const ico = p.card.querySelector(".ico"), clip = getComputedStyle(p.el).clipPath, shift = getComputedStyle(ico).transform;
  const parts = rest(p), fades = parts.map((x) => getComputedStyle(x).opacity);
  [p.el, ico, ...parts].forEach((x) => x.getAnimations().forEach((a) => a.cancel()));
  const to = tileClip(p), move = iconShift(p), t = { duration: 230, easing: CLOSE, fill: "forwards" };
  parts.forEach((x, i) => x.animate({ opacity: [fades[i], 0] }, { duration: 90, fill: "forwards" }));
  if (to) ico.animate({ transform: [shift, move] }, t);
  p.el.animate({ ...(to ? { clipPath: [clip === "none" ? "inset(0px 0px 0px 0px round 12px)" : clip, to] } : {}), opacity: [1, to ? 1 : 0, 0], offset: [0, 0.7, 1] }, t).finished.then(done, done);
}
addEventListener("resize", () => pop && !pop.closing && place(pop));

// ---- page ----
let grid = null, head = null, cards = new Map(), sig = "";
export function yardPage(main) {
  head = h("div", { class: "yard-head" }); grid = h("div", { class: "yard" });
  main.replaceChildren(h("div", { class: "page" }, head, grid));
  cards = new Map(); sig = "";
  draw();
  const off = on((t, id) => { if (t === "status") quick(id); else if (t === "sites" || t === "q" || t === "live") draw(); });
  const tick = setInterval(draw, 20000);
  return () => { off(); clearInterval(tick); closePop(true, false); grid = head = null; };
}
function quick(id) {   // a status patch: update that card in place; rebuild only if the layout would change
  const s = byId(id), el = cards.get(id);
  if (s && el && layoutSig() === sig) { update(el, s); updatePop(); drawHead(); } else draw();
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
  const seg = h("div", { class: "seg", role: "group", "aria-label": "View" }, Object.entries(VIEWS).map(([v, [label, glyph, title]]) =>
    h("button", { type: "button", "aria-pressed": view === v, title, "aria-label": label, onclick: () => { view = v; localStorage.setItem(VIEW, v); draw(); } }, icon(glyph, 15), h("span", {}, label))));
  head.replaceChildren(
    h("div", { class: "yard-top" }, sum, seg),
    h("div", { class: "filters" }, c.total ? h("div", { class: "chips", role: "group", "aria-label": "Filter by status" }, states.map(([k, l, n]) => chip(l, n, fState === k, () => { fState = k; draw(); }))) : null,
    groups.length ? h("div", { class: "chips groups", role: "group", "aria-label": "Filter by group" }, chip("All groups", null, !fGroup, () => { fGroup = ""; draw(); }), groups.map((g) => chip(g, null, fGroup === g, () => { fGroup = fGroup === g ? "" : g; draw(); }))) : null));
}

function draw() {
  if (!grid) return;
  drawHead();
  const list = visible(), keep = new Set(state.sites.map((s) => s.id));
  for (const id of [...cards.keys()]) if (!keep.has(id)) cards.delete(id);
  for (const s of state.sites) { if (!cards.has(s.id)) cards.set(s.id, skeleton(s.id)); update(cards.get(s.id), s); }
  updatePop();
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
