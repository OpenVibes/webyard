"""`changes`: what happened in the yard, in the words of docs/CHANGES.md.

Two things end up here, in a table of their own: what people and agents did (the activity log keeps its lines as well) and
apps that went down and came back (the events list keeps every change of state). Of the states only down and back up are
changes. An app that keeps going down doesn't fill the list: the third time within `FLAP_S` one line says so, and the next
one comes when it has stayed the same for `CALM_S`.
"""

from __future__ import annotations

import re
import time
from datetime import tzinfo
from typing import Any, Iterable

from . import timewords
from .db import DB, Invalid

APP = "webyard"
KEPT_DAYS = 30                                      # how long a site that was deleted for good stays known
STATES_DAYS = 90                                    # as long as the events list
FLAPS, FLAP_S, CALM_S = 3, 6 * 3600, 3600
CHUNK = 300
STATE_KINDS = f"kind IN ('{APP}.site.down','{APP}.site.up','{APP}.site.flapping')"
# What a line of the activity log from before 0.1.1 says: action, the words around the site's name, kind and summary.
OLD = [("added", r"Added (.*)", "created", "New site"),
       ("edited", r"Edited (.*)", "updated", "Edited"),
       ("removed", r"Moved (.*) to the trash", "deleted", "Moved to the trash"),
       ("restored", r"Restored (.*)", "restored", "Back from the trash"),
       ("deleted", r"Deleted (.*) for good", "purged", "Deleted for good"),
       ("icon", r"Changed the icon of (.*)", "updated", "New icon"),
       ("icon", r"Reset the icon of (.*)", "updated", "Icon back to the site's own")]
FIELDS = {"url": "the address", "description": "the description", "grp": "the group", "tags": "the tags", "links": "the links",
          "check_cfg": "the check", "icon": "the icon", "accent": "the colour", "notes": "the notes"}


def edited(old: dict[str, Any], new: dict[str, Any]) -> tuple[str, bool]:
    """What an edit changed, in words ("" for nothing), and whether it was only the icon."""
    diff = [k for k, v in new.items() if k in ("name", "pinned", "paused", *FIELDS) and v != old[k]]
    if "name" in diff:
        return f"Renamed, was {old['name']}", False
    for flag, on, off in (("paused", "Paused", "Checked again"), ("pinned", "Pinned", "No longer pinned")):
        if flag in diff:
            return on if new[flag] else off, False
    return ("Changed " + " and ".join(FIELDS[k] for k in diff) if diff else ""), diff == ["icon"]


def lasted(s: float) -> str:
    for size, word in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if s >= size:
            n = int(s // size)
            return f"{n} {word}{'' if n == 1 else 's'}"
    return "a moment"


class Changes:
    def __init__(self, db: DB, tz: str = "UTC") -> None:
        self.db, self.tz = db, timewords.zone(tz)

    def add(self, at: float, event: str, site_id: str | None, title: str, summary: str, who: str = "WebYard",
            via: str = "system", icon: bool = False) -> None:
        self.db.x("INSERT INTO changes(at, kind, site_id, title, summary, who, via, quiet) VALUES(?,?,?,?,?,?,?,?)",
                  (at, f"{APP}.site.{event}", site_id, title, summary[:200], who, via, 1 if icon else None))

    # ------------------------------------------------------------------ down and back

    def _last(self, site_id: str) -> dict[str, Any]:
        return self.db.one(f"SELECT at, kind FROM changes WHERE site_id=? AND {STATE_KINDS} ORDER BY id DESC LIMIT 1", (site_id,)) or {}

    def state(self, site_id: str, name: str, old: str, new: str, message: str, now: float) -> None:
        """An app changed its state, and the events list has it already."""
        if new == "down":
            was = "up"
        elif old == "down" and new in ("up", "slow"):
            was = "down"
        else:
            return
        self.settle(site_id, name, was, now)
        last = self._last(site_id)
        if last.get("kind", "").endswith(".flapping"):
            return
        if new != "down":
            self.add(now, "up", site_id, name, f"Back after {lasted(now - last['at'])}" if last.get("kind", "").endswith(".down") else "Back")
            return
        downs = self.db.val(f"SELECT COUNT(*) FROM changes WHERE site_id=? AND at>? AND kind IN ('{APP}.site.down','{APP}.site.flapping')",
                            (site_id, now - FLAP_S), 0)
        if downs >= FLAPS - 1:
            self.add(now, "flapping", site_id, name, "Keeps going down and coming back")
        else:
            self.add(now, "down", site_id, name, message or "Down")

    def settle(self, site_id: str, name: str, state: str, now: float) -> None:
        """An app that kept going down has stayed as it is for a while: say how it ended up."""
        if not self._last(site_id).get("kind", "").endswith(".flapping"):
            return
        since = self.db.val("SELECT MAX(at) FROM events WHERE site_id=? AND at<? AND 'down' IN (from_state, to_state)", (site_id, now))
        if since is not None and now - since >= CALM_S:
            down = state == "down"
            self.add(since + CALM_S, "down" if down else "up", site_id, name, f"{'Down' if down else 'Up'} for an hour now, after going down again and again")

    # ------------------------------------------------------------------ what an older version wrote

    def fill(self) -> None:
        """Lines of the activity log and events that aren't in `changes` yet: those from before 0.1.1."""
        with self.db.tx():
            acts = self.db.q("SELECT * FROM activity WHERE seen IS NULL")
            events = self.db.q("SELECT * FROM events WHERE seen IS NULL")
            for r in sorted(acts + events, key=lambda r: (r["at"], "to_state" in r, r["id"])):
                if "to_state" in r:
                    self.state(r["site_id"], r["site_name"], r["from_state"], r["to_state"], r["message"], r["at"])
                else:
                    self._old(r)
            for table in ("activity", "events"):
                self.db.x(f"UPDATE {table} SET seen=1 WHERE seen IS NULL")

    def _old(self, r: dict[str, Any]) -> None:
        for action, words, event, summary in OLD:
            m = re.fullmatch(words, r["summary"], re.S) if action == r["action"] else None
            if m:
                self.add(r["at"], event, r["site_id"], m[1], summary, r["who"], r["via"], action == "icon")
                return
        if r["action"] == "imported":
            n = re.match(r"Imported (\d+) sites \((.*)\)", r["summary"])
            self.add(r["at"], "imported", None, f"{n[1]} site{'' if n[1] == '1' else 's'}" if n else "Sites", n[2] if n else "", r["who"], r["via"])
        elif r["action"] == "reordered":
            self.add(r["at"], "reordered", None, "The sites", "New order", r["who"], r["via"])

    def prune(self, now: float) -> None:
        self.db.x(f"DELETE FROM changes WHERE {STATE_KINDS} AND at<?", (now - STATES_DAYS * 86400,))
        self.db.x(f"DELETE FROM changes WHERE kind='{APP}.site.purged' AND at<?", (now - KEPT_DAYS * 86400,))
        self.db.x(f"DELETE FROM changes WHERE NOT {STATE_KINDS} AND id NOT IN "
                  f"(SELECT id FROM changes WHERE NOT {STATE_KINDS} ORDER BY id DESC LIMIT 3000)")

    # ------------------------------------------------------------------ reading

    def out(self, r: dict[str, Any]) -> dict[str, Any]:
        kind = {"web": "me", "system": "app"}.get(r["via"], "agent")
        return {"id": r["id"], "at": timewords.iso(r["at"], self.tz), "kind": r["kind"], "object": f"site:{r['site_id']}" if r["site_id"] else "",
                "title": r["title"], "actor": {"type": kind, "name": r["who"], "via": r["via"]}, "summary": " ".join(r["summary"].split()),
                "quiet": bool(r["quiet"])}

    def list(self, start: str | None = None, end: str | None = None, kinds: str | Iterable[str] | None = None,
             who: str | None = None, limit: int = 50, cursor: str | None = None) -> dict[str, Any]:
        """Newest first. The cursor is the id of the last line."""
        where, args = timewords.within(start, end, tz=self.tz, created="at")
        where.append(f"NOT (kind='{APP}.site.purged' AND at<?)")
        args = [*args, time.time() - KEPT_DAYS * 86400]
        below = (float("inf"), 0)
        if cursor:
            r = self.db.one("SELECT at, id FROM changes WHERE id=?", (int(cursor),)) if str(cursor).isdigit() else None
            if not r:
                raise Invalid("That cursor isn't one of ours. Start from the first page.")
            below = (r["at"], r["id"])
        given = kinds.split(",") if isinstance(kinds, str) else kinds or []
        names = [k.strip().lower().removeprefix(APP + ".") for k in given if k and k.strip()]
        names = [f"{APP}.{k}" for k in names if k != APP]
        limit, who = max(1, min(200, limit)), (who or "").strip().lower()
        found: list[dict[str, Any]] = []
        while len(found) <= limit:
            rows = self.db.q(f"SELECT * FROM changes WHERE {' AND '.join(where)} AND (at<? OR (at=? AND id<?)) ORDER BY at DESC, id DESC LIMIT ?",
                             (*args, below[0], *below, CHUNK))
            for c in map(self.out, rows):
                if names and not any(c["kind"] == k or c["kind"].startswith(k + ".") for k in names):
                    continue
                if who and who not in (c["actor"]["type"], c["actor"]["name"].lower()):
                    continue
                found.append(c)
            if len(rows) < CHUNK:
                break
            below = (rows[-1]["at"], rows[-1]["id"])
        page = found[:limit]
        return {"changes": page, "next_cursor": str(page[-1]["id"]) if len(found) > limit else None}
