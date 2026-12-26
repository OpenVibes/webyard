"""Sites: CRUD, trash, ordering, import/export, check history, uptime stats, events and the activity log."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from . import states, timewords
from .bus import Bus
from .changes import Changes, edited
from .db import DB, Conflict, Invalid, NotFound, iso, jdump, jload
from .deps import Actor
from .icons import to_png128
from .states import DEFAULT_CHECK, Result

KEEP_CHECKS_S = 8 * 86400
KEEP_EVENTS_S = 90 * 86400
SPARK_BUCKETS, SPARK_S = 48, 1800

SELECT = """SELECT s.*, t.state AS st_state, t.since AS st_since, t.checked_at AS st_checked_at,
  t.latency_ms AS st_latency, t.http_status AS st_http, t.message AS st_message, t.title AS st_title, t.fails AS st_fails
  FROM sites s LEFT JOIN site_status t ON t.site_id = s.id"""

SITE_FIELDS = ("name", "description", "url", "group", "tags", "links", "check", "icon", "accent", "pinned",
               "paused", "notes")


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:48].strip("-")
    return s or "site"


def _str(v: Any, field: str, limit: int, required: bool = False) -> str:
    if v is None:
        v = ""
    if not isinstance(v, str):
        raise Invalid(f"“{field}” must be text.")
    v = v.strip()
    if required and not v:
        raise Invalid(f"Give the site a {field}.")
    if len(v) > limit:
        raise Invalid(f"“{field}” can be at most {limit} characters.")
    return v


def _int(v: Any, field: str, lo: int, hi: int) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise Invalid(f"“{field}” must be a number.") from None
    if not lo <= n <= hi:
        raise Invalid(f"“{field}” must be between {lo} and {hi}.")
    return n


def _url(v: Any, field: str = "url", required: bool = True) -> str:
    v = _str(v, field, 2000, required)
    if not v:
        return v
    p = urlsplit(v)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise Invalid(f"“{field}” must be a web address starting with http:// or https://.")
    try:
        p.port
    except ValueError:
        raise Invalid(f"“{field}” has a bad port.") from None
    return v


def clean_check(patch: Any, base: dict[str, Any]) -> dict[str, Any]:
    if patch is not None and not isinstance(patch, dict):
        raise Invalid("“check” must be an object.")
    c = {**base, **(patch or {})}
    kind = c.get("kind")
    if kind not in ("http", "tcp", "none"):
        raise Invalid("check.kind must be http, tcp or none.")
    out = {
        "kind": kind,
        "target": _str(c.get("target"), "check.target", 500),
        "expect": _str(c.get("expect") or DEFAULT_CHECK["expect"], "check.expect", 100),
        "keyword": _str(c.get("keyword"), "check.keyword", 200),
        "interval_s": _int(c.get("interval_s"), "check.interval_s", 10, 3600),
        "timeout_s": _int(c.get("timeout_s"), "check.timeout_s", 1, 30),
        "slow_ms": _int(c.get("slow_ms"), "check.slow_ms", 1, 600000),
        "fail_threshold": _int(c.get("fail_threshold"), "check.fail_threshold", 1, 20),
    }
    states.parse_expect(out["expect"])
    return out


def check_target(url: str, check: dict[str, Any]) -> str:
    """What a check connects to: http → a URL, tcp → "host:port"."""
    t = check.get("target") or ""
    if check["kind"] == "http":
        if not t:
            return url
        return t if "://" in t else "http://" + t
    if t:
        return t
    p = urlsplit(url)
    host = p.hostname or ""
    port = p.port or (443 if p.scheme == "https" else 80)
    return f"{host}:{port}"


class Store:
    def __init__(self, db: DB, data: Path, *, clock: Callable[[], float] = time.time, trash_days: int = 30,
                 default_interval: int = 30, bus: Bus | None = None, tz: str = "UTC"):
        self.db, self.data, self.clock = db, Path(data), clock
        self.trash_days, self.bus = trash_days, bus
        self.default_check = {**DEFAULT_CHECK, "interval_s": default_interval}
        (self.data / "icons").mkdir(parents=True, exist_ok=True)
        self.changes = Changes(db, tz)
        self.changes.fill()

    # ------------------------------------------------------------------ output

    def _changed(self) -> None:
        if self.bus:
            self.bus.publish("sites", {})

    def _out(self, r: dict[str, Any], stat: tuple | None) -> dict[str, Any]:
        u24, u7, spark = stat or (None, None, [None] * SPARK_BUCKETS)
        trashed = {"deleted_at": iso(r["deleted_at"])} if r["deleted_at"] else {}
        return trashed | {
            "id": r["id"], "name": r["name"], "description": r["description"], "url": r["url"], "group": r["grp"],
            "tags": jload(r["tags"], []), "links": jload(r["links"], []), "check": jload(r["check_cfg"], {}),
            "icon": jload(r["icon"], {"kind": "auto"}), "accent": r["accent"], "pinned": bool(r["pinned"]),
            "paused": bool(r["paused"]), "order": r["ord"], "notes": r["notes"],
            "created_at": iso(r["created_at"]), "updated_at": iso(r["updated_at"]),
            "status": {
                "state": r["st_state"] or "unknown", "since": iso(r["st_since"] or r["created_at"]),
                "checked_at": iso(r["st_checked_at"]), "latency_ms": r["st_latency"], "http_status": r["st_http"],
                "message": r["st_message"] or "", "title": r["st_title"] or "",
                "uptime_24h": u24, "uptime_7d": u7, "spark": spark,
            },
        }

    def stats(self, site_id: str | None = None, now: float | None = None) -> dict[str, tuple]:
        """site_id → (uptime_24h, uptime_7d, spark[48]) from the stored checks."""
        now = self.clock() if now is None else now
        only, args = ("AND site_id=?", (site_id,)) if site_id else ("", ())
        out: dict[str, list] = {}

        def up(window: int) -> dict[str, float]:
            rows = self.db.q(f"SELECT site_id, SUM(ok) AS u, COUNT(*) AS n FROM checks WHERE at>=? AND at<=? {only} "
                             "GROUP BY site_id", (now - window, now, *args))
            return {r["site_id"]: round(r["u"] / r["n"], 4) for r in rows if r["n"]}

        u7, u24 = up(7 * 86400), up(86400)
        start = now - SPARK_BUCKETS * SPARK_S
        sparks: dict[str, list] = {}
        for r in self.db.q(f"SELECT site_id, CAST((at-?)/{SPARK_S} AS INTEGER) AS b, AVG(ok) AS a FROM checks "
                           f"WHERE at>=? AND at<=? {only} GROUP BY site_id, b", (start, start, now, *args)):
            s = sparks.setdefault(r["site_id"], [None] * SPARK_BUCKETS)
            s[min(r["b"], SPARK_BUCKETS - 1)] = round(r["a"], 3)
        for sid in set(u7) | set(u24) | set(sparks):
            out[sid] = (u24.get(sid), u7.get(sid), sparks.get(sid, [None] * SPARK_BUCKETS))
        return {k: tuple(v) for k, v in out.items()}

    # ------------------------------------------------------------------ reading

    def _row(self, site_id: str, trash: bool | None = False) -> dict[str, Any]:
        """trash: False = active only, True = trashed only, None = either."""
        r = self.db.one(SELECT + " WHERE s.id=?", (site_id,))
        if not r or (trash is False and r["deleted_at"] is not None) or (trash is True and r["deleted_at"] is None):
            raise NotFound("No such site.")
        return r

    def get(self, site_id: str, trash: bool | None = False, now: float | None = None) -> dict[str, Any]:
        r = self._row(site_id, trash)
        return self._out(r, self.stats(site_id, now).get(site_id))

    def list(self, *, group: str = "", state: str = "", q: str = "", trash: bool = False,
             now: float | None = None, when: dict[str, str] | None = None) -> dict[str, Any]:
        """`when` is a time range: from, to and by. Moving a site to the trash counts as a change of it."""
        w = when or {}
        cond, args = timewords.within(w.get("from"), w.get("to"), w.get("by"), self.changes.tz, "created_at",
                                      "MAX(updated_at, COALESCE(deleted_at, 0))")
        within = {r["id"] for r in self.db.q(f"SELECT id FROM sites WHERE {' AND '.join(cond)}", args)} if cond else None
        rows = self.db.q(SELECT + " WHERE s.deleted_at IS " + ("NOT NULL" if trash else "NULL") + " ORDER BY s.ord, s.name")
        stats = self.stats(now=now)
        sites = [self._out(r, stats.get(r["id"])) for r in rows]
        summary = {"total": len(sites), "up": 0, "slow": 0, "down": 0, "unknown": 0, "paused": 0}
        for s in sites:
            summary[s["status"]["state"]] += 1
        groups = sorted({s["group"] for s in sites if s["group"]}, key=str.lower)
        ql = q.strip().lower()
        out = [s for s in sites
               if (within is None or s["id"] in within) and (not group or s["group"] == group) and (not state or s["status"]["state"] == state)
               and (not ql or ql in " ".join([s["name"], s["description"], s["url"], s["group"], s["status"]["title"],
                                              *s["tags"]]).lower())]
        return {"sites": out, "summary": summary, "groups": groups}

    def checkable(self) -> list[dict[str, Any]]:
        """Active, unpaused sites that have a check, for the checker loop."""
        out = []
        for r in self.db.q("SELECT id, url, check_cfg FROM sites WHERE deleted_at IS NULL AND paused=0"):
            c = jload(r["check_cfg"], {})
            if c.get("kind") in ("http", "tcp"):
                out.append({"id": r["id"], "url": r["url"], "check": c})
        return out

    def due_icon(self, site_id: str, now: float | None = None) -> bool:
        """True (and marks it as tried) when an auto icon may be fetched: once a day, or hourly while there is none."""
        now = self.clock() if now is None else now
        with self.db.tx():
            r = self.db.one("SELECT icon, icon_checked_at FROM sites WHERE id=? AND deleted_at IS NULL", (site_id,))
            if not r or jload(r["icon"], {}).get("kind") != "auto":
                return False
            if r["icon_checked_at"] and now - r["icon_checked_at"] < (86400 if self.icon_path(site_id).exists() else 3600):
                return False
            self.db.x("UPDATE sites SET icon_checked_at=? WHERE id=?", (now, site_id))
        return True

    # ------------------------------------------------------------------ validating input

    def _clean(self, data: Any, existing: dict[str, Any] | None = None) -> dict[str, Any]:
        """Validated column values for the fields present in `data`. `existing` is the current site (for merging)."""
        if not isinstance(data, dict):
            raise Invalid("Send a JSON object.")
        new = existing is None
        out: dict[str, Any] = {}
        if "name" in data or new:
            out["name"] = _str(data.get("name"), "name", 80, required=True)
        if "url" in data or new:
            out["url"] = _url(data.get("url"))
        if "description" in data:
            out["description"] = _str(data["description"], "description", 300)
        if "group" in data:
            out["grp"] = _str(data["group"], "group", 60)
        if "tags" in data:
            tags = data["tags"] or []
            if not isinstance(tags, list) or len(tags) > 20:
                raise Invalid("“tags” must be a list of at most 20 words.")
            clean: list[str] = []
            for t in tags:
                t = _str(t, "tag", 30)
                if t and t.lower() not in [x.lower() for x in clean]:
                    clean.append(t)
            out["tags"] = jdump(clean)
        if "links" in data:
            links = data["links"] or []
            if not isinstance(links, list) or len(links) > 20:
                raise Invalid("“links” must be a list of at most 20 {label, url} objects.")
            clean_links = []
            for ln in links:
                if not isinstance(ln, dict):
                    raise Invalid("Each link needs a label and a url.")
                clean_links.append({"label": _str(ln.get("label"), "link label", 60, True),
                                    "url": _url(ln.get("url"), "link url")})
            out["links"] = jdump(clean_links)
        if "check" in data or new:
            base = jload(existing["check_cfg"], {}) if existing else self.default_check
            out["check_cfg"] = jdump(clean_check(data.get("check"), base))
        if "icon" in data:
            ic = data["icon"] or {"kind": "auto"}
            if not isinstance(ic, dict) or ic.get("kind") not in ("auto", "emoji", "upload"):
                raise Invalid("icon.kind must be auto, emoji or upload.")
            if ic["kind"] == "emoji":
                ic = {"kind": "emoji", "value": _str(ic.get("value"), "icon.value", 16, True)}
            elif ic["kind"] == "upload":
                if not existing or not self.icon_path(existing["id"]).exists():
                    raise Invalid("Upload an image first.")
                ic = {"kind": "upload"}
            else:
                ic = {"kind": "auto"}
            out["icon"] = jdump(ic)
        if "accent" in data:
            a = _str(data["accent"], "accent", 7)
            if a and not re.fullmatch(r"#[0-9a-fA-F]{6}", a):
                raise Invalid("“accent” must look like #1a2b3c.")
            out["accent"] = a
        for k in ("pinned", "paused"):
            if k in data:
                out[k] = 1 if data[k] else 0
        if "notes" in data:
            out["notes"] = _str(data["notes"], "notes", 5000)
        return out

    def _new_id(self, name: str, wanted: str | None = None) -> str:
        if wanted:
            if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", wanted) or len(wanted) > 64:
                raise Invalid("A site id may only use a-z, 0-9 and dashes.")
            if self.db.val("SELECT 1 FROM sites WHERE id=?", (wanted,)):
                raise Conflict("A site with that id already exists.")
            return wanted
        base, n, sid = slugify(name), 1, slugify(name)
        while self.db.val("SELECT 1 FROM sites WHERE id=?", (sid,)):
            n += 1
            sid = f"{base}-{n}"
        return sid

    # ------------------------------------------------------------------ changing

    def log(self, actor: Actor, action: str, site_id: str | None, summary: str) -> None:
        self.db.x("INSERT INTO activity(at, who, via, action, site_id, summary, seen) VALUES(?,?,?,?,?,?,1)",
                  (self.clock(), actor.who[:80], actor.via, action, site_id, summary[:300]))
        if self.db.val("SELECT COUNT(*) FROM activity", default=0) > 3000:
            self.db.x("DELETE FROM activity WHERE id IN (SELECT id FROM activity ORDER BY id LIMIT 500)")

    def note(self, actor: Actor, event: str, site_id: str | None, title: str, summary: str, icon: bool = False) -> None:
        """A line for `changes`, beside the one in the activity log."""
        self.changes.add(self.clock(), event, site_id, title, summary, actor.who[:80], actor.via, icon)

    def _insert(self, sid: str, vals: dict[str, Any], now: float) -> None:
        paused = vals.get("paused", 0)
        order = self.db.val("SELECT MAX(ord) FROM sites", default=-1) + 1
        row = {"id": sid, "description": "", "grp": "", "tags": "[]", "links": "[]", "icon": '{"kind":"auto"}',
               "accent": "", "pinned": 0, "paused": 0, "notes": "", **vals, "ord": order, "created_at": now, "updated_at": now}
        cols = ", ".join(row)
        self.db.x(f"INSERT INTO sites({cols}) VALUES({', '.join(':' + k for k in row)})", row)
        self.db.x("INSERT INTO site_status(site_id, state, since) VALUES(?,?,?)", (sid, "paused" if paused else "unknown", now))

    def create(self, data: dict[str, Any], actor: Actor) -> dict[str, Any]:
        vals = self._clean(data)
        now = self.clock()
        with self.db.tx():
            sid = self._new_id(vals["name"], _str(data.get("id"), "id", 64) or None)
            self._insert(sid, vals, now)
            self.log(actor, "added", sid, f"Added {vals['name']}")
            self.note(actor, "created", sid, vals["name"], "New site")
        self._changed()
        return self.get(sid)

    def update(self, site_id: str, data: dict[str, Any], actor: Actor) -> dict[str, Any]:
        with self.db.tx():
            r = self._row(site_id)
            vals = self._clean(data, r)
            said, icon = edited(r, vals)
            now = self.clock()
            if vals:
                vals["updated_at"] = now
                if "url" in vals and vals["url"] != r["url"] and jload(r["icon"], {}).get("kind") == "auto":
                    vals["icon_checked_at"] = None
                    self.icon_path(site_id).unlink(missing_ok=True)
                self.db.x(f"UPDATE sites SET {', '.join(k + '=:' + k for k in vals)} WHERE id=:id", {**vals, "id": site_id})
            if "paused" in vals and bool(vals["paused"]) != bool(r["paused"]):
                if vals["paused"]:
                    self._set_state(site_id, r["name"], "paused", "Paused", now)
                else:
                    self._set_state(site_id, r["name"], "unknown", "", now)
            if "check" in data or "url" in vals:
                self.db.x("UPDATE site_status SET fails=0 WHERE site_id=?", (site_id,))
            self.log(actor, "edited", site_id, f"Edited {vals.get('name', r['name'])}")
            if said:
                self.note(actor, "updated", site_id, vals.get("name", r["name"]), said, icon)
        self._changed()
        return self.get(site_id)

    def _set_state(self, site_id: str, name: str, state: str, message: str, now: float) -> None:
        old = self.db.val("SELECT state FROM site_status WHERE site_id=?", (site_id,), "unknown")
        if old == state:
            return
        self.db.x("UPDATE site_status SET state=?, since=?, message=?, fails=0, latency_ms=NULL, http_status=NULL "
                  "WHERE site_id=?", (state, now, message, site_id))
        self._event(site_id, name, old, state, message, now)

    def _event(self, site_id: str, name: str, old: str, new: str, message: str, now: float) -> dict[str, Any]:
        cur = self.db.x("INSERT INTO events(site_id, site_name, at, from_state, to_state, message, seen) VALUES(?,?,?,?,?,?,1)",
                        (site_id, name, now, old, new, message))
        self.changes.state(site_id, name, old, new, message, now)
        ev = {"id": cur.lastrowid, "site_id": site_id, "site_name": name, "at": iso(now), "from": old, "to": new,
              "message": message}
        if self.bus:
            self.bus.publish("event", ev)
        return ev

    def trash(self, site_id: str, actor: Actor) -> None:
        with self.db.tx():
            r = self._row(site_id)
            self.db.x("UPDATE sites SET deleted_at=? WHERE id=?", (self.clock(), site_id))
            self.log(actor, "removed", site_id, f"Moved {r['name']} to the trash")
            self.note(actor, "deleted", site_id, r["name"], "Moved to the trash")
        self._changed()

    def restore(self, site_id: str, actor: Actor) -> dict[str, Any]:
        with self.db.tx():
            r = self._row(site_id, trash=True)
            self.db.x("UPDATE sites SET deleted_at=NULL WHERE id=?", (site_id,))
            self.log(actor, "restored", site_id, f"Restored {r['name']}")
            self.note(actor, "restored", site_id, r["name"], "Back from the trash")
        self._changed()
        return self.get(site_id)

    def delete_forever(self, site_id: str, actor: Actor) -> None:
        with self.db.tx():
            r = self._row(site_id, trash=True)
            self._erase(site_id)
            self.log(actor, "deleted", site_id, f"Deleted {r['name']} for good")
            self.note(actor, "purged", site_id, r["name"], "Deleted for good")
        self._changed()

    def _erase(self, site_id: str) -> None:
        for t in ("checks", "events"):
            self.db.x(f"DELETE FROM {t} WHERE site_id=?", (site_id,))
        self.db.x("DELETE FROM sites WHERE id=?", (site_id,))
        self.icon_path(site_id).unlink(missing_ok=True)

    def purge_trash(self, now: float | None = None) -> int:
        now = self.clock() if now is None else now
        old = self.db.q("SELECT id, name FROM sites WHERE deleted_at IS NOT NULL AND deleted_at<?", (now - self.trash_days * 86400,))
        for r in old:
            with self.db.tx():
                self._erase(r["id"])
                self.changes.add(now, "purged", r["id"], r["name"], f"Deleted for good after {self.trash_days} days in the trash")
        if old:
            self._changed()
        return len(old)

    def prune(self, now: float | None = None) -> None:
        """Drop checks older than 8 days and events older than 90 days."""
        now = self.clock() if now is None else now
        self.db.x("DELETE FROM checks WHERE at<?", (now - KEEP_CHECKS_S,))
        self.db.x("DELETE FROM events WHERE at<?", (now - KEEP_EVENTS_S,))
        self.changes.prune(now)

    def reorder(self, ids: list[str], actor: Actor) -> None:
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise Invalid("Send {ids: [...]} with site ids.")
        with self.db.tx():
            known = [r["id"] for r in self.db.q("SELECT id FROM sites WHERE deleted_at IS NULL ORDER BY ord, name")]
            first = [i for i in dict.fromkeys(ids) if i in known]
            rest = [i for i in known if i not in first]
            for n, sid in enumerate(first + rest):
                self.db.x("UPDATE sites SET ord=? WHERE id=?", (n, sid))
            self.log(actor, "reordered", None, "Changed the order of the sites")
            if first + rest != known:
                self.note(actor, "reordered", None, "The sites", "New order")
        self._changed()

    # ------------------------------------------------------------------ icons

    def icon_path(self, site_id: str) -> Path:
        return self.data / "icons" / f"{site_id}.png"

    def save_icon(self, site_id: str, png: bytes, upload: bool, actor: Actor | None = None) -> dict[str, Any]:
        """Store a 128 px PNG. Uploads switch the icon to "upload"; auto-fetched ones only land while the icon is auto."""
        with self.db.tx():
            r = self._row(site_id)
            if not upload and jload(r["icon"], {}).get("kind") != "auto":
                return self.get(site_id)
            self.icon_path(site_id).write_bytes(png)
            if upload:
                self.db.x("UPDATE sites SET icon=?, updated_at=? WHERE id=?", ('{"kind":"upload"}', self.clock(), site_id))
                if actor:
                    self.log(actor, "icon", site_id, f"Changed the icon of {r['name']}")
                    self.note(actor, "updated", site_id, r["name"], "New icon", icon=True)
        self._changed()
        return self.get(site_id)

    def upload_icon(self, site_id: str, data: bytes, actor: Actor) -> dict[str, Any]:
        self._row(site_id)
        return self.save_icon(site_id, to_png128(data), True, actor)

    def reset_icon(self, site_id: str, actor: Actor) -> dict[str, Any]:
        with self.db.tx():
            r = self._row(site_id)
            self.icon_path(site_id).unlink(missing_ok=True)
            self.db.x("UPDATE sites SET icon=?, icon_checked_at=NULL, updated_at=? WHERE id=?",
                      ('{"kind":"auto"}', self.clock(), site_id))
            self.log(actor, "icon", site_id, f"Reset the icon of {r['name']}")
            self.note(actor, "updated", site_id, r["name"], "Icon back to the site's own", icon=True)
        self._changed()
        return self.get(site_id)

    def icon_file(self, site_id: str) -> Path | None:
        r = self._row(site_id)
        if jload(r["icon"], {}).get("kind") == "emoji":
            return None
        p = self.icon_path(site_id)
        return p if p.exists() else None

    # ------------------------------------------------------------------ checks and state

    def insert_check(self, site_id: str, at: float, ok: bool, ms: int | None, code: int | None) -> None:
        self.db.x("INSERT INTO checks(site_id, at, ok, ms, code) VALUES(?,?,?,?,?)", (site_id, at, 1 if ok else 0, ms, code))

    def record_check(self, site_id: str, res: Result, now: float | None = None) -> tuple[dict[str, Any], dict[str, Any] | None] | None:
        """Store one check result and run the state machine. Returns (site, event or None), or None if the
        site is gone, paused or not checked any more (a result that arrives late is dropped)."""
        now = self.clock() if now is None else now
        with self.db.tx():
            r = self.db.one(SELECT + " WHERE s.id=? AND s.deleted_at IS NULL", (site_id,))
            check = jload(r["check_cfg"], {}) if r else {}
            if not r or r["paused"] or check.get("kind") not in ("http", "tcp"):
                return None
            self.insert_check(site_id, now, res.ok, res.ms, res.code)
            prev = {"state": r["st_state"] or "unknown", "since": r["st_since"] or now, "fails": r["st_fails"] or 0,
                    "latency_ms": r["st_latency"], "http_status": r["st_http"], "message": r["st_message"] or "",
                    "title": r["st_title"] or ""}
            new = states.apply_result(prev, res, check, now)
            self.db.x("INSERT INTO site_status(site_id, state, since) VALUES(?, 'unknown', ?) ON CONFLICT DO NOTHING", (site_id, now))
            self.db.x("UPDATE site_status SET state=?, since=?, checked_at=?, latency_ms=?, http_status=?, message=?, "
                      "title=?, fails=? WHERE site_id=?",
                      (new["state"], new["since"], now, new["latency_ms"], new["http_status"], new["message"],
                       new["title"], new["fails"], site_id))
            ev = None
            if new["state"] != prev["state"]:
                ev = self._event(site_id, r["name"], prev["state"], new["state"], new["message"], now)
            else:
                self.changes.settle(site_id, r["name"], new["state"], now)
        return self.get(site_id, now=now), ev

    # ------------------------------------------------------------------ history, events, activity

    def history(self, site_id: str, hours: int = 24, now: float | None = None) -> dict[str, Any]:
        if hours not in (24, 168):
            raise Invalid("hours must be 24 or 168.")
        self._row(site_id, trash=None)
        now = self.clock() if now is None else now
        size = 1800 if hours == 24 else 10800
        n = hours * 3600 // size
        start = now - hours * 3600
        got = {r["b"]: r for r in self.db.q(
            f"SELECT CAST((at-?)/{size} AS INTEGER) AS b, AVG(ok) AS a, COUNT(*) AS n, AVG(ms) AS ms FROM checks "
            "WHERE site_id=? AND at>=? AND at<=? GROUP BY b", (start, site_id, start, now))}
        buckets = []
        for i in range(n):
            r = got.get(i) or (got.get(n) if i == n - 1 else None)
            buckets.append({"t": iso(start + i * size), "up": round(r["a"], 3) if r else None,
                            "checks": r["n"] if r else 0, "avg_ms": round(r["ms"]) if r and r["ms"] is not None else None})
        return {"buckets": buckets}

    def events(self, site: str = "", limit: int = 50, before: int | None = None, start: str = "", end: str = "") -> list[dict[str, Any]]:
        where, args = timewords.within(start, end, tz=self.changes.tz, created="at")
        where = ["(?='' OR site_id=?)", "(? IS NULL OR id<?)", *where]
        rows = self.db.q(f"SELECT * FROM events WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?",
                         (site, site, before, before, *args, max(1, min(limit, 500))))
        return [{"id": r["id"], "site_id": r["site_id"], "site_name": r["site_name"], "at": iso(r["at"]),
                 "from": r["from_state"], "to": r["to_state"], "message": r["message"]} for r in rows]

    def activity(self, limit: int = 50, start: str = "", end: str = "") -> list[dict[str, Any]]:
        where, args = timewords.within(start, end, tz=self.changes.tz, created="at")
        rows = self.db.q(f"SELECT * FROM activity WHERE {' AND '.join(where or ['1'])} ORDER BY id DESC LIMIT ?",
                         (*args, max(1, min(limit, 500))))
        return [{"id": r["id"], "at": iso(r["at"]), "who": r["who"], "via": r["via"], "action": r["action"],
                 "site_id": r["site_id"], "summary": r["summary"]} for r in rows]

    # ------------------------------------------------------------------ import / export

    def export(self) -> dict[str, Any]:
        sites = []
        for s in self.list()["sites"]:
            s = {k: v for k, v in s.items() if k != "status"}
            if s["icon"].get("kind") == "upload":
                s["icon"] = {"kind": "auto"}       # the picture itself isn't part of the export
            sites.append(s)
        return {"version": 1, "sites": sites}

    def import_(self, data: dict[str, Any], mode: str, actor: Actor) -> dict[str, int]:
        if not isinstance(data, dict) or not isinstance(data.get("sites"), list):
            raise Invalid("Send {sites: [...], mode: \"merge\" or \"replace\"}.")
        if mode not in ("merge", "replace"):
            raise Invalid("mode must be merge or replace.")
        added = updated = 0
        with self.db.tx():
            seen: list[str] = []
            for item in data["sites"]:
                if not isinstance(item, dict):
                    raise Invalid("Each site must be an object.")
                item = {k: v for k, v in item.items() if k in SITE_FIELDS or k == "id"}
                if isinstance(item.get("icon"), dict) and item["icon"].get("kind") == "upload":
                    item["icon"] = {"kind": "auto"}
                sid = _str(item.get("id"), "id", 64)
                existing = self.db.one(SELECT + " WHERE s.id=?", (sid,)) if sid else None
                if not sid and isinstance(item.get("name"), str):
                    # no id: a site with the same name is the same site, so importing a file twice doesn't duplicate it
                    existing = self.db.one(SELECT + " WHERE lower(s.name)=lower(?) AND s.deleted_at IS NULL",
                                           (item["name"].strip(),))
                    if existing:
                        sid = existing["id"]
                now = self.clock()
                if existing:
                    vals = self._clean(item, existing)
                    said, icon = edited(existing, vals)
                    if existing["deleted_at"]:
                        self.note(actor, "restored", sid, vals.get("name", existing["name"]), "Back from the trash, imported")
                    elif said:
                        self.note(actor, "updated", sid, vals.get("name", existing["name"]), f"{said}, imported", icon)
                    vals.update(updated_at=now, deleted_at=None)
                    self.db.x(f"UPDATE sites SET {', '.join(k + '=:' + k for k in vals)} WHERE id=:id", {**vals, "id": sid})
                    updated += 1
                else:
                    vals = self._clean(item)
                    sid = self._new_id(vals["name"], sid or None)
                    self._insert(sid, vals, now)
                    self.note(actor, "created", sid, vals["name"], "New site, imported")
                    added += 1
                seen.append(sid)
            if mode == "replace":
                for r in self.db.q("SELECT id, name FROM sites WHERE deleted_at IS NULL"):
                    if r["id"] not in seen:
                        self.db.x("UPDATE sites SET deleted_at=? WHERE id=?", (self.clock(), r["id"]))
                        self.note(actor, "deleted", r["id"], r["name"], "Moved to the trash, wasn't in the import")
                for n, sid in enumerate(seen):
                    self.db.x("UPDATE sites SET ord=? WHERE id=?", (n, sid))
            self.log(actor, "imported", None, f"Imported {added + updated} sites ({added} new, {updated} updated)")
        self._changed()
        return {"added": added, "updated": updated}
