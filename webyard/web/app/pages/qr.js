import { h, dialog, reach } from "../ui.js";
import { qrUrl } from "../api.js";
import { byId } from "../store.js";

// The site's address as a big QR code to scan with a phone, with a button per extra link. The server draws the picture.
export function openQr(id) {
  const s = byId(id); if (!s || document.querySelector(".qr")) return;
  const all = [{ label: "App", url: s.url, n: -1 }, ...(s.links || []).map((l, n) => ({ label: l.label, url: l.url, n }))];
  const img = h("img", { width: 300, height: 300 }), url = h("p", { class: "mono" }), note = h("p", { class: "dim small" }), err = h("p", { class: "err", role: "alert" });
  const chips = all.map((l) => h("button", { class: "chip", type: "button", onclick: () => show(l) }, l.label));
  img.addEventListener("error", () => { img.hidden = true; err.textContent = "Can't draw a QR code for this link."; });
  function show(l) {
    err.textContent = ""; img.hidden = false;
    img.src = qrUrl(id, l.n, s.updated_at); img.alt = "QR code for " + l.url;
    url.textContent = l.url; note.textContent = reach(l.url) || ""; note.hidden = !note.textContent;
    chips.forEach((c, i) => c.setAttribute("aria-pressed", all[i] === l));
  }
  show(all[0]);
  dialog(s.name, [all.length > 1 ? h("div", { class: "chips", role: "group", "aria-label": "Which link" }, chips) : null, img, err, url, note].filter(Boolean), [], "qr");
}
