// A made-up mini yard: a few cards that flip between Live and Down, like real ones do.
(function () {
  var apps = [
    { name: "Photos", url: "192.0.2.10:2283", ms: 38, err: "Connection refused" },
    { name: "Notes", url: "192.0.2.10:8080", ms: 12, err: "HTTP 502" },
    { name: "Media server", url: "192.0.2.10:8096", ms: 64, err: "Timed out after 5 s" },
    { name: "Git", url: "192.0.2.10:3000", ms: 27, err: "Connection refused" },
  ];
  var box = document.getElementById("cards"), sum = document.getElementById("sum");
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function history(down) {   // 24 little bars; a down app shows its recent outage
    var b = el("div", "bars");
    for (var i = 0; i < 24; i++) { var bar = el("i", down && i > 19 ? "d" : i === 7 ? "p" : ""); bar.style.height = (down && i > 19 ? 22 : i === 7 ? 60 : 100) + "%"; b.append(bar); }
    return b;
  }
  function draw(a) {
    var c = a.card; c.dataset.state = a.down ? "down" : "up";
    a.word.textContent = a.down ? "Down" : "Live"; a.ms.textContent = a.down ? "" : a.ms0 + " ms";
    a.msg.textContent = a.down ? a.err + " · since just now" : "";
    a.bars.replaceWith(a.bars = history(a.down));
  }
  function total() {
    var d = apps.filter(function (a) { return a.down; });
    sum.replaceChildren();
    var s = el("strong", "", d.length ? (apps.length - d.length) + " of " + apps.length + " live" : "All " + apps.length + " live");
    sum.append(s);
    if (d.length) { sum.append(" · "); sum.append(el("span", "d", d.length + " down")); }
  }
  apps.forEach(function (a) {
    a.ms0 = a.ms; a.down = false;
    a.word = el("span", "", "Live"); a.ms = el("span", "ms mono"); a.msg = el("div", "msg"); a.bars = history(false);
    a.card = el("div", "card");
    a.card.append(el("div", "n"), el("div", "url mono", a.url), el("div", "st"), a.msg, a.bars);
    a.card.children[0].append(el("strong", "", a.name));
    a.card.children[2].append(el("span", "dot"), a.word, a.ms);
    box.append(a.card); draw(a);
  });
  total();
  if (reduce) return;
  var flips = [3, 1, 3, 0, 2, 1];   // fixed script: which app flips next
  var step = 0;
  setInterval(function () {
    var a = apps[flips[step++ % flips.length]];
    a.down = !a.down; draw(a); total();
  }, 2600);
})();
