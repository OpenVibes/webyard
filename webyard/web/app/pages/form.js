import * as api from "../api.js";
import { h, icon, oops, toast, field, empty } from "../ui.js";
import { state, canEdit, loadSites } from "../store.js";
import { go } from "../app.js";

const DEFAULT = { kind: "http", target: "", expect: "200-399", keyword: "", interval_s: 30, timeout_s: 5, slow_ms: 1500, fail_threshold: 2 };

function normUrl(v) {
  v = v.trim(); if (!v) return null;
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(v)) v = "http://" + v;
  try { const u = new URL(v); return /^https?:$/.test(u.protocol) && u.hostname ? v : null; } catch { return null; }
}

export async function formPage(main, params, m) {
  const id = m[1], editing = !!id;
  if (!canEdit()) { go(editing ? "#/site/" + id : "#/"); return; }
  let s = { name: params.get("name") || "", url: params.get("url") || "", description: "", group: "", tags: [], links: [], check: {}, icon: { kind: "auto" }, accent: "", pinned: false, notes: "" };
  if (editing) { try { s = (await api.get("/sites/" + id)).site; } catch (e) { main.replaceChildren(h("div", { class: "page narrow" }, empty("Site not found", e.message))); return; } }
  const c = { ...DEFAULT, ...s.check };
  const f = {};
  const txt = (k, v, extra = {}) => (f[k] = h("input", { type: "text", value: v ?? "", autocomplete: "off", spellcheck: "false", ...extra }));
  const num = (k, v, min, max) => (f[k] = h("input", { type: "number", value: v, min, max, step: 1, required: true }));

  // links
  const linkRows = h("div", { class: "link-rows" });
  const addLink = (l = {}) => { const row = h("div", { class: "link-row" }, h("input", { type: "text", placeholder: "Label", value: l.label || "", "aria-label": "Link label" }), h("input", { type: "text", class: "mono", placeholder: "https://…", value: l.url || "", "aria-label": "Link URL" }),
    h("button", { type: "button", class: "icon-btn", title: "Remove link", "aria-label": "Remove link", onclick: () => row.remove() }, icon("x"))); linkRows.append(row); };
  (s.links || []).forEach(addLink);

  // icon
  const kind0 = s.icon?.kind === "emoji" ? "emoji" : s.icon?.kind === "upload" ? "upload" : "auto";
  let iconKind = kind0;
  const emoji = f.emoji = h("input", { type: "text", maxlength: 8, value: s.icon?.kind === "emoji" ? s.icon.value || "" : "", placeholder: "🎬", class: "emoji-in", "aria-label": "Emoji" });
  const file = f.file = h("input", { type: "file", accept: "image/png,image/jpeg,image/webp,image/x-icon,.ico", "aria-label": "Icon picture" });
  const iconSub = h("div", { class: "icon-sub" });
  const showIcon = () => iconSub.replaceChildren(...(iconKind === "emoji" ? [emoji] : iconKind === "upload" ? [file, kind0 === "upload" ? h("small", { class: "dim" }, "Leave empty to keep the current picture.") : null] : [h("small", { class: "dim" }, "The site's own favicon, fetched by the server. A letter tile if it has none.")]));
  const seg = h("div", { class: "seg", role: "radiogroup", "aria-label": "Icon" }, [["auto", "Auto"], ["emoji", "Emoji"], ["upload", "Picture"]].map(([k, l]) =>
    h("button", { type: "button", role: "radio", "aria-checked": iconKind === k, "aria-pressed": iconKind === k, onclick: (e) => { iconKind = k; seg.querySelectorAll("button").forEach((b) => { b.setAttribute("aria-pressed", b === e.currentTarget); b.setAttribute("aria-checked", b === e.currentTarget); }); showIcon(); } }, l)));
  showIcon();
  seg.querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-pressed", ["auto", "emoji", "upload"][i] === iconKind));

  // accent
  const accent = f.accent = h("input", { type: "color", value: s.accent || "#4C8DFF", "aria-label": "Accent colour" });
  const noAccent = h("input", { type: "checkbox", checked: !s.accent, id: "noacc" });
  accent.addEventListener("input", () => { noAccent.checked = false; });

  // check
  const kind = f.kind = h("select", {}, [["http", "HTTP"], ["tcp", "TCP (port open)"], ["none", "None (just a link)"]].map(([v, l]) => h("option", { value: v, selected: c.kind === v }, l)));
  const adv = h("div", { class: "grid2" },
    field("Target", txt("target", c.target, { placeholder: "Leave empty to use the URL", class: "mono" }), "Where to check, if it differs from the link."),
    field("Counts as up (HTTP status)", txt("expect", c.expect, { class: "mono" }), "For example 200-399 or 200,401."),
    field("Must contain (keyword)", txt("keyword", c.keyword), "Optional text that must appear in the page."),
    field("Check every (s)", num("interval_s", c.interval_s, 10, 3600)), field("Timeout (s)", num("timeout_s", c.timeout_s, 1, 30)),
    field("Slow above (ms)", num("slow_ms", c.slow_ms, 1, 600000)), field("Failures before down", num("fail_threshold", c.fail_threshold, 1, 20)));
  const syncKind = () => { adv.hidden = kind.value === "none"; adv.querySelectorAll("label")[1].hidden = adv.querySelectorAll("label")[2].hidden = kind.value !== "http"; };
  kind.addEventListener("change", syncKind);

  const err = h("p", { class: "err", role: "alert" }), save = h("button", { class: "btn primary", type: "submit" }, editing ? "Save" : "Add to the yard");
  const groups = [...new Set(state.sites.map((x) => x.group).filter(Boolean))];
  const urlIn = txt("url", s.url, { placeholder: "http://192.0.2.10:8080/", class: "mono", required: true, autofocus: !editing && !s.url });
  const nameIn = txt("name", s.name, { required: true, autofocus: !editing && !!s.url });

  const form = h("form", { class: "form", novalidate: true, onsubmit: async (e) => {
    e.preventDefault(); err.textContent = "";
    const url = normUrl(urlIn.value);
    if (!nameIn.value.trim()) { err.textContent = "Give the site a name."; nameIn.focus(); return; }
    if (!url) { err.textContent = "That doesn't look like a web address. Use something like http://192.0.2.10:8080/"; urlIn.focus(); return; }
    if (!form.checkValidity()) { form.reportValidity(); return; }
    const body = {
      name: nameIn.value.trim(), url, description: f.description.value.trim(), group: f.group.value.trim(),
      tags: f.tags.value.split(",").map((t) => t.trim().replace(/^#/, "")).filter(Boolean),
      links: [...linkRows.children].map((r) => { const [a, b] = r.querySelectorAll("input"); return { label: a.value.trim(), url: normUrl(b.value) || b.value.trim() }; }).filter((l) => l.url),
      accent: noAccent.checked ? "" : accent.value.toUpperCase(), pinned: f.pinned.checked, notes: f.notes.value,
      check: { kind: kind.value, target: f.target.value.trim(), expect: f.expect.value.trim() || "200-399", keyword: f.keyword.value.trim(), interval_s: +f.interval_s.value, timeout_s: +f.timeout_s.value, slow_ms: +f.slow_ms.value, fail_threshold: +f.fail_threshold.value },
    };
    if (iconKind === "emoji") { if (!emoji.value.trim()) { err.textContent = "Type an emoji, or choose Auto."; emoji.focus(); return; } body.icon = { kind: "emoji", value: [...emoji.value.trim()].slice(0, 4).join("") }; }
    else if (iconKind === "auto" && kind0 !== "auto") body.icon = { kind: "auto" };
    save.disabled = true;
    try {
      const r = editing ? await api.patch("/sites/" + id, body) : await api.post("/sites", body);
      const sid = r.site.id;
      if (iconKind === "upload" && file.files[0]) await api.uploadIcon(sid, file.files[0]);
      else if (iconKind === "auto" && kind0 === "upload") await api.del(`/sites/${sid}/icon`).catch(() => {});
      await loadSites(); toast(editing ? "Saved" : "Added", "good"); go("#/site/" + sid);
    } catch (x) { err.textContent = x.message; } finally { save.disabled = false; }
  } },
  h("div", { class: "grid2" }, field("Name", nameIn), field("URL", urlIn, "The link people open.")),
  field("Description", txt("description", s.description, { placeholder: "Optional, short" })),
  h("div", { class: "grid2" }, field("Group", txt("group", s.group, { list: "groups", placeholder: "Media, Tools, Home…" })), field("Tags", txt("tags", (s.tags || []).join(", "), { placeholder: "docker, family" }), "Separated by commas.")),
  h("datalist", { id: "groups" }, groups.map((g) => h("option", { value: g }))),
  h("fieldset", {}, h("legend", {}, "Extra links"), linkRows, h("button", { class: "btn small", type: "button", onclick: () => addLink() }, icon("plus", 14), "Add a link")),
  h("div", { class: "grid2" },
    h("div", { class: "field" }, h("span", {}, "Icon"), seg, iconSub),
    h("div", { class: "field" }, h("span", {}, "Accent colour"), h("div", { class: "row" }, accent, h("label", { class: "check" }, noAccent, "None")), h("small", {}, "Tints the letter tile when there is no icon."))),
  h("label", { class: "check" }, (f.pinned = h("input", { type: "checkbox", checked: !!s.pinned })), "Pin to the top of the yard"),
  h("fieldset", {}, h("legend", {}, "Status check"), field("Kind", kind), adv),
  field("Notes", (f.notes = h("textarea", { rows: 3, placeholder: "Anything you want to remember about this one" }, s.notes || ""))),
  err, h("div", { class: "row" }, save, h("a", { class: "btn ghost", href: editing ? "#/site/" + id : "#/" }, "Cancel")));
  f.description = f.description; // (built by txt above)
  syncKind();
  main.replaceChildren(h("div", { class: "page narrow" }, h("a", { class: "back", href: editing ? "#/site/" + id : "#/" }, icon("back", 14), editing ? s.name : "Yard"), h("h1", {}, editing ? "Edit site" : "Add a site"), form));
}
