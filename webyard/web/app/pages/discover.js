import * as api from "../api.js";
import { h, icon, oops, plural } from "../ui.js";
import { canEdit } from "../store.js";

export async function discoverPage(main) {
  const body = h("div", {});
  const btn = h("button", { class: "btn", type: "button", onclick: () => load() }, icon("refresh", 15), "Scan again");
  main.replaceChildren(h("div", { class: "page narrow" }, h("div", { class: "head" }, h("div", {}, h("h1", {}, "Discover"), h("p", { class: "dim" }, "Ports listening on this server that are not in the yard yet.")), btn), body));
  async function load() {
    btn.disabled = true; body.replaceChildren(h("p", { class: "dim" }, "Scanning…"));
    try {
      const r = await api.get("/discover");
      const c = r.candidates || [];
      if (!c.length) return body.replaceChildren(h("p", { class: "dim" }, "Nothing else is listening."));
      body.replaceChildren(h("p", { class: "dim small" }, `${plural(c.length, "port")} on `, h("span", { class: "mono" }, r.host || "this server")),
        h("ul", { class: "disc" }, c.map((x) => h("li", { class: "disc-row" },
          h("span", { class: "mono port" }, ":" + x.port),
          h("div", { class: "disc-main" }, h("strong", {}, x.title || "No page title"), h("span", { class: "mono dim" }, x.url), x.server ? h("span", { class: "dim small" }, x.server) : null),
          x.site_id ? h("a", { class: "tag in-yard", href: "#/site/" + x.site_id }, "In yard")
            : canEdit() ? h("a", { class: "btn small", href: "#/new?" + new URLSearchParams({ url: x.url, name: x.title || "" }) }, icon("plus", 14), "Add") : null))));
    } catch (e) { body.replaceChildren(h("p", { class: "err" }, e.message)); oops(e); } finally { btn.disabled = false; }
  }
  await load();
}
