import * as api from "../api.js";
import { h, icon, oops, toast, confirmBox, hostPort, ago, when, dur, empty, copy } from "../ui.js";
import { state, on, byId, canEdit, setSite, loadSites } from "../store.js";
import { siteIcon, bars, word, pct, latency } from "../parts.js";
import { openQr } from "./qr.js";
import { go } from "../app.js";

const dl = (rows) => h("dl", { class: "kv" }, rows.filter(Boolean).flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
const hist = (b, hours) => b.map((x) => `${new Date(x.t).toLocaleString(undefined, hours > 24 ? { weekday: "short", hour: "2-digit", minute: "2-digit" } : { hour: "2-digit", minute: "2-digit" })}: ${x.up == null ? "no data" : pct(x.up) + " up"}${x.avg_ms != null ? ", avg " + Math.round(x.avg_ms) + " ms" : ""}`);

export async function sitePage(main, params, m) {
  const id = m[1];
  let site;
  try { site = (await api.get("/sites/" + id)).site; } catch (e) {
    main.replaceChildren(h("div", { class: "page narrow" }, empty("Site not found", e.message, h("a", { class: "btn", href: "#/" }, "Back to the yard")))); return;
  }
  const [h24, h7, ev] = await Promise.all([api.get(`/sites/${id}/history?hours=24`), api.get(`/sites/${id}/history?hours=168`), api.get(`/events?site=${id}&limit=10`)].map((p) => p.catch(() => null)));
  const top = h("div", {}), lower = h("div", {});
  main.replaceChildren(h("div", { class: "page narrow" }, h("a", { class: "back", href: "#/" }, icon("back", 14), "Yard"), top, lower));

  const act = (fn) => async () => { try { await fn(); } catch (e) { oops(e); } };
  function drawTop() {
    const s = site, st = s.status || {};
    top.replaceChildren(
      h("div", { class: "d-head" }, siteIcon(s, "l"), h("div", { class: "d-title" }, h("h1", {}, s.name), s.description ? h("p", { class: "dim" }, s.description) : null,
        h("a", { class: "mono url-link", href: s.url, target: "_blank", rel: "noopener" }, s.url))),
      h("section", { class: "panel status-big", "data-state": st.state || "unknown" },
        h("div", { class: "big" }, h("span", { class: "dot" }), h("span", { class: "word" }, word(st.state)), st.latency_ms != null ? h("span", { class: "mono ms" }, latency(s)) : null),
        h("p", { class: "dim" }, st.state === "paused" ? "Checks are paused." : st.since ? `${word(st.state)} for ${dur(st.since)}` : "Waiting for the first check", st.checked_at ? ` · checked ${ago(st.checked_at)}` : ""),
        st.state === "down" && st.message ? h("p", { class: "msg" }, st.message) : null,
        h("div", { class: "row actions" },
          h("a", { class: "btn primary", href: s.url, target: "_blank", rel: "noopener" }, icon("ext", 15), "Open"),
          h("button", { class: "btn", type: "button", onclick: () => openQr(id) }, icon("qr", 15), "QR code"),
          h("button", { class: "btn", type: "button", onclick: act(async () => { setSite((await api.post(`/sites/${id}/check`)).site); toast("Checked", "good"); }) }, icon("refresh", 15), "Check now"),
          canEdit() ? [
            h("button", { class: "btn", type: "button", onclick: act(async () => { setSite((await api.patch("/sites/" + id, { paused: !s.paused })).site); }) }, icon(s.paused ? "play" : "pause", 15), s.paused ? "Resume" : "Pause"),
            h("a", { class: "btn", href: `#/site/${id}/edit` }, icon("edit", 15), "Edit"),
            h("button", { class: "btn danger", type: "button", onclick: () => confirmBox("Move to trash?", `${s.name} stops being checked and is kept in the trash for 30 days.`, "Move to trash",
              async () => { await api.del("/sites/" + id); await loadSites(); toast("Moved to trash"); go("#/"); }) }, icon("bin", 15), "Move to trash")] : null)),
      h("section", { class: "stats" },
        [["Uptime 24 h", pct(st.uptime_24h)], ["Uptime 7 d", pct(st.uptime_7d)], ["HTTP", st.http_status ?? "—"], ["Page title", st.title || "—"]].map(([k, v]) => h("div", { class: "stat" }, h("span", { class: "dim" }, k), h("strong", { class: k === "Page title" ? "" : "mono" }, String(v))))));
  }
  drawTop();

  const s = site, c = s.check || {};
  const events = ev?.events || [];
  lower.replaceChildren(...[
    h("section", { class: "panel" }, h("h2", {}, "Last 24 hours"), h24 ? bars(h24.buckets.map((b) => b.up), hist(h24.buckets, 24), "big") : h("p", { class: "dim" }, "No history."), h("div", { class: "axis" }, h("span", {}, "24 h ago"), h("span", {}, "now"))),
    h("section", { class: "panel" }, h("h2", {}, "Last 7 days"), h7 ? bars(h7.buckets.map((b) => b.up), hist(h7.buckets, 168), "big") : h("p", { class: "dim" }, "No history."), h("div", { class: "axis" }, h("span", {}, "7 d ago"), h("span", {}, "now"))),
    h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", {}, "Recent events"), h("a", { href: "#/events" }, "All events")),
      events.length ? h("ul", { class: "ev-list" }, events.map((e) => h("li", {}, h("span", { class: "dim mono", title: when(e.at) }, ago(e.at)), h("span", { class: "chg" }, word(e.from), " → ", word(e.to)), e.message ? h("span", { class: "dim" }, e.message) : null))) : h("p", { class: "dim" }, "Nothing has changed state yet.")),
    (s.links || []).length ? h("section", { class: "panel" }, h("h2", {}, "Links"), h("ul", { class: "links" }, s.links.map((l) => h("li", {}, h("a", { href: l.url, target: "_blank", rel: "noopener" }, l.label || l.url), h("span", { class: "mono dim" }, hostPort(l.url)))))) : null,
    h("section", { class: "panel" }, h("h2", {}, "Check"), c.kind === "none" ? h("p", { class: "dim" }, "Not checked. This card is just a link.") : dl([
      ["Kind", (c.kind || "http").toUpperCase()], ["Target", h("span", { class: "mono" }, c.target || (c.kind === "tcp" ? hostPort(s.url) : s.url))],
      c.kind !== "tcp" && ["Counts as up", h("span", { class: "mono" }, c.expect || "200-399")], c.keyword && ["Keyword", h("span", { class: "mono" }, c.keyword)],
      ["Every", `${c.interval_s} s`], ["Timeout", `${c.timeout_s} s`], ["Slow above", `${c.slow_ms} ms`], ["Down after", `${c.fail_threshold} failed ${c.fail_threshold === 1 ? "check" : "checks"}`]])),
    s.group || (s.tags || []).length ? h("section", { class: "panel" }, h("h2", {}, "Group and tags"), h("p", {}, s.group ? h("span", { class: "tag" }, s.group) : null, (s.tags || []).map((t) => h("span", { class: "tag" }, "#" + t)))) : null,
    s.notes ? h("section", { class: "panel" }, h("h2", {}, "Notes"), h("p", { class: "notes" }, s.notes)) : null].filter(Boolean));

  const off = on((t, sid) => {
    if (t === "status" && sid === id) { site = byId(id) || site; drawTop(); }
    if (t === "sites") { const n = byId(id); if (!n) go("#/"); else { site = n; drawTop(); } }
  });
  const tick = setInterval(drawTop, 20000);
  return () => { off(); clearInterval(tick); };
}
