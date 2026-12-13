import * as api from "../api.js";
import { h, ago, when, oops } from "../ui.js";
import { on } from "../store.js";
import { word } from "../parts.js";

const row = (e) => h("li", { class: "ev", "data-id": e.id },
  h("time", { class: "mono dim", title: when(e.at), datetime: e.at }, ago(e.at)),
  h("a", { class: "ev-site", href: "#/site/" + e.site_id }, e.site_name || e.site_id),
  h("span", { class: "chg" }, h("span", { class: "st-inline", "data-state": e.from || "unknown" }, h("span", { class: "dot" }), word(e.from)), " → ", h("span", { class: "st-inline", "data-state": e.to }, h("span", { class: "dot" }), word(e.to))),
  h("span", { class: "dim msg" }, e.message || ""));

export async function eventsPage(main) {
  const list = h("ul", { class: "ev-table" }), more = h("button", { class: "btn", type: "button" }, "Load more"), none = h("p", { class: "dim" });
  main.replaceChildren(h("div", { class: "page narrow" }, h("div", { class: "head" }, h("div", {}, h("h1", {}, "Events"), h("p", { class: "dim" }, "Every change of state, newest first."))), list, none, h("div", { class: "row center" }, more)));
  let last = null;
  async function load(first) {
    more.disabled = true;
    try {
      const r = await api.get("/events?limit=50" + (last ? "&before=" + encodeURIComponent(last.id) : ""));
      list.append(...r.events.map(row));
      if (r.events.length) last = r.events[r.events.length - 1];
      more.hidden = r.events.length < 50;
      none.textContent = !list.children.length ? "No events yet. They appear when a site goes down or comes back." : "";
    } catch (e) { oops(e); } finally { more.disabled = false; }
  }
  more.onclick = () => load();
  await load(true);
  const off = on((t, ev) => { if (t === "event" && !list.querySelector(`[data-id="${CSS.escape(String(ev.id))}"]`)) { list.prepend(row(ev)); none.textContent = ""; } });
  const tick = setInterval(() => list.querySelectorAll("time").forEach((t) => { t.textContent = ago(t.dateTime); }), 20000);
  return () => { off(); clearInterval(tick); };
}
