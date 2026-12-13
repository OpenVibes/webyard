import * as api from "../api.js";
import { h, icon, oops, toast, copy, dialog, confirmBox, field, ago, when, hostPort } from "../ui.js";
import { state, canEdit, loadSites } from "../store.js";
import { go } from "../app.js";

const panel = (title, ...kids) => h("section", { class: "panel set", id: "s-" + title.toLowerCase().replace(/\W+/g, "-") }, h("h2", {}, title), ...kids);
const snippet = (key) => `claude mcp add --transport http webyard ${location.origin}/mcp --header "Authorization: Bearer ${key}"`;

function codeBlock(text) { return h("div", { class: "code" }, h("code", { class: "mono" }, text), h("button", { class: "btn small", type: "button", onclick: () => copy(text, "Copied") }, icon("copy", 14), "Copy")); }

export async function settingsPage(main) {
  const owner = canEdit(), me = state.me;
  const body = h("div", { class: "stack-lg" });
  main.replaceChildren(h("div", { class: "page narrow" }, h("h1", {}, "Settings"), body));

  // account
  const cur = h("input", { type: "password", autocomplete: "current-password", required: true }), nw = h("input", { type: "password", autocomplete: "new-password", required: true, minlength: 10 }), perr = h("p", { class: "err", role: "alert" });
  const account = panel("Account",
    h("dl", { class: "kv" }, h("dt", {}, "Name"), h("dd", {}, me.name || "—"), h("dt", {}, "Email"), h("dd", {}, me.email), h("dt", {}, "Role"), h("dd", {}, me.role === "member" ? "Member (read-only)" : "Owner")),
    h("form", { class: "stack slim", onsubmit: async (e) => { e.preventDefault(); perr.textContent = "";
      try { await api.post("/auth/password", { current: cur.value, new: nw.value }); cur.value = nw.value = ""; toast("Password changed. Other sessions were signed out.", "good"); } catch (x) { perr.textContent = x.message; } } },
    h("h3", {}, "Change password"), field("Current password", cur), field("New password", nw, "At least 10 characters."), perr, h("div", { class: "row" }, h("button", { class: "btn", type: "submit" }, "Change password"))),
    h("div", { class: "row" }, h("button", { class: "btn", type: "button", onclick: async () => { try { await api.post("/auth/logout"); } catch { /* already out */ } location.reload(); } }, "Sign out"),
      h("button", { class: "btn danger", type: "button", onclick: () => confirmBox("Sign out everywhere?", "Every browser session and every API key of your account stops working.", "Sign out everywhere", async () => { await api.post("/auth/logout-all"); location.reload(); }) }, "Sign out everywhere")));

  // AI access
  const keysBox = h("div", {});
  async function loadKeys() {
    try {
      const { keys } = await api.get("/keys");
      keysBox.replaceChildren(keys.length ? h("ul", { class: "rows" }, keys.map((k) => h("li", { class: "key-row" },
        h("div", {}, h("strong", {}, k.name), " ", h("span", { class: "tag" }, k.read_only ? "read-only" : "full"), h("div", { class: "dim small" }, h("span", { class: "mono" }, (k.prefix || "wyk_") + "…"), " · created ", ago(k.created_at), " · ", k.last_used_at ? "used " + ago(k.last_used_at) : "never used")),
        owner ? h("button", { class: "btn small danger", type: "button", onclick: () => confirmBox("Revoke this key?", `${k.name} stops working immediately.`, "Revoke", async () => { await api.del("/keys/" + k.id); loadKeys(); }) }, "Revoke") : null)))
        : h("p", { class: "dim" }, "No API keys yet."));
    } catch (e) { keysBox.replaceChildren(h("p", { class: "err" }, e.message)); }
  }
  function newKey() {
    const name = h("input", { type: "text", required: true, placeholder: "Claude Code", maxlength: 60, autofocus: true }), ro = h("input", { type: "checkbox" });
    dialog("New API key", h("div", { class: "stack" }, field("Name", name), h("label", { class: "check" }, ro, "Read-only (can look and check, not change)")),
      [{ label: "Cancel" }, { label: "Create key", primary: true, run: async () => {
        if (!name.value.trim()) { name.focus(); return false; }
        const r = await api.post("/keys", { name: name.value.trim(), read_only: ro.checked });
        loadKeys();
        dialog("Your new key", h("div", { class: "stack" }, h("p", {}, "Copy it now. It is shown only once."), codeBlock(r.token), h("p", { class: "dim small" }, "Connect Claude Code with:"), codeBlock(snippet(r.token))), [{ label: "Done", primary: true }]);
      } }]);
  }
  const ai = panel("AI access",
    h("p", { class: "dim" }, "API keys let agents use WebYard through its MCP server: add, check and look at sites."),
    keysBox, owner ? h("div", { class: "row" }, h("button", { class: "btn", type: "button", onclick: newKey }, icon("plus", 14), "New key")) : null,
    h("h3", {}, "Connect Claude Code"), codeBlock(snippet("<key>")), h("p", { class: "dim small" }, "Replace ", h("span", { class: "mono" }, "<key>"), " with a key from above."));
  loadKeys();

  // activity
  const actBox = h("div", {});
  const activity = panel("Activity log", actBox);
  api.get("/activity?limit=50").then(({ activity: a }) => actBox.replaceChildren(a.length ? h("ul", { class: "rows act" }, a.map((x) => h("li", {}, h("time", { class: "mono dim", title: when(x.at) }, ago(x.at)), h("span", {}, h("strong", {}, x.who || "—"), " ", h("span", { class: "tag" }, x.via)), h("span", { class: "dim" }, x.summary || x.action)))) : h("p", { class: "dim" }, "Nothing yet."))).catch((e) => actBox.replaceChildren(h("p", { class: "err" }, e.message)));

  // trash
  const trashBox = h("div", {});
  async function loadTrash() {
    try {
      const { sites } = await api.get("/sites?trash=1");
      trashBox.replaceChildren(sites.length ? h("ul", { class: "rows" }, sites.map((s) => h("li", { class: "key-row" },
        h("div", {}, h("strong", {}, s.name), h("div", { class: "dim small mono" }, hostPort(s.url))),
        owner ? h("div", { class: "row" }, h("button", { class: "btn small", type: "button", onclick: async () => { try { await api.post(`/sites/${s.id}/restore`); await loadSites(); loadTrash(); toast("Restored", "good"); } catch (e) { oops(e); } } }, "Restore"),
          h("button", { class: "btn small danger", type: "button", onclick: () => confirmBox("Delete forever?", `${s.name} and its history are removed for good.`, "Delete forever", async () => { await api.del(`/sites/${s.id}?forever=1`); loadTrash(); }) }, "Delete forever")) : null)))
        : h("p", { class: "dim" }, "The trash is empty. Removed sites are kept here for 30 days."));
    } catch (e) { trashBox.replaceChildren(h("p", { class: "err" }, e.message)); }
  }
  const trash = panel("Trash", trashBox); loadTrash();

  // export / import
  const pick = h("input", { type: "file", accept: "application/json,.json", "aria-label": "Import file" }), mode = h("select", {}, h("option", { value: "merge" }, "Merge with what is here"), h("option", { value: "replace" }, "Replace everything"));
  const doImport = async () => {
    const f = pick.files[0]; if (!f) return toast("Choose a file first.", "bad");
    let data; try { data = JSON.parse(await f.text()); } catch { return toast("That file isn't valid JSON.", "bad"); }
    if (!Array.isArray(data.sites)) return toast("That file has no sites in it.", "bad");
    const run = async () => { const r = await api.post("/import", { sites: data.sites, mode: mode.value }); await loadSites(); pick.value = ""; toast(`Imported: ${r.added} added, ${r.updated} updated`, "good"); };
    if (mode.value === "replace") confirmBox("Replace everything?", `Your ${state.sites.length} current sites are replaced by the ${data.sites.length} in the file.`, "Replace", run); else try { await run(); } catch (e) { oops(e); }
  };
  const io = panel("Export and import",
    h("div", { class: "row" }, h("a", { class: "btn", href: "/api/v1/export", download: "webyard-export.json" }, icon("down", 14), "Download JSON")),
    owner ? h("div", { class: "stack slim" }, h("h3", {}, "Import"), pick, mode, h("div", { class: "row" }, h("button", { class: "btn", type: "button", onclick: doImport }, "Import"))) : null);

  body.append(account, ai, activity, ...(owner ? [trash] : []), io);
}
