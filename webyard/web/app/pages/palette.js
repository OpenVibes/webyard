import { h, hostPort } from "../ui.js";
import { state, canEdit } from "../store.js";
import { statusEl } from "../parts.js";
import { go } from "../app.js";

const hay = (s) => [s.name, s.url, s.group, s.description, (s.tags || []).join(" ")].join(" ").toLowerCase();

export function openPalette() {
  const input = h("input", { type: "text", placeholder: "Jump to a site, or run an action", "aria-label": "Command palette", autocomplete: "off", spellcheck: "false" });
  const list = h("ul", { class: "pal-list", role: "listbox" });
  const d = h("dialog", { class: "pal", "aria-label": "Command palette" }, h("div", { class: "pal-in" }, input, list,
    h("div", { class: "pal-foot dim small" }, h("span", {}, h("kbd", {}, "↵"), " open site"), h("span", {}, h("kbd", {}, "⇧↵"), " details"), h("span", {}, h("kbd", {}, "esc"), " close"))));
  const actions = [["New site", "#/new", canEdit()], ["Yard", "#/", true], ["Events", "#/events", true], ["Discover", "#/discover", true], ["Settings", "#/settings", true]].filter((a) => a[2]);
  let items = [], sel = 0;
  const run = (i, shift) => {
    const it = items[i]; if (!it) return; d.close();
    if (it.site) { if (shift) go("#/site/" + it.site.id); else window.open(it.site.url, "_blank", "noopener"); } else go(it.go);
  };
  function draw() {
    const q = input.value.trim().toLowerCase();
    const sites = state.sites.filter((s) => !q || hay(s).includes(q)).sort((a, b) => (q && (b.name.toLowerCase().startsWith(q) - a.name.toLowerCase().startsWith(q))) || 0).slice(0, 30).map((site) => ({ site }));
    const acts = actions.filter((a) => !q || a[0].toLowerCase().includes(q)).map((a) => ({ label: a[0], go: a[1] }));
    items = [...sites, ...acts]; sel = Math.min(sel, Math.max(0, items.length - 1));
    list.replaceChildren(...(items.length ? items.map((it, i) => h("li", { role: "option", "aria-selected": i === sel, class: "pal-item", onclick: (e) => run(i, e.shiftKey), onmousemove: () => { if (sel !== i) { sel = i; mark(); } } },
      it.site ? [statusEl(it.site.status?.state), h("strong", {}, it.site.name), h("span", { class: "mono dim url" }, hostPort(it.site.url)), it.site.group ? h("span", { class: "dim small" }, it.site.group) : null]
        : [h("span", { class: "act-tag" }, "Go"), h("strong", {}, it.label)])) : [h("li", { class: "pal-none dim" }, "Nothing matches.")]));
  }
  const mark = () => { [...list.children].forEach((li, i) => li.setAttribute("aria-selected", i === sel)); list.children[sel]?.scrollIntoView({ block: "nearest" }); };
  input.addEventListener("input", () => { sel = 0; draw(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); sel = Math.min(sel + 1, items.length - 1); mark(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); sel = Math.max(sel - 1, 0); mark(); }
    else if (e.key === "Enter") { e.preventDefault(); run(sel, e.shiftKey); }
  });
  d.addEventListener("close", () => d.remove());
  d.addEventListener("mousedown", (e) => e.target === d && d.close());
  document.body.append(d); d.showModal(); draw(); input.focus();
}
